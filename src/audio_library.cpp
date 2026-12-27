#include <QDataStream>
#include <QElapsedTimer>
#include <QThread>
#include <QTemporaryDir>
#include <QProcess>
#include <QStandardPaths>
#include <QImageReader>
#include <QBuffer>
#include <cstring>
#include <QMimeDatabase>
#include <limits>
#include <QUuid>
#include <QTemporaryFile>
#include <QCryptographicHash>
#include <QLockFile>
#include "audio_library.h"
#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QSaveFile>
#include <QSet>
#include <utility>

namespace {
constexpr int maxRecord=16*1024*1024;
QByteArray digest(const QByteArray &bytes)
{
    return QCryptographicHash::hash(bytes,QCryptographicHash::Sha256);
}
QString identity(const QString &path)
{
    const QFileInfo info(path);
    const auto canonical = info.canonicalFilePath();
    return canonical.isEmpty() ? info.absoluteFilePath() : canonical;
}
}
AudioLibrary::AudioLibrary(QString path) : filename(std::move(path)) {}
void AudioLibrary::indexRecord(const QJsonObject &record,qint64 offset,const QByteArray &bytes)
{
    QJsonObject summary, facts;
    for (auto key : {"title","path","date"})
        if (record[key].isString()) summary.insert(key,record[key]);
    const auto meta=record["meta"].toObject()["metas"].toObject();
    for (auto key : {"bpm","duration","seed"})
        if (meta[key].isDouble() || meta[key].isString()) facts.insert(key,meta[key]);
    summary["meta"]=QJsonObject{{"metas",facts}};
    items.append(summary);
    entries.append(Entry{offset,bytes.size(),digest(bytes)});
}

bool AudioLibrary::load(QString *error)
{
    if (!QFileInfo::exists(filename)) {
        readable=fileHash.isEmpty() && readable;
        if (!readable && error) *error=filename;
        return readable;
    }
    readable=false;
    QFile file(filename);
    if (!file.open(QIODevice::ReadOnly)) {
        if (error) *error=file.errorString();
        return false;
    }
    if (error) *error=filename;
    AudioLibrary next(filename);
    QCryptographicHash hash(QCryptographicHash::Sha256);
    // Frame one object at a time. Qt validates the full syntax of each object.
    enum State { Begin, First, Required, Object, Separator, End } state=Begin;
    QByteArray bytes;
    qint64 pos=0,start=0;
    int depth=0;
    bool quoted=false,escaped=false;
    while (!file.atEnd()) {
        auto block=file.read(65536);
        if (block.isEmpty()) return false;
        hash.addData(block);
        if (!pos && block.startsWith("\xef\xbb\xbf")) { block.remove(0,3); pos=3; }
        for (char c : block) {
            ++pos;
            if (state==Object) {
                if (bytes.size()>=maxRecord) return false;
                bytes.append(c);
                if (escaped) escaped=false;
                else if (quoted && c=='\\') escaped=true;
                else if (c=='"') quoted=!quoted;
                else if (!quoted && c=='{') ++depth;
                else if (!quoted && c=='}' && --depth==0) {
                    const auto doc=QJsonDocument::fromJson(bytes);
                    if (!doc.isObject()) return false;
                    next.indexRecord(doc.object(),start,bytes);
                    bytes.clear();
                    state=Separator;
                }
            } else if (c==' ' || c=='\t' || c=='\r' || c=='\n') continue;
            else if (state==Begin && c=='[') state=First;
            else if ((state==First || state==Separator) && c==']') state=End;
            else if (state==Separator && c==',') state=Required;
            else if ((state==First || state==Required) && c=='{') {
                start=pos-1;
                bytes.append(c);
                depth=1;
                state=Object;
            } else return false;
        }
    }
    if (state!=End || file.error()!=QFile::NoError) return false;
    next.fileHash=hash.result();
    *this=std::move(next);
    if (error) error->clear();
    return true;
}

QByteArray AudioLibrary::raw(int index) const
{
    if (!readable || index<0 || index>=entries.size()) return {};
    const auto &entry=entries.at(index);
    QFile file(filename);
    if (!file.open(QIODevice::ReadOnly) || !file.seek(entry.offset)) return {};
    auto bytes=file.read(entry.size);
    return digest(bytes)==entry.hash ? bytes : QByteArray{};
}

QJsonObject AudioLibrary::detail(int index) const
{
    return QJsonDocument::fromJson(raw(index)).object();
}

bool AudioLibrary::save(const QJsonObject &added,const AudioLibrary *incoming,const QList<int> &indices,QString *error,int replace)
{
    if (error) *error=filename;
    if (!readable || !QDir().mkpath(QFileInfo(filename).absolutePath())) return false;
    QLockFile lock(filename+".lock");
    if (!lock.tryLock()) return false;
    QFile old(filename);
    if (old.exists()) {
        QCryptographicHash check(QCryptographicHash::Sha256);
        if (!old.open(QIODevice::ReadOnly) || !check.addData(&old) || check.result()!=fileHash) return false;

    } else if (!fileHash.isEmpty()) return false;
    QSaveFile out(filename);
    if (!out.open(QIODevice::WriteOnly)) return false;
    AudioLibrary next(filename);
    QCryptographicHash hash(QCryptographicHash::Sha256);
    auto write=[&](const QByteArray &data) {
        hash.addData(data);
        return out.write(data)==data.size();
    };
    auto append=[&](const QJsonObject &record,const QByteArray &data) {
        if (data.isEmpty() || data.size()>maxRecord || (!next.items.isEmpty() && !write(",\n"))) return false;
        next.indexRecord(record,out.pos(),data);
        return write(data);
    };
    if (!write("[\n")) return false;
    if (replace<0 && !added.isEmpty() && !append(added,QJsonDocument(added).toJson(QJsonDocument::Compact))) return false;
    for (int i=0;i<items.size();++i) {
        if (i==replace) {
            if (!append(added,QJsonDocument(added).toJson(QJsonDocument::Compact))) return false;
            continue;
        }
        const auto &entry=entries.at(i);
        if (!old.seek(entry.offset)) return false;
        const auto data=old.read(entry.size);
        if (digest(data)!=entry.hash || !append(items.at(i).toObject(),data)) return false;
    }
    old.close();
    for (int i : indices) {
        auto record=incoming->detail(i);
        if (record.isEmpty()) return false;
        const auto path=record["path"].toString();
        record["path"]=identity(QFileInfo(incoming->filename).dir().absoluteFilePath(path));
        if (!append(record,QJsonDocument(record).toJson(QJsonDocument::Compact))) return false;
    }
    if (!write("\n]\n") || !out.commit()) return false;
    next.fileHash=hash.result();
    *this=std::move(next);
    if (error) error->clear();
    return true;
}

bool AudioLibrary::add(const QJsonObject &record,QString *error)
{
    const auto path=record["path"].toString();
    if (!readable || path.isEmpty() || !QFileInfo(path).isFile()) return false;
    const auto key=identity(path);
    for (const auto &entry : std::as_const(items))
        if (identity(entry.toObject()["path"].toString())==key) return true;
    return save(record,nullptr,{},error);
}

int AudioLibrary::importFile(const QString &path,QString *error)
{
    AudioLibrary incoming(path);
    if (!QFileInfo(path).isFile() || !incoming.load(error)) return -1;
    QSet<QString> seen;
    for (const auto &entry : std::as_const(items)) seen.insert(identity(entry.toObject()["path"].toString()));
    QList<int> indices;
    for (int i=0;i<incoming.items.size();++i) {
        const auto name=incoming.items.at(i).toObject()["path"].toString();
        const auto key=identity(QFileInfo(path).dir().absoluteFilePath(name));
        if (name.isEmpty() || seen.contains(key) || !QFileInfo(key).isFile()) continue;
        seen.insert(key);
        indices.append(i);
    }
    if (!indices.isEmpty() && !save({},&incoming,indices,error)) return -1;
    return int(indices.size());
}

QJsonObject AudioLibrary::readCover(const QString &path)
{
    QFile source(path);
    if (!QFileInfo(path).isFile() || !source.open(QIODevice::ReadOnly) ||
        source.size()>8*1024*1024) return {};
    QImageReader reader(&source);
    const auto format=reader.format();
    if (format!="png" && format!="jpeg") return {};
    const auto size=reader.size();
    if (size.isEmpty() || size.width()>4096 || size.height()>4096) return {};
    reader.setAutoTransform(true);
    auto image=reader.read();
    if (image.isNull()) return {};
    if (qMax(image.width(),image.height())>512)
        image=image.scaled(512,512,Qt::KeepAspectRatio,Qt::SmoothTransformation);
    image=image.convertToFormat(QImage::Format_RGBA8888);
    // Copy pixels only. File text, location, profiles and source paths stay private.
    QImage clean(image.size(),QImage::Format_RGBA8888);
    if (clean.isNull()) return {};
    for (int y=0;y<image.height();++y)
        std::memcpy(clean.scanLine(y),image.constScanLine(y),image.width()*4);
    QBuffer out;
    if (!out.open(QIODevice::WriteOnly) || !clean.save(&out,"PNG")) return {};
    const auto &png=out.data();
    return {{"type","image/png"},{"sha256",QString::fromLatin1(digest(png).toHex())},
            {"data",QString::fromLatin1(png.toBase64())}};
}

QByteArray AudioLibrary::coverBytes(const QJsonObject &cover)
{
    const auto data=cover["data"].toString();
    if (cover.size()!=3 || cover["type"]!="image/png" || data.isEmpty() || data.size()>1500000) return {};
    auto png=QByteArray::fromBase64(data.toLatin1(),QByteArray::AbortOnBase64DecodingErrors);
    if (png.isEmpty() || cover["sha256"]!=QString::fromLatin1(digest(png).toHex())) return {};
    QBuffer buffer(&png);
    if (!buffer.open(QIODevice::ReadOnly)) return {};
    QImageReader reader(&buffer,"png");
    reader.setAutoDetectImageFormat(false);
    const auto size=reader.size();
    if (size.isEmpty() || size.width()>512 || size.height()>512) return {};
    const auto image=reader.read();
    if (image.isNull() || !image.textKeys().isEmpty()) return {};
    return png;
}

namespace {
bool validFields(const QJsonObject &fields)
{
    static const QSet<QString> keys{"title","artist","album","genre","language","lyrics"};
    for (auto it=fields.begin();it!=fields.end();++it) {
        if (it.key()=="cover") {
            if (AudioLibrary::coverBytes(it.value().toObject()).isEmpty()) return false;
            continue;
        }
        const auto value=it.value().toString();
        if (!keys.contains(it.key()) || value.trimmed().isEmpty() || value.contains(QChar::Null) ||
            value.size()>(it.key()=="lyrics" ? 65536 : 256)) return false;
    }
    return true;
}

bool validSong(const QJsonObject &song)
{
    const auto id=song["id"].toString();
    return song.size()==5 && song["version"]==1 && song["origin"]=="user" &&
        !QUuid(id).isNull() && QUuid(id).toString(QUuid::WithoutBraces)==id &&
        song["revision"].toInt()>0 && song["fields"].isObject() && validFields(song["fields"].toObject());
}
}

bool AudioLibrary::setSong(int index,const QJsonObject &expected,const QJsonObject &fields)
{
    auto record=detail(index);
    if (record.isEmpty() || !validFields(fields)) return false;
    if (record.contains("song")) {
        if (!validSong(expected) || record["song"]!=expected) return false;
        if (expected["fields"]==fields) return true;
    } else if (!expected.isEmpty() || fields.isEmpty()) return false;
    const auto id=expected.isEmpty() ? QUuid::createUuid().toString(QUuid::WithoutBraces)
                                     : expected["id"].toString();
    const int revision=expected["revision"].toInt();
    if (revision==std::numeric_limits<int>::max()) return false;
    record["song"]=QJsonObject{{"version",1},{"id",id},{"revision",revision+1},
                               {"origin","user"},{"fields",fields}};
    return save(record,nullptr,{},nullptr,index);
}

namespace {
bool writeNewJson(const QString &path,const QJsonDocument &document)
{
    const QFileInfo target(path);
    if (target.suffix().toLower()!="json" || target.exists() || target.isSymLink()) return false;
    QTemporaryFile out(target.dir().filePath(".song-XXXXXX"));
    const auto bytes=document.toJson(QJsonDocument::Indented);
    if (!out.open() || out.write(bytes)!=bytes.size() || !out.flush() ||
        !out.rename(target.absoluteFilePath())) return false;
    out.setAutoRemove(false);
    return true;
}
}

bool AudioLibrary::exportSettings(int index,const QString &expectedPath,const QJsonArray &schema,
                                  const QString &path) const
{
    const auto record=detail(index);
    if (expectedPath.isEmpty() || record["path"]!=expectedPath) return false;
    auto snapshot=record["project"].toObject();
    const auto nested=snapshot["values"].toObject();
    for (auto it=nested.begin();it!=nested.end();++it) snapshot.insert(it.key(),it.value());
    if (!snapshot.contains("caption")) snapshot.insert("caption",snapshot.value("prompt"));

    QJsonObject result;
    auto copy=[&](const QString &key) {
        const auto value=snapshot.value(key);
        if (value.isString() || value.isBool() || value.isDouble()) result.insert(key,value);
    };
    for (const auto key : {"title","caption","lyrics","instrumental","input_mode"}) copy(key);
    for (const auto &entry : schema) copy(entry.toObject()["key"].toString());
    return !result.isEmpty() && writeNewJson(path,QJsonDocument(result));
}

bool AudioLibrary::exportSong(int index,const QJsonObject &expected,const QString &path) const
{
    return validSong(expected) && !expected["fields"].toObject().isEmpty() &&
        detail(index)["song"]==expected && writeNewJson(path,QJsonDocument(expected));
}

bool AudioLibrary::exportPlayer(int index,const QString &expectedPath,const QString &path) const
{
    const auto record=detail(index);
    const QFileInfo source(expectedPath);
    // Match the desktop Player's Resonance history reader, including legacy
    // records without explicit completion fields.
    static const QSet<QString> formats{"wav","mp3","flac","ogg","opus","m4a","aac","aiff","aif","wma","alac","mp4"};
    if (!formats.contains(source.suffix().toLower()) ||
        (record.contains("status") && record["status"]!="completed") ||
        (record.contains("completed") && !record["completed"].toBool())) return false;
    if (record["path"]!=expectedPath || !source.isAbsolute() || !source.isFile() ||
        !source.isReadable() || source.isSymLink() || source.size()==0) return false;
    const auto local=source.canonicalFilePath();
    if (local.isEmpty() || local.startsWith("//")) return false;
    const auto mime=QMimeDatabase().mimeTypeForFile(local,QMimeDatabase::MatchContent);
    if (!mime.name().startsWith("audio/") && !mime.inherits("application/ogg")) return false;
    const auto song=record["song"].toObject();
    QString title;
    if (validSong(song)) title=song["fields"].toObject()["title"].toString();
    if (title.isEmpty()) title=record["title"].toString(source.completeBaseName());
    const QJsonArray tracks{QJsonObject{{"title",title},{"path",local}}};
    return writeNewJson(path,QJsonDocument(tracks));
}

namespace {
bool runMediaTool(const QString &tool,const QStringList &args,QByteArray *result=nullptr)
{
    const auto exe=QStandardPaths::findExecutable(tool);
    if (exe.isEmpty()) return false;
    QProcess process;
    process.setStandardErrorFile(QProcess::nullDevice());
    process.start(exe,args);
    if (!process.waitForStarted()) return false;
    QElapsedTimer elapsed;
    elapsed.start();
    while (process.state()!=QProcess::NotRunning) {
        if (QThread::currentThread()->isInterruptionRequested() || elapsed.elapsed()>120000 ||
            process.bytesAvailable()>2*1024*1024) {
            process.kill();
            process.waitForFinished();
            return false;
        }
        process.waitForFinished(100);
    }
    if (result) *result=process.readAllStandardOutput();
    return process.exitStatus()==QProcess::NormalExit && process.exitCode()==0;
}

bool writeAsset(const QString &path,const QByteArray &bytes)
{
    QFile file(path);
    return file.open(QIODevice::WriteOnly|QIODevice::NewOnly) && file.write(bytes)==bytes.size() && file.flush();
}
}

bool AudioLibrary::taggedAudio(const QString &source,const QJsonObject &fields,const QString &path)
{
    const QFileInfo input(source), target(path);
    const auto format=input.suffix().toLower();
    const auto codec=target.suffix().toLower();
    if (codec!="flac" && codec!="mp3" && codec!="opus") return false;
    const bool copy=format==codec;
    const auto demuxer=format=="opus"?QString("ogg"):format;
    if (!input.isFile() || (!copy && format!="wav" && format!="flac") || fields.isEmpty() ||
        !validFields(fields) || target.exists() ||
        target.isSymLink()) return false;
    QByteArray inputCodec;
    if (!runMediaTool("ffprobe",{"-v","error","-protocol_whitelist","file","-f",demuxer,
            "-select_streams","a:0","-show_entries","stream=codec_name","-of","csv=p=0",
            input.absoluteFilePath()},&inputCodec) ||
        inputCodec.trimmed()!=(format=="wav"?QByteArray("pcm_s16le"):format.toLatin1())) return false;
    QTemporaryDir stage(target.absolutePath()+"/.song-XXXXXX");
    if (!stage.isValid()) return false;
    const auto output=stage.filePath("track."+codec);
    const auto metadata=stage.filePath("details.ffmeta");
    const auto cover=coverBytes(fields["cover"].toObject());
    auto text=fields;
    text.remove("cover");
    // Keep user text out of process arguments and escape FFmetadata delimiters.
    QByteArray data=";FFMETADATA1\n";
    for (auto it=text.begin();it!=text.end();++it) {
        data+=it.key().toUtf8()+'=';
        for (const auto c : it.value().toString().toUtf8()) {
            if (QByteArrayLiteral("\\=;#\n").contains(c)) data+='\\';
            data+=c;
        }
        data+='\n';
    }
    // Ogg Opus carries a FLAC picture block in its Vorbis comments.
    if (codec=="opus" && !cover.isEmpty()) {
        const auto size=QImage::fromData(cover,"PNG").size();
        QByteArray picture;
        QDataStream binary(&picture,QIODevice::WriteOnly);
        binary.setByteOrder(QDataStream::BigEndian);
        binary << quint32(3) << quint32(9);
        binary.writeRawData("image/png",9);
        binary << quint32(0) << quint32(size.width()) << quint32(size.height())
               << quint32(32) << quint32(0) << quint32(cover.size());
        picture.append(cover);
        data+="METADATA_BLOCK_PICTURE="+picture.toBase64()+'\n';
    }
    if (!writeAsset(metadata,data)) return false;
    QStringList args{"-nostdin","-v","error","-xerror","-n","-protocol_whitelist","file","-f",demuxer,
                     "-i",input.absoluteFilePath(),"-f","ffmetadata","-i",metadata};
    const bool attach=!cover.isEmpty() && codec!="opus";
    if (attach) {
        const auto png=stage.filePath("art.png");
        if (!writeAsset(png,cover)) return false;
        args << "-f" << "image2" << "-i" << png;
    }
    args += QStringList{"-map","0:a:0",
                     "-map_metadata","1","-map_metadata:s","-1","-map_chapters","-1",
                     "-c:a",copy?"copy":codec=="opus"?"libopus":codec=="mp3"?"libmp3lame":"flac"};
    if (!copy && codec=="mp3") args << "-q:a" << "2";
    if (!copy && codec=="opus") args << "-b:a" << "160k";
    if (attach) {
        args << "-map" << "2:v:0" << "-c:v" << "copy" << "-disposition:v" << "attached_pic";
    }
    args << output;
    if (!runMediaTool("ffmpeg",args)) return false;
    QByteArray json;
    if (!runMediaTool("ffprobe",{"-v","error","-of","json","-show_entries",
            "format_tags:stream=codec_name:stream_tags",output},&json)) return false;
    const auto probe=QJsonDocument::fromJson(json).object();
    auto tags=probe["format"].toObject()["tags"].toObject();
    const auto streams=probe["streams"].toArray();
    if (streams.size()!=(cover.isEmpty()?1:2) ||
        streams.first().toObject()["codec_name"]!=codec) return false;
    if (codec=="opus") tags=streams.first().toObject()["tags"].toObject();
    tags.remove("encoder");
    if (tags!=text) return false;
    if (!cover.isEmpty()) {
        QByteArray png;
        if (!runMediaTool("ffmpeg",{"-nostdin","-v","error","-i",output,"-map","0:v:0",
                          "-c","copy","-f","image2pipe","pipe:1"},&png) || png!=cover) return false;
    }
    return !QThread::currentThread()->isInterruptionRequested() && QFile::rename(output,target.absoluteFilePath());
}
