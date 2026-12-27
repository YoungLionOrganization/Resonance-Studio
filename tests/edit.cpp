#include <QDir>
#include <QThread>
#include "timeline.h"
#include <QProcess>
#include <QStandardPaths>
#include "edit.h"
#include <QTemporaryDir>
#include <QFile>
#include <QDebug>
#include <QtEndian>

#define CHECK(x) do { if (!(x)) { qCritical() << #x << __LINE__; return 1; } } while (false)

static void fixture(const QString &path, int rate, int channels, int frames, int bias) {
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly)) qFatal("fixture");
    QDataStream out(&f);
    out.setByteOrder(QDataStream::LittleEndian);
    const int size = frames * channels * 2;
    f.write("RIFF");
    out << quint32(36 + size);
    f.write("WAVEfmt ");
    out << quint32(16) << quint16(1) << quint16(channels) << quint32(rate)
        << quint32(rate * channels * 2) << quint16(channels * 2) << quint16(16);
    f.write("data");
    out << quint32(size);
    for (int i=0; i<frames*channels; ++i) out << qint16(i%8191 + bias);
}
static QByteArray read(const QString &path) {
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) qFatal("read");
    return f.readAll();
}

int main() {
    Timeline view{60000,0,60000,0};
    view.zoom(42000,58000);
    CHECK(view.position(0,100)==42000 && view.position(100,100)==58000);
    CHECK(view.position(50,100)==50000 && view.position(-1,100)==42000);
    view.zoom(60000,42000);
    CHECK(view.left==42000);
    view.bpm=120;
    CHECK(view.position(51,100)==50000 && view.position(52,100)==50500);
    for (int rate : {44100,48000}) for (int channels : {1,2}) {
        QTemporaryDir dir;
        const auto src=dir.filePath("src.wav"), gen=dir.filePath("gen.wav");
        const auto db=dir.filePath("test.rse"), dest=dir.filePath("master.wav");
        fixture(src,rate,channels,rate,1);
        fixture(gen,rate,channels,rate,2000);
        auto original=read(src);
        EditProject fades;
        const auto fadeFile=dir.filePath("fade.rse");
        CHECK(fades.create(fadeFile,src));
        const int left=rate/8, right=rate*7/8;
        EditProject draft, restored, olderSession;
        const auto interrupted=dir.filePath("interrupted.rse");
        CHECK(draft.create(interrupted,src) && olderSession.open(interrupted));
        CHECK(!draft.autosavePreview());
        CHECK(draft.proposeFade(left,right,true) && draft.render(dest,true));
        const auto previewBytes=read(dest);
        CHECK(draft.autosavePreview());
        CHECK(olderSession.proposeFade(left,right,false) && !olderSession.autosavePreview());
        CHECK(restored.open(interrupted) && restored.cleanUnused());
        CHECK(restored.render(dest) && read(dest)==original);
        CHECK(!restored.accept());
        CHECK(restored.recoverPreview(dest));
        CHECK(read(dest)==previewBytes && restored.revision()==0);
        CHECK(restored.accept() && restored.open(interrupted));
        CHECK(!restored.recoverPreview(dest));
        CHECK(restored.render(dest) && read(dest)==previewBytes);
        CHECK(restored.move(-1) && restored.render(dest) && read(dest)==original);
        CHECK(restored.proposeFade(left,right,false) && restored.autosavePreview());
        CHECK(restored.discardPreview() && restored.open(interrupted));
        CHECK(!restored.recoverPreview(dest));
        const auto padded=dir.filePath("padded.wav"), extended=dir.filePath("extended.wav");
        const auto continuation=dir.filePath("continuation.wav");
        CHECK(!EditProject::padForExtension(src,padded,0));
        CHECK(EditProject::padForExtension(src,padded,1));
        CHECK(read(padded).mid(44)==original.mid(44)+QByteArray(rate*channels*2,0));
        CHECK(!EditProject::finishExtension(src,padded,extended,1));
        CHECK(!EditProject::finishExtension(src,gen,extended,1));
        CHECK(!QFile::exists(extended));
        fixture(continuation,rate,channels,rate*2,500);
        CHECK(EditProject::finishExtension(src,continuation,extended,1));
        const auto longer=read(extended);
        CHECK(longer.size()==44+4*channels*rate && longer.mid(44,original.size()-44)==original.mid(44));
        CHECK(longer.mid(original.size(),channels*2)==original.right(channels*2));
        const auto interior=original.size()+rate/200*channels*2;
        CHECK(longer.mid(interior)==read(continuation).mid(interior));
        CHECK(!EditProject::finishExtension(src,continuation,extended,1));
        CHECK(read(src)==original);
        EditProject mixer;
        const auto session=dir.filePath("tracks.rse");
        CHECK(mixer.create(session,src));
        QJsonObject vocal{{"path",src},{"gain",100},{"locked",true}};
        QJsonObject drumTrack{{"path",gen},{"gain",50}};
        bool cancelled=false;
        auto *worker=QThread::create([&] {
            QThread::currentThread()->requestInterruption();
            cancelled=!mixer.proposeTracks({vocal,drumTrack},left,right);
        });
        worker->start();
        worker->wait();
        delete worker;
        CHECK(cancelled && !mixer.accept());
        CHECK(!mixer.proposeTracks({vocal,vocal},left,right));
        CHECK(mixer.proposeTracks({vocal,drumTrack},left,right));
        CHECK(mixer.render(dest,true));
        const auto layered=read(dest), drumBytes=read(gen);
        for (int f=0; f<rate; ++f) for (int ch=0; ch<channels; ++ch) {
            const int pos=44+(f*channels+ch)*2;
            const auto sample=[&](const QByteArray &audio){ return qFromLittleEndian<qint16>(audio.constData()+pos); };
            const auto weight=qBound(0,qMin(f-left,right-1-f),rate/200);
            CHECK(sample(layered)-sample(original)==(sample(drumBytes)/2)*weight/(rate/200));
        }
        auto soloDrums=drumTrack;
        soloDrums["solo"]=true;
        CHECK(mixer.proposeTracks({vocal,soloDrums},left,right));
        CHECK(mixer.render(dest,true) && read(dest)==layered);
        QJsonObject loud{{"path",src},{"gain",200}};
        auto amplified=drumTrack;
        amplified["gain"]=200;
        CHECK(!mixer.proposeTracks({loud,amplified},left,right));
        CHECK(!mixer.accept());
        CHECK(mixer.proposeTracks({vocal,drumTrack},left,right));
        CHECK(mixer.accept() && mixer.open(session) && mixer.tracks().size()==2);
        auto muted=mixer.tracks().at(1).toObject();
        muted["mute"]=true;
        CHECK(!mixer.proposeTracks({muted,drumTrack},left,right));
        CHECK(!mixer.proposeTracks({drumTrack},left,right));
        CHECK(mixer.proposeTracks({mixer.tracks().at(0),muted},left,right));
        CHECK(mixer.render(dest,true));
        CHECK(read(dest).mid(44+rate*channels,2)==original.mid(44+rate*channels,2));
        CHECK(mixer.move(-1) && mixer.tracks().isEmpty());
        CHECK(mixer.move(1) && mixer.tracks().size()==2);
        fixture(gen,rate,channels,rate,2010);
        CHECK(!mixer.proposeTracks(mixer.tracks(),left,right));
        fixture(gen,rate,channels,rate,2000);
        CHECK(!fades.proposeFade(left,left+1,true));
        CHECK(!fades.proposeFade(-1,right,false));
        auto accepted=original;
        for (bool rising : {true,false}) {
            CHECK(fades.proposeFade(left,right,rising));
            CHECK(fades.render(dest,true));
            auto preview=read(dest);
            auto expected=accepted;
            for (int f=left; f<right; ++f) for (int ch=0; ch<channels; ++ch) {
                auto ptr=expected.data()+44+2*(f*channels+ch);
                const auto gain=rising ? f-left : right-1-f;
                qToLittleEndian(qint16(qint64(qFromLittleEndian<qint16>(ptr))*gain/(right-left-1)),ptr);
            }
            CHECK(preview==expected && preview!=accepted);
            CHECK(fades.accept() && fades.open(fadeFile));
            CHECK(fades.move(-1) && fades.render(dest) && read(dest)==accepted);
            CHECK(fades.move(1) && fades.render(dest) && read(dest)==expected);
            accepted=expected;
        }
        const auto incoming=read(gen);
        CHECK(!fades.proposeCrossfade(gen,left,left+1));
        const auto mismatch=dir.filePath("short.wav");
        fixture(mismatch,rate,channels,rate-1,7);
        CHECK(!fades.proposeCrossfade(mismatch,left,right));
        CHECK(fades.proposeCrossfade(gen,left,right) && fades.render(dest,true));
        auto blended=accepted;
        for (int f=left; f<right; ++f) for (int ch=0; ch<channels; ++ch) {
            const int offset=44+2*(f*channels+ch);
            const qint64 a=qFromLittleEndian<qint16>(accepted.constData()+offset);
            const qint64 b=qFromLittleEndian<qint16>(incoming.constData()+offset);
            qToLittleEndian(qint16((a*(right-1-f)+b*(f-left))/(right-left-1)),blended.data()+offset);
        }
        CHECK(read(dest)==blended && read(gen)==incoming);
        CHECK(fades.accept() && fades.open(fadeFile));
        CHECK(fades.move(-1) && fades.render(dest) && read(dest)==accepted);
        CHECK(fades.move(1) && fades.render(dest) && read(dest)==blended);
        const auto cropped=dir.filePath("crop.wav"), parts=dir.filePath("split");
        const auto joined=dir.filePath("joined.wav");
        CHECK(!EditProject::crop(dest,cropped,-1,right));
        CHECK(!EditProject::crop(dest,cropped,left,left));
        CHECK(!EditProject::crop(dest,cropped,left,rate+1));
        CHECK(EditProject::crop(dest,cropped,left,right));
        CHECK(read(cropped).mid(44)==blended.mid(44+left*channels*2,(right-left)*channels*2));
        CHECK(!EditProject::crop(dest,cropped,0,right));
        CHECK(!EditProject::split(dest,parts,rate) && !QFileInfo::exists(parts));
        CHECK(EditProject::split(dest,parts,left));
        CHECK(!EditProject::split(dest,parts,right));
        const auto firstPart=parts+"/01.wav", secondPart=parts+"/02.wav";
        CHECK(read(firstPart).mid(44)==blended.mid(44,left*channels*2));
        fixture(mismatch,rate,3-channels,rate,7);
        CHECK(!EditProject::merge(firstPart,mismatch,joined) && !QFileInfo::exists(joined));
        CHECK(EditProject::merge(firstPart,secondPart,joined));
        CHECK(read(joined)==blended && read(dest)==blended && read(src)==original);
        CHECK(!EditProject::merge(firstPart,secondPart,src) && read(src)==original);
        CHECK(fades.setSection({},"Protected",left,right,true,{}));
        CHECK(!fades.proposeCrossfade(gen,left,right));
        CHECK(!fades.proposeFade(left,right,true) && read(src)==original);
        EditProject p;
        CHECK(p.create(db,src));
        CHECK(p.peaks(src).size()==4096);
        EditProject variants;
        const auto another=dir.filePath("variants.rse");
        CHECK(variants.create(another,src) && variants.propose(gen,0,rate,0,{}));
        CHECK(variants.saveVariant("Take 1"));
        CHECK(variants.open(another) && variants.variants(1,rate).isEmpty());
        const auto saved=variants.variants(0,rate);
        CHECK(saved.size()==1);
        CHECK(variants.propose(gen,rate/2,rate,0,{}));
        CHECK(variants.open(another));
        auto files=QDir(another+".parts");
        CHECK(files.entryList(QDir::Files).size()==2);
        CHECK(variants.cleanUnused() && files.entryList(QDir::Files).size()==1);
        auto id1=saved.first().toObject()["id"].toString();
        CHECK(variants.recallVariant(id1,0,rate) && variants.accept());
        CHECK(variants.variants(0,rate).isEmpty() && !variants.recallVariant(id1,0,rate));
        CHECK(variants.move(-1) && variants.cleanUnused() && variants.move(1));
        const auto drums=dir.filePath("drums.wav"), replacement=dir.filePath("new.wav");
        fixture(drums,rate,channels,rate,0);
        fixture(replacement,rate,channels,rate,300);
        CHECK(!p.proposeStem(drums,replacement,0,rate,0,true));
        const auto voiceHash=p.vocalDigest(drums), outputHash=p.vocalDigest(replacement);
        CHECK(voiceHash.size()==64 && outputHash.size()==64 && voiceHash!=outputHash);
        CHECK(p.vocalDigest(mismatch).isEmpty());
        fixture(drums,rate,channels,rate,100);
        CHECK(!p.proposeStem(drums,replacement,0,rate,0,false,voiceHash,outputHash));
        fixture(drums,rate,channels,rate,0);
        CHECK(!p.proposeStem(drums,replacement,0,rate,0,false,voiceHash,voiceHash));
        CHECK(p.proposeStem(drums,replacement,0,rate,0,false,voiceHash,outputHash));
        CHECK(p.render(dest,true));
        const auto preview=read(dest);
        const int center=44+rate*channels;
        CHECK(qFromLittleEndian<qint16>(preview.constData()+center)
              ==qFromLittleEndian<qint16>(original.constData()+center)+300);
        CHECK(preview.left(44+channels*2)==original.left(44+channels*2));
        CHECK(read(src)==original);
        fixture(drums,rate,channels,rate,-20000);
        fixture(replacement,rate,channels,rate,20000);
        CHECK(!p.proposeStem(drums,replacement,0,rate,0,false));
        CHECK(p.frame(5)==(rate*5+500)/1000);
        CHECK(!p.propose(gen,-1,20,0,{}));
        CHECK(!p.propose(gen,20,19,0,{}));
        CHECK(!p.propose(gen,0,rate+1,0,{}));
        CHECK(!p.propose(gen,0,1,0,{}));
        CHECK(!p.propose(src,0,rate,0,{}));
        CHECK(p.propose(gen,0,rate/2,0,{}));
        EditProject stale;
        CHECK(stale.open(db));
        CHECK(stale.propose(gen,0,rate,0,{}));
        CHECK(p.accept());
        CHECK(!stale.accept());
        CHECK(!p.propose(gen,0,rate,0,{}));
        CHECK(!p.render(src));
        CHECK(p.render(dest));
        auto first=read(dest);
        CHECK(first.size()==original.size());
        CHECK(first.mid(44+rate*channels)==original.mid(44+rate*channels));
        CHECK(first.mid(44,rate*channels)!=original.mid(44,rate*channels));
        CHECK(first.mid(44+rate*channels/2,16)==read(gen).mid(44+rate*channels/2,16));
        fixture(gen,rate,channels,rate-1,3000);
        CHECK(!p.propose(gen,rate/4,rate,p.revision(),{}));
        fixture(gen,rate,channels,rate,3000);
        CHECK(p.propose(gen,rate/4,rate,p.revision(),{}));
        CHECK(p.accept());
        CHECK(p.render(dest));
        auto second=read(dest);
        CHECK(second.left(44+rate*channels/2)==first.left(44+rate*channels/2));
        CHECK(second!=first);
        CHECK(p.move(-1) && p.render(dest) && read(dest)==first);
        EditProject reopened;
        CHECK(reopened.open(db) && reopened.move(1) && reopened.render(dest));
        CHECK(read(dest)==second && read(src)==original);
        CHECK(reopened.move(-1) && reopened.move(-1));
        CHECK(reopened.render(dest) && read(dest)==original);
        CHECK(reopened.setSection({},"Chorus",0,rate/2,true,"first"));
        CHECK(reopened.setSection({},"Chorus",rate/2,rate,false,"second"));
        const auto firstSection=reopened.sections().first();
        auto id=reopened.sections().last().toObject()["id"].toString();
        CHECK(reopened.setSection(id,"Chorus",rate/2,rate,false,"revised"));
        CHECK(reopened.open(db) && reopened.sections().size()==2);
        CHECK(reopened.sections().first()==firstSection && !reopened.move(1));
        CHECK(!reopened.propose(gen,rate/2-1,rate,reopened.revision(),{}));
        CHECK(reopened.propose(gen,rate/2,rate,reopened.revision(),{}));
        CHECK(reopened.accept() && reopened.render(dest));
        CHECK(read(dest).left(44+rate*channels)==original.left(44+rate*channels));
        const auto moved=dir.filePath("moved.wav");
        QFile reference;
        CHECK(reopened.openOriginal(reference) && reference.readAll()==original);
        reference.close();
        CHECK(QFile::rename(src,moved));
        CHECK(QFile::copy(gen,src));
        CHECK(!reopened.openOriginal(reference) && !reference.isOpen());
        CHECK(QFile::remove(src));
        CHECK(!reopened.open(db) && !reopened.open(db,gen));
        CHECK(reopened.open(db,moved) && reopened.render(dest));
        CHECK(reopened.open(db) && reopened.source()==QFileInfo(moved).canonicalFilePath());
        const auto savedMix=read(dest);
        const auto aborted=dir.filePath("cancelled.wav");
        bool published=false;
        auto *exporter=QThread::create([&] {
            QThread::currentThread()->requestInterruption();
            published=reopened.render(aborted) || reopened.render(dest);
            for (QString suffix : {"flac","mp3","opus"})
                published |= EditProject::encodeMix(dest,aborted+"."+suffix);
        });
        exporter->start();
        exporter->wait();
        delete exporter;
        CHECK(!published && !QFile::exists(aborted) && read(dest)==savedMix);
        for (QString suffix : {"flac","mp3","opus"})
            CHECK(!QFile::exists(aborted+"."+suffix));
        if (!QStandardPaths::findExecutable("ffmpeg").isEmpty()) {
            CHECK(!EditProject::encodeMix(dest,dir.filePath("bad.avi")));
            for (QString suffix : {"flac","mp3","opus"}) {
                const auto encoded=dir.filePath("mix ə."+suffix);
                CHECK(EditProject::encodeMix(dest,encoded));
                const auto bytes=read(encoded);
                CHECK(!bytes.isEmpty() && !EditProject::encodeMix(dest,encoded));
                CHECK(read(encoded)==bytes);
                QProcess decode;
                decode.start("ffmpeg",{"-v","error","-i",encoded,"-ar",QString::number(rate),
                                       "-f","s16le","-"});
                CHECK(decode.waitForFinished() && decode.exitCode()==0);
                const auto pcm=decode.readAllStandardOutput();
                CHECK(qAbs(pcm.size()-rate*channels*2)<channels*100);
                CHECK(pcm.count(char(0))<pcm.size()/2);
                if (suffix=="flac") CHECK(pcm==read(dest).mid(44));
            }
            for (QString suffix : {"mp3","m4a"}) {
                auto compressed=dir.filePath("compressed."+suffix);
                CHECK(QProcess::execute("ffmpeg",{"-v","error","-i",moved,compressed})==0);
                EditProject imported;
                const auto project=compressed+".rse";
                CHECK(imported.importCompressed(project,compressed));
                auto pcm=read(imported.source());
                CHECK(QFile::remove(compressed) && imported.open(project));
                CHECK(imported.render(dest) && read(dest)==pcm);
            }
        }
        CHECK(QFile::rename(moved,src));
        fixture(src,rate,channels,rate,10);
        CHECK(!reopened.render(dest) && !p.open(db));
    }
}
