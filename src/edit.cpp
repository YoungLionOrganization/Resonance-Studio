#include <QDataStream>
#include <initializer_list>
#include <QProcess>
#include <QThread>
#include <QElapsedTimer>
#include <QStandardPaths>
#include <QUuid>
#include <QSet>
#include "edit.h"
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QSaveFile>
#include <QLockFile>
#include <QtEndian>
#include <QTemporaryDir>
#include <QTemporaryFile>

namespace {
using Hash = QCryptographicHash;
constexpr int block=65536;

struct Wave {
    int rate=0, stride=0;
    qint64 offset=0, frames=0;

    bool read(QFile &f) {
        if (!f.open(QIODevice::ReadOnly) || f.size()<44 || f.size()>0xffffffffLL) return false;
        const auto header=f.read(12);
        if (!header.startsWith("RIFF") || !header.endsWith("WAVE") ||
            qFromLittleEndian<quint32>(header.constData()+4)!=f.size()-8) return false;
        while (!f.atEnd()) {
            const auto tag=f.read(8);
            if (tag.size()!=8) return false;
            const qint64 n=qFromLittleEndian<quint32>(tag.constData()+4);
            if (n>f.size()-f.pos()) return false;
            if (tag.startsWith("fmt ")) {
                if (rate || n<16 || n>64) return false;
                const auto fmt=f.peek(16);
                if (fmt.size()!=16) return false;
                const auto word=[&](int i){ return qFromLittleEndian<quint16>(fmt.constData()+i); };
                rate=qFromLittleEndian<quint32>(fmt.constData()+4);
                stride=word(12);
                if (word(0)!=1 || word(14)!=16 || word(2)<1 || word(2)>2 ||
                    stride!=2*word(2) || rate<8000 || rate>192000) return false;
            } else if (tag.startsWith("data")) {
                if (!stride || !n || n%stride || offset) return false;
                frames=n/stride;
                offset=f.pos();
            }
            if (!f.seek(f.pos()+n+(n%2))) return false;
        }
        return offset>0 && f.pos()==f.size();
    }
};

QString digest(QFile &f) {
    Hash hash(Hash::Sha256);
    if (!f.seek(0)) return {};
    while (!f.atEnd()) {
        if (QThread::currentThread()->isInterruptionRequested()) return {};
        const auto data=f.read(block);
        if (data.isEmpty()) return {};
        hash.addData(data);
    }
    if (f.error()!=QFileDevice::NoError) return {};
    return QString::fromLatin1(hash.result().toHex());
}
bool matches(const Wave &w, QFile &f, const QJsonObject &doc) {
    return w.rate==doc["rate"].toInt() && w.frames==doc["frames"].toInteger() &&
        w.stride==doc["stride"].toInt() && doc["hash"].toString().size()==64 &&
        digest(f)==doc["hash"].toString();
}
}

QString EditProject::chunk(const QString &key) const {
    return file+".parts/"+key;
}

bool EditProject::save(QJsonObject next) {
    QLockFile lock(file+".lock");
    if (!lock.tryLock(0) || QFileInfo(file).isSymLink()) return false;
    if (doc.isEmpty()) {
        if (QFileInfo::exists(file)) return false;
    } else {
        QFile previous(file);
        if (!previous.open(QIODevice::ReadOnly) || previous.size()>16*1024*1024 ||
            QJsonDocument::fromJson(previous.readAll()).object()!=doc) return false;
    }
    if (next.value("revision")!=doc.value("revision")) next.remove("preview");
    QSaveFile out(file);
    const auto bytes=QJsonDocument(next).toJson(QJsonDocument::Compact);
    if (bytes.size()>16*1024*1024 || !out.open(QIODevice::WriteOnly) ||
        out.write(bytes)!=bytes.size() || !out.commit()) return false;
    doc=next;
    pending={};
    return true;
}

bool EditProject::create(const QString &path, const QString &input) {
    QFile f(input);
    Wave w;
    if (path.isEmpty() || QFileInfo::exists(path) || !w.read(f)) return false;
    const auto hash=digest(f);
    if (hash.isEmpty()) return false;
    EditProject next;
    next.file=QFileInfo(path).absoluteFilePath();
    if (!next.save({{"version",1},{"source",QFileInfo(input).canonicalFilePath()},
                    {"hash",hash},{"frames",w.frames},{"rate",w.rate},{"stride",w.stride},
                    {"history",QJsonArray{}},{"head",0},{"revision",0}})) return false;
    *this=next;
    return true;
}

namespace {
struct Slice {
    QFile &file;
    Wave wave;
    qint64 start, end;
};

bool writeClips(const QString &dest, std::initializer_list<Slice> slices,
                qint64 padding=0,bool continuation=false) {
    const QFileInfo target(dest);
    if (target.exists() || target.isSymLink() || target.suffix().toLower()!="wav") return false;
    const auto format=slices.begin()->wave;
    qint64 bytes=padding*format.stride;
    for (const auto &s : slices) {
        if (s.wave.rate!=format.rate || s.wave.stride!=format.stride ||
            s.start<0 || s.start>=s.end || s.end>s.wave.frames) return false;
        bytes+=(s.end-s.start)*format.stride;
    }
    if (bytes>0xffffffffLL-44) return false;
    QTemporaryFile out(target.dir().filePath(".clip-XXXXXX"));
    if (!out.open()) return false;
    QDataStream header(&out);
    header.setByteOrder(QDataStream::LittleEndian);
    header.writeRawData("RIFF",4);
    header << quint32(36+bytes);
    header.writeRawData("WAVEfmt ",8);
    header << quint32(16) << quint16(1) << quint16(format.stride/2)
           << quint32(format.rate) << quint32(format.rate*format.stride)
           << quint16(format.stride) << quint16(16);
    header.writeRawData("data",4);
    header << quint32(bytes);
    if (header.status()!=QDataStream::Ok) return false;
    QByteArray last;
    bool audible=false;
    for (const auto &s : slices) {
        if (!s.file.seek(s.wave.offset+s.start*format.stride)) return false;
        qint64 remaining=(s.end-s.start)*format.stride;
        while (remaining>0) {
            if (QThread::currentThread()->isInterruptionRequested()) return false;
            const auto size=qMin<qint64>(block,remaining);
            auto data=s.file.read(size);
            if (data.size()!=size) return false;
            if (continuation && !last.isEmpty()) {
                const auto fade=format.rate/200;
                const auto offset=s.end-s.start-remaining/format.stride;
                for (int i=0;i<data.size() && (offset+i/format.stride<fade || !audible);i+=2) {
                    const auto pos=offset+i/format.stride;
                    const auto sample=qFromLittleEndian<qint16>(data.constData()+i);
                    if (pos<fade) {
                        const auto anchor=qFromLittleEndian<qint16>(last.constData()+i%format.stride);
                        qToLittleEndian(qint16((anchor*(fade-pos)+sample*pos)/fade),data.data()+i);
                    } else if (sample) audible=true;
                }
            }
            if (out.write(data)!=size) return false;
            remaining-=size;
            if (continuation && last.isEmpty() && !remaining) last=data.right(format.stride);
        }
    }
    if (continuation && !audible) return false;
    const QByteArray silence(block,0);
    for (auto remaining=padding*format.stride;remaining>0;) {
        const auto size=qMin<qint64>(block,remaining);
        if (QThread::currentThread()->isInterruptionRequested() || out.write(silence.constData(),size)!=size)
            return false;
        remaining-=size;
    }
    if (!out.flush() || !out.rename(target.absoluteFilePath())) return false;
    out.setAutoRemove(false);
    return true;
}
}

bool EditProject::padForExtension(const QString &input,const QString &dest,int seconds) {
    QFile source(input);
    Wave w;
    return seconds>0 && seconds<3600 && w.read(source) && w.frames<=qint64(3600-seconds)*w.rate &&
           writeClips(dest,{{source,w,0,w.frames}},qint64(seconds)*w.rate);
}

bool EditProject::finishExtension(const QString &input,const QString &generated,const QString &dest,int seconds) {
    QFile source(input), result(generated);
    Wave w, extended;
    return seconds>0 && seconds<3600 && w.read(source) && extended.read(result) &&
           extended.frames==w.frames+qint64(seconds)*w.rate && extended.frames<=qint64(3600)*w.rate &&
           writeClips(dest,{{source,w,0,w.frames},{result,extended,w.frames,extended.frames}},0,true);
}

bool EditProject::crop(const QString &input, const QString &dest, qint64 a, qint64 b) {
    QFile source(input);
    Wave w;
    return w.read(source) && writeClips(dest,{{source,w,a,b}});
}

bool EditProject::split(const QString &input, const QString &directory, qint64 at) {
    QFile source(input);
    Wave w;
    const QFileInfo target(directory);
    if (directory.isEmpty() || target.exists() || target.isSymLink() ||
        !w.read(source) || at<=0 || at>=w.frames) return false;
    QTemporaryDir temp(target.dir().filePath(".split-XXXXXX"));
    if (!temp.isValid() || !writeClips(temp.filePath("01.wav"),{{source,w,0,at}}) ||
        !writeClips(temp.filePath("02.wav"),{{source,w,at,w.frames}}) ||
        !QDir().rename(temp.path(),target.absoluteFilePath())) return false;
    temp.setAutoRemove(false);
    return true;
}

bool EditProject::merge(const QString &first, const QString &second, const QString &dest) {
    QFile a(first), b(second);
    Wave x,y;
    return x.read(a) && y.read(b) && writeClips(dest,{{a,x,0,x.frames},{b,y,0,y.frames}});
}

bool EditProject::encodeMix(const QString &accepted, const QString &dest) {
    if (QThread::currentThread()->isInterruptionRequested()) return false;
    const QFileInfo target(dest);
    const auto suffix=target.suffix().toLower();
    QString codec;
    if (suffix=="mp3") codec="libmp3lame";
    else if (suffix=="opus") codec="libopus";
    else if (suffix=="flac") codec="flac";
    else return false;
    const auto ffmpeg=QStandardPaths::findExecutable("ffmpeg");
    if (ffmpeg.isEmpty() || target.exists() || target.isSymLink()) return false;
    QFile input(accepted);
    Wave wave;
    if (!wave.read(input)) return false;
    QTemporaryDir stage(target.absolutePath()+"/.export-XXXXXX");
    if (!stage.isValid()) return false;
    const auto output=stage.filePath("mix."+suffix);
    QProcess process;
    process.setStandardErrorFile(QProcess::nullDevice());
    process.setStandardOutputFile(QProcess::nullDevice());
    process.start(ffmpeg,{"-nostdin","-v","error","-xerror","-n","-protocol_whitelist","file",
        "-f","wav","-i",QFileInfo(input).absoluteFilePath(),"-map","0:a:0","-map_metadata","-1",
        "-map_chapters","-1","-c:a",codec,output});
    if (!process.waitForStarted()) return false;
    QElapsedTimer timer;
    timer.start();
    while (process.state()!=QProcess::NotRunning) {
        if (QThread::currentThread()->isInterruptionRequested() || timer.elapsed()>120000) {
            process.kill();
            process.waitForFinished();
            return false;
        }
        process.waitForFinished(100);
    }
    return process.exitStatus()==QProcess::NormalExit && process.exitCode()==0 &&
           !QThread::currentThread()->isInterruptionRequested() && QFileInfo(output).size()>0 &&
           QFile::rename(output,target.absoluteFilePath());
}

bool EditProject::importCompressed(const QString &path, const QString &input) {
    const auto suffix=QFileInfo(input).suffix().toLower();
    if (suffix!="mp3" && suffix!="aac" && suffix!="m4a") return false;
    const auto decoder=QStandardPaths::findExecutable("ffmpeg");
    if (decoder.isEmpty() || QFileInfo::exists(path) || !QFileInfo(input).isFile()) return false;
    QTemporaryDir stage(QFileInfo(path).absolutePath()+"/.decode-XXXXXX");
    if (!stage.isValid()) return false;
    const auto decoded=stage.filePath("decoded.wav");
    QProcess process;
    process.setStandardErrorFile(QProcess::nullDevice());
    process.start(decoder,{"-nostdin","-v","error","-xerror","-n","-protocol_whitelist","file",
        "-f",suffix=="m4a" ? "mov" : suffix,"-i",QFileInfo(input).absoluteFilePath(),
        "-map","0:a:0","-map_metadata","-1","-c:a","pcm_s16le","-bitexact",decoded});
    if (!process.waitForFinished(120000)) {
        process.kill();
        process.waitForFinished();
        return false;
    }
    const auto pcm=path+".source.wav";
    if (process.exitStatus()!=QProcess::NormalExit || process.exitCode()!=0 ||
        !QFile::rename(decoded,pcm)) return false;
    if (create(path,pcm)) return true;
    QFile::remove(pcm);
    return false;
}

bool EditProject::open(const QString &path, const QString &relocate) {
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly) || f.size()>16*1024*1024) return false;
    const auto next=QJsonDocument::fromJson(f.readAll()).object();
    f.close();
    QFile input(relocate.isEmpty()?next["source"].toString():relocate);
    Wave w;
    auto head=next["head"].toInt(-1);
    if ((next["version"]!=1 && next["version"]!=2) || !next["history"].isArray() || head<0 ||
        head>next["history"].toArray().size() || next["revision"].toInteger(-1)<0 ||
        !QFileInfo(input).isFile() || !w.read(input) || !matches(w,input,next)) return false;
    if (next.contains("variants") && !next["variants"].isArray()) return false;
    if (next.contains("sections") && !next["sections"].isArray()) return false;
    QSet<QString> ids;
    for (const auto &value : next["sections"].toArray()) {
        const auto item=value.toObject();
        const auto id=item["id"].toString();
        const auto a=item["a"].toInteger(-1), b=item["b"].toInteger(-1);
        if (QUuid(id).isNull() || ids.contains(id) || a<0 || b<=a || b>w.frames ||
            item["name"].toString().trimmed().isEmpty() || !item["locked"].isBool()) return false;
        ids.insert(id);
    }
    EditProject loaded;
    loaded.file=QFileInfo(path).absoluteFilePath();
    loaded.doc=next;
    if (!relocate.isEmpty()) {
        auto updated=next;
        updated["source"]=QFileInfo(input).canonicalFilePath();
        updated["revision"]=loaded.revision()+1;
        if (!loaded.save(updated)) return false;
    }
    *this=loaded;
    return true;
}

bool EditProject::setSection(QString id, QString name, qint64 a, qint64 b, bool locked, QString notes) {
    if (name.trimmed().isEmpty() || a<0 || b<=a || b>frames()) return false;
    auto list=sections();
    int index=0;
    while (index<list.size() && list.at(index).toObject()["id"]!=id) ++index;
    if (id.isEmpty()) id=QUuid::createUuid().toString(QUuid::WithoutBraces);
    else if (index==list.size()) return false;
    QJsonObject item{{"id",id},{"name",name.trimmed()},{"a",a},{"b",b},{"locked",locked},{"notes",notes}};
    if (index==list.size()) list.append(item);
    else list.replace(index,item);
    auto next=doc;
    next["sections"]=list;
    next["version"]=2;
    next["revision"]=revision()+1;
    return save(next);
}

bool EditProject::writable(qint64 a, qint64 b) const {
    if (a<0 || b<=a || b>frames()) return false;
    for (const auto &value : sections()) {
        const auto item=value.toObject();
        if (item["locked"].toBool() && a<item["b"].toInteger() && b>item["a"].toInteger()) return false;
    }
    return true;
}

bool EditProject::openOriginal(QFile &audio) const {
    if (audio.isOpen() || !QFileInfo(source()).isFile()) return false;
    audio.setFileName(source());
    Wave w;
    if (w.read(audio) && matches(w,audio,doc) && audio.seek(0)) return true;
    audio.close();
    return false;
}

bool EditProject::render(const QString &dest, bool preview) const {
    const auto target=QFileInfo(dest).absoluteFilePath();
    if (!target.endsWith(".wav",Qt::CaseInsensitive) || QFileInfo(dest)==QFileInfo(source()) ||
        QFileInfo(dest)==QFileInfo(file) || target==file || target==source() || target.startsWith(file+".parts/") ||
        QFileInfo(dest).isSymLink() || (preview && pending.isEmpty())) return false;
    QFile f(source());
    Wave w;
    if (!w.read(f) || !matches(w,f,doc) || !f.seek(0)) return false;
    QSaveFile out(dest);
    if (!out.open(QIODevice::WriteOnly)) return false;
    Hash check(Hash::Sha256);
    while (!f.atEnd()) {
        if (QThread::currentThread()->isInterruptionRequested()) return false;
        const auto bytes=f.read(block);
        if (bytes.isEmpty() || out.write(bytes)!=bytes.size()) return false;
        check.addData(bytes);
    }
    if (check.result().toHex()!=doc["hash"].toString().toLatin1()) return false;
    const auto history=doc["history"].toArray();
    const int head=doc["head"].toInt();
    for (int i=0; i<head+int(preview); ++i) {
        const auto patch=i==head ? pending : history.at(i).toObject();
        const auto a=patch["a"].toInteger(-1), b=patch["b"].toInteger(-1);
        const auto key=patch["chunk"].toString();
        if (a<0 || b<=a || b>w.frames || key.size()!=64 ||
            QByteArray::fromHex(key.toLatin1()).toHex()!=key.toLatin1()) return false;
        QFile data(chunk(key));
        if (!data.open(QIODevice::ReadOnly) || data.size()!=(b-a)*w.stride ||
            !out.seek(w.offset+a*w.stride)) return false;
        Hash hash(Hash::Sha256);
        while (!data.atEnd()) {
            if (QThread::currentThread()->isInterruptionRequested()) return false;
            auto bytes=data.read(block);
            if (bytes.isEmpty() || out.write(bytes)!=bytes.size()) return false;
            hash.addData(bytes);
        }
        if (hash.result().toHex()!=key.toLatin1()) return false;
    }
    return !QThread::currentThread()->isInterruptionRequested() && out.commit();
}

bool EditProject::propose(const QString &audio, qint64 a, qint64 b, qint64 expected, QJsonObject recipe) {
    return preparePatch(audio,a,b,expected,recipe,Mix::Replacement);
}

bool EditProject::proposeCrossfade(const QString &audio, qint64 a, qint64 b) {
    return preparePatch(audio,a,b,revision(),{{"operation","crossfade"}},Mix::Crossfade);
}

bool EditProject::proposeFade(qint64 a, qint64 b, bool rising) {
    return preparePatch({},a,b,revision(),{{"operation",rising ? "fade_in" : "fade_out"}},
                        rising ? Mix::FadeIn : Mix::FadeOut);
}

bool EditProject::preparePatch(const QString &audio, qint64 a, qint64 b, qint64 expected,
                               QJsonObject recipe, Mix mode) {
    pending={};
    const bool replacement=mode==Mix::Replacement;
    const bool incoming=replacement || mode==Mix::Crossfade;
    if (revision()!=expected || !writable(a,b) || b-a<(replacement ? rate()/100 : 2)) return false;
    QFile generated(audio);
    Wave w;
    const int stride=doc["stride"].toInt();
    if (incoming && (!w.read(generated) || w.rate!=rate() || w.frames!=frames() ||
        w.stride!=stride || !generated.seek(w.offset+a*stride))) return false;
    if (QFileInfo(file+".parts").isSymLink() || !QDir().mkpath(file+".parts")) return false;
    QTemporaryDir temp;
    if (!temp.isValid() || !render(temp.filePath("base.wav"))) return false;
    QFile base(temp.filePath("base.wav"));
    Wave original;
    if (!original.read(base) || !base.seek(original.offset+a*stride)) return false;
    QLockFile lock(file+".lock");
    if (!lock.tryLock(0)) return false;
    QTemporaryFile data(chunk("pending-XXXXXX"));
    if (!data.open()) return false;
    Hash hash(Hash::Sha256);
    bool changed=false, audible=false;
    const qint64 fade=replacement ? rate()/200 : b-a-1;
    for (qint64 frame=a; frame<b;) {
        if (QThread::currentThread()->isInterruptionRequested()) return false;
        const int n=int(qMin<qint64>(block,(b-frame)*stride));
        const auto previous=base.read(n);
        auto bytes=incoming ? generated.read(n) : previous;
        if (bytes.size()!=n || previous.size()!=n) return false;
        for (int i=0; i<n; i+=2) {
            auto sample=bytes.data()+i;
            const auto value=qFromLittleEndian<qint16>(sample);
            const auto before=qFromLittleEndian<qint16>(previous.constData()+i);
            const qint64 pos=frame+i/stride;
            const auto weight=replacement ? qMin(fade,qMin(pos-a,b-1-pos))
                                          : (mode==Mix::FadeOut ? b-1-pos : pos-a);
            const auto mixed=incoming ? qint16((before*(fade-weight)+value*weight)/fade)
                                         : qint16(before*weight/(b-a-1));
            qToLittleEndian(mixed,sample);
            changed |= mixed!=before;
            audible |= mixed!=0 && (!replacement || weight==fade);
        }
        if (data.write(bytes)!=n) return false;
        hash.addData(bytes);
        frame+=n/stride;
    }
    if (!changed || !audible || !data.flush()) return false;
    const auto key=QString::fromLatin1(hash.result().toHex());
    if (!QFileInfo::exists(chunk(key))) {
        if (!data.rename(chunk(key))) return false;
        data.setAutoRemove(false);
    } else {
        QFile existing(chunk(key));
        if (!existing.open(QIODevice::ReadOnly) || digest(existing)!=key) return false;
    }
    pending={{"a",a},{"b",b},{"chunk",key},{"recipe",recipe},{"base",revision()}};
    return true;
}

bool EditProject::autosavePreview() {
    if (pending.isEmpty() || pending.value("base").toInteger(-1)!=revision()) return false;
    auto next=doc;
    next["version"]=2;
    next["preview"]=pending;
    const auto item=pending;
    if (!save(next)) return false;
    pending=item;
    return true;
}

bool EditProject::recoverPreview(const QString &dest) {
    pending={};
    const auto item=doc.value("preview").toObject();
    if (item.value("base").toInteger(-1)!=revision() ||
        !writable(item.value("a").toInteger(-1),item.value("b").toInteger(-1))) return false;
    pending=item;
    if (render(dest,true)) return true;
    pending={};
    return false;
}

bool EditProject::discardPreview() {
    auto next=doc;
    next.remove("preview");
    return !doc.contains("preview") || save(next);
}

bool EditProject::saveVariant(QString label) {
    label=label.trimmed();
    if (pending.isEmpty() || label.isEmpty() || pending["base"].toInteger()!=revision()) return false;
    auto item=pending;
    item["label"]=label;
    item["id"]=QUuid::createUuid().toString(QUuid::WithoutBraces);
    auto next=doc;
    auto list=next["variants"].toArray();
    list.append(item);
    next.remove("preview");
    next["variants"]=list;
    next["version"]=2;
    if (!save(next)) return false;
    pending=item;
    return true;
}

QJsonArray EditProject::variants(qint64 a, qint64 b) const {
    QJsonArray out;
    if (!writable(a,b)) return out;
    for (const auto &value : doc["variants"].toArray()) {
        const auto item=value.toObject();
        if (item["base"].toInteger(-1)==revision() && item["a"].toInteger(-1)==a &&
            item["b"].toInteger(-1)==b && !QUuid(item["id"].toString()).isNull())
            out.append(item);
    }
    return out;
}

bool EditProject::recallVariant(const QString &id, qint64 a, qint64 b) {
    pending={};
    for (const auto &item : variants(a,b)) {
        if (item.toObject()["id"]==id) {
            pending=item.toObject();
            return true;
        }
    }
    return false;
}

bool EditProject::cleanUnused() {
    QLockFile lock(file+".lock");
    if (!lock.tryLock(0) || QFileInfo(file+".parts").isSymLink()) return false;
    QFile current(file);
    if (!current.open(QIODevice::ReadOnly) || current.size()>16*1024*1024 ||
        QJsonDocument::fromJson(current.readAll()).object()!=doc) return false;
    QSet<QString> used{pending.value("chunk").toString(),preview().value("chunk").toString()};
    for (const auto &group : {doc["history"].toArray(),doc.value("variants").toArray()})
        for (const auto &value : group) used.insert(value.toObject()["chunk"].toString());
    const QDir directory(file+".parts");
    const auto files=directory.entryInfoList(QDir::Files|QDir::NoSymLinks);
    for (const auto &entry : files) {
        const auto key=entry.fileName();
        if (key.size()!=64 || used.contains(key) || entry==QFileInfo(source())) continue;
        QFile candidate(entry.absoluteFilePath());
        if (!candidate.open(QIODevice::ReadOnly) || digest(candidate)!=key) continue;
        candidate.close();
        if (!candidate.remove()) return false;
    }
    return true;
}

bool EditProject::accept() {
    if (pending.isEmpty() || pending["base"].toInteger()!=revision()) return false;
    QTemporaryDir temp;
    if (!temp.isValid() || !render(temp.filePath("verify.wav"),true)) return false;
    auto history=doc["history"].toArray();
    while (history.size()>doc["head"].toInt()) history.removeLast();
    history.append(pending);
    auto next=doc;
    next.insert("history",history);
    next.insert("head",int(history.size()));
    next.insert("revision",revision()+1);
    return save(next);
}

bool EditProject::move(int step) {
    const auto head=doc["head"].toInt()+step;
    if ((step!=1 && step!=-1) || head<0 || head>doc["history"].toArray().size()) return false;
    const auto patch=doc["history"].toArray().at(qMin(head,head-step)).toObject();
    if (!writable(patch["a"].toInteger(-1),patch["b"].toInteger(-1))) return false;
    auto next=doc;
    next.insert("head",head);
    next.insert("revision",revision()+1);
    return save(next);
}

QList<int> EditProject::peaks(const QString &path) const {
    QFile f(path);
    Wave wave;
    if (!wave.read(f) || !f.seek(wave.offset)) return {};
    QList<int> values(4096,0);
    qint64 frame=0;
    while (frame<wave.frames) {
        const auto n=qMin<qint64>(block,(wave.frames-frame)*wave.stride);
        const auto bytes=f.read(n);
        if (bytes.size()!=n) return {};
        for (int i=0;i<n;i+=2) {
            auto &peak=values[(frame+i/wave.stride)*values.size()/wave.frames];
            peak=qMax(peak,qAbs(int(qFromLittleEndian<qint16>(bytes.constData()+i))));
        }
        frame+=n/wave.stride;
    }
    return values;
}

QString EditProject::vocalDigest(const QString &path) const {
    QFile input(path);
    Wave wave;
    if (!QFileInfo(path).isFile() || input.size()>16*1024*1024 || !wave.read(input) ||
        wave.rate!=rate() || wave.frames!=frames() || wave.stride!=doc["stride"].toInt()) return {};
    return digest(input);
}

bool EditProject::proposeStem(const QString &oldStem,const QString &newStem,
                              qint64 a,qint64 b,qint64 expected,bool locked,
                              const QString &expectedOld,const QString &expectedNew) {
    if (locked || expected!=revision() || a<0 || b>frames() || b<=a) return false;
    pending={};
    QTemporaryDir dir;
    const auto path=dir.filePath("delta.wav");
    if (!dir.isValid() || !render(path)) return false;
    QFile old(oldStem), replacement(newStem), mix(path);
    Wave left,right,master;
    if (!left.read(old) || !right.read(replacement) || !master.read(mix)) return false;
    for (auto *w : {&left,&right})
        if (w->rate!=master.rate || w->stride!=master.stride || w->frames!=master.frames)
            return false;
    auto previous=digest(old), next=digest(replacement);
    if (previous.isEmpty() || next.isEmpty() || previous==next) return false;
    if ((!expectedOld.isEmpty() || !expectedNew.isEmpty()) &&
        (previous!=expectedOld || next!=expectedNew)) return false;
    mix.close();
    if (!mix.open(QIODevice::ReadWrite) || !mix.seek(master.offset+a*master.stride) ||
        !old.seek(left.offset+a*left.stride) || !replacement.seek(right.offset+a*right.stride))
        return false;
    for (qint64 remaining=(b-a)*master.stride;remaining>0;) {
        const auto n=qMin<qint64>(block,remaining);
        const auto pos=mix.pos();
        auto data=mix.read(n);
        const auto removed=old.read(n), added=replacement.read(n);
        if (data.size()!=n || removed.size()!=n || added.size()!=n) return false;
        for (int i=0;i<n;i+=2) {
            const int value=int(qFromLittleEndian<qint16>(data.constData()+i))
                           +qFromLittleEndian<qint16>(added.constData()+i)
                           -qFromLittleEndian<qint16>(removed.constData()+i);
            if (value<-32768 || value>32767) return false;
            qToLittleEndian(qint16(value),data.data()+i);
        }
        if (!mix.seek(pos) || mix.write(data)!=n) return false;
        remaining-=n;
    }
    if (!mix.flush() || digest(old)!=previous || digest(replacement)!=next) return false;
    mix.close();
    return propose(path,a,b,expected,{{"target",previous},{"replacement",next},{"operation","stem_delta"}});
}

QJsonArray EditProject::tracks() const {
    const auto history=doc["history"].toArray();
    for (int i=doc["head"].toInt()-1;i>=0;--i) {
        const auto recipe=history[i].toObject().value("recipe").toObject();
        if (recipe["operation"]=="tracks") return recipe["tracks"].toArray();
    }
    return {};
}

bool EditProject::proposeTracks(const QJsonArray &inputs,qint64 a,qint64 b,bool unlock) {
    pending={};
    if (inputs.isEmpty() || inputs.size()>16 || !writable(a,b)) return false;
    const int stride=doc.value("stride").toInt();
    QSet<QString> required,seen;
    if (!unlock) {
        for (const auto &entry : tracks()) {
            const auto track=entry.toObject();
            if (track["locked"].toBool()) required.insert(track["hash"].toString());
        }
    }
    struct Channel {
        QFile file;
        Wave wave;
        int gain;
        QString hash;
    };
    Channel channels[16];
    QJsonArray verified;
    bool solo=false;
    for (const auto &entry : inputs) solo |= entry.toObject().value("solo").toBool();
    for (int i=0;i<inputs.size();++i) {
        const auto track=inputs[i].toObject();
        auto &channel=channels[i];
        const QFileInfo info(track["path"].toString());
        if (!info.isAbsolute() || !info.isFile() || info.isSymLink()) return false;
        channel.file.setFileName(info.absoluteFilePath());
        auto &w=channel.wave;
        if (!w.read(channel.file) || w.rate!=rate() || w.frames!=frames() || w.stride!=stride) return false;
        channel.hash=digest(channel.file);
        if (channel.hash.isEmpty() || seen.contains(channel.hash) ||
            (track.contains("hash") && track["hash"]!=channel.hash)) return false;
        seen.insert(channel.hash);
        const int gain=track["gain"].toInt(-1);
        const bool locked=track["locked"].toBool(),mute=track["mute"].toBool(),selected=track["solo"].toBool();
        if (gain<0 || gain>200 || (locked && (gain!=100 || mute || selected))) return false;
        if (locked) required.remove(channel.hash);
        channel.gain=(mute || (solo && !selected && !locked))?0:gain;
        verified.append(QJsonObject{{"path",info.absoluteFilePath()},{"hash",channel.hash},
            {"gain",gain},{"locked",locked},{"mute",mute},{"solo",selected}});
        if (!channel.file.seek(w.offset+a*stride)) return false;
    }
    if (!required.isEmpty()) return false;
    QTemporaryDir temp;
    const auto path=temp.filePath("tracks.wav");
    if (!temp.isValid() || !render(path)) return false;
    QFile out(path);
    Wave master;
    if (!master.read(out)) return false;
    out.close();
    if (!out.open(QIODevice::ReadWrite) || !out.seek(master.offset+a*stride)) return false;
    for (qint64 remaining=(b-a)*stride;remaining>0;) {
        if (QThread::currentThread()->isInterruptionRequested()) return false;
        const int size=int(qMin<qint64>(remaining,block));
        QList<int> sums(size/2,0);
        for (int i=0;i<inputs.size();++i) {
            auto &channel=channels[i];
            const auto data=channel.file.read(size);
            if (data.size()!=size) return false;
            for (int j=0;j<size;j+=2)
                sums[j/2]+=qFromLittleEndian<qint16>(data.constData()+j)*channel.gain;
        }
        QByteArray data(size,Qt::Uninitialized);
        for (int j=0;j<size;j+=2) {
            const int value=sums[j/2]/100;
            if (value<-32768 || value>32767) return false;
            qToLittleEndian(qint16(value),data.data()+j);
        }
        if (out.write(data)!=size) return false;
        remaining-=size;
    }
    if (!out.flush()) return false;
    out.close();
    for (int i=0;i<inputs.size();++i)
        if (digest(channels[i].file)!=channels[i].hash) return false;
    return propose(path,a,b,revision(),{{"operation","tracks"},{"tracks",verified}});
}
