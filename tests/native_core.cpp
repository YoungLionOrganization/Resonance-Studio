#include <QStandardPaths>
#include <QProcess>
#include <QImage>
#include <QJsonDocument>
#include "audio_library.h"
#include "hardware_monitor.h"
#include "model_catalog.h"
#include "runtime_paths.h"
#include "generation_request.h"
#include <QtEndian>
#include <QCoreApplication>
#include <QTemporaryDir>
#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QDebug>

#define CHECK(expr) do { if (!(expr)) { qCritical() << "Failed:" << #expr << __LINE__; return 1; } } while (false)

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    QTemporaryDir temp;
    CHECK(temp.isValid());
    // A moved executable tree must not require the original source directory.
    const QDir root(temp.path());
    const auto installedBin = root.filePath("install/bin");
    const auto workerDir = root.filePath("install/share/resonance-studio/backends/ace_step");
    CHECK(QDir().mkpath(installedBin));
    CHECK(QDir().mkpath(workerDir));
    CHECK(workerScript(installedBin).isEmpty());
    QFile worker(QDir(workerDir).filePath("local_worker.py"));
    CHECK(worker.open(QIODevice::WriteOnly));
    worker.close();
    CHECK(workerScript(installedBin) == QFileInfo(worker).absoluteFilePath());
    CHECK(workerScript(installedBin, root.filePath("missing")).isEmpty());
    CHECK(pythonInterpreter(worker.fileName()) == QFileInfo(worker).absoluteFilePath());
    CHECK(pythonInterpreter("  " + worker.fileName() + "  ") == QFileInfo(worker).absoluteFilePath());
    CHECK(pythonInterpreter(root.filePath("missing")).isEmpty());
    const auto bundleMacOS = root.filePath("Resonance Studio.app/Contents/MacOS");
    const auto bundleWorkerDir = root.filePath("Resonance Studio.app/Contents/Resources/backends/ace_step");
    CHECK(QDir().mkpath(bundleMacOS));
    CHECK(QDir().mkpath(bundleWorkerDir));
    QFile bundleWorker(QDir(bundleWorkerDir).filePath("local_worker.py"));
    CHECK(bundleWorker.open(QIODevice::WriteOnly));
    bundleWorker.close();
    CHECK(workerScript(bundleMacOS) == QFileInfo(bundleWorker).absoluteFilePath());
    const auto unicodeEnv = root.filePath(QString::fromUtf8("Müzik Şarkı ə/env"));
#ifdef Q_OS_WIN
    const auto unicodePy = QDir(unicodeEnv).filePath("Scripts/python.exe");
#else
    const auto unicodePy = QDir(unicodeEnv).filePath("bin/python");
#endif
    CHECK(QDir().mkpath(QFileInfo(unicodePy).absolutePath()));
    QFile pyFile(unicodePy);
    CHECK(pyFile.open(QIODevice::WriteOnly));
    pyFile.close();
    CHECK(pythonInterpreter(unicodeEnv) == QFileInfo(pyFile).absoluteFilePath());
    const auto discovered = discoverPythonInterpreters(unicodeEnv);
    CHECK(!discovered.isEmpty() && discovered.first() == QFileInfo(pyFile).absoluteFilePath());
    CHECK(discovered.count(QFileInfo(pyFile).absoluteFilePath()) == 1);
    // The same request builder serves desktop and automation without Widgets.
    const QJsonObject engine{{"config","acestep-v15-turbo"},{"audio_codec","native"}};
    QJsonObject draft{{"task_type","text2music"},{"caption"," Şarkı ə "},{"guidance_scale",7},
                      {"timesteps","0.1,0.9"},{"seed",42},{"audio_duration",15}};
    QJsonArray schema;
    for (const auto &key : draft.keys()) schema.append(QJsonObject{{"key",key}});
    const auto output=root.filePath("generation");
    QString rejection;
    CHECK(generationRequest(draft,schema,engine,output,&rejection).isEmpty());
    CHECK(rejection=="Timesteps must descend between 0 and 1." && !QDir(output).exists());
    draft.insert("timesteps","1,0.9,0");
    const auto request=generationRequest(draft,schema,engine,output,&rejection);
    CHECK(rejection.isEmpty() && request.value("project")==draft && request.value("engine")==engine);
    const auto effective=request.value("params").toObject();
    CHECK(effective.value("guidance_scale")==1 && draft.value("guidance_scale")==7);
    CHECK(effective.value("prompt")=="Şarkı ə" && effective.value("seed")==42 && effective.value("audio_duration")==15);
    draft.insert("input_mode","idea");
    CHECK(generationRequest(draft,schema,engine,output,&rejection).isEmpty() && rejection=="Enable LM");

    const auto path = QDir(temp.path()).filePath("track.wav");
    QFile audio(path);
    CHECK(audio.open(QIODevice::WriteOnly));
    CHECK(audio.write("RIFFtest") == 8);
    audio.close();
    auto repaint = draft;
    repaint.insert("input_mode", "manual");
    repaint.insert("task_type", "repaint");
    repaint.insert("source", path);
    schema.append(QJsonObject{{"key", "repainting_start"}});
    schema.append(QJsonObject{{"key", "repainting_end"}});
    repaint.insert("repainting_end", -1);
    repaint.insert("repainting_start", -0.25);
    CHECK(generationRequest(repaint, schema, engine, output, &rejection).isEmpty());
    repaint.insert("repainting_start", 42);
    CHECK(!generationRequest(repaint, schema, engine, output, &rejection).isEmpty());
    repaint.insert("repainting_end", "58");
    CHECK(generationRequest(repaint, schema, engine, output, &rejection).isEmpty());
    repaint.insert("repainting_end", 58);
    CHECK(!generationRequest(repaint, schema, engine, output, &rejection).isEmpty());
    const auto history = QDir(temp.path()).filePath("history.json");
    AudioLibrary library(history);
    CHECK(library.load());
    const QJsonObject historyDraft{{"prompt",QString(70000,'x')+" } ] \" text"},{"nested",QJsonArray{1,2}}};
    CHECK(library.add(QJsonObject{{"title", "Track"}, {"path", path},{"project",historyDraft}}));
    CHECK(library.add(QJsonObject{{"title", "Duplicate"}, {"path", path}}));
    CHECK(library.records().size() == 1);
    AudioLibrary reopened(history);
    CHECK(reopened.load());
    CHECK(reopened.records().size() == 1);
    CHECK(!reopened.records().first().toObject().contains("project"));
    CHECK(reopened.detail(0)["project"].toObject()==historyDraft);
    CHECK(reopened.detail(-1).isEmpty() && reopened.detail(1).isEmpty());
    CHECK(reopened.importFile(history) == 0);
    AudioLibrary imported(root.filePath("import.json"));
    CHECK(imported.load() && imported.importFile(history)==1);
    CHECK(imported.detail(0)["project"].toObject()==historyDraft);
    const auto another=root.filePath("another.wav");
    CHECK(QFile::copy(path,another));
    CHECK(imported.add({{"path",another}}));
    for (int i=0;i<100;++i) {
        CHECK(imported.detail(1)["project"].toObject()==historyDraft);
        CHECK(!imported.detail(0).contains("project"));
    }
    const QJsonObject song{{"title","Şarkı"},{"artist","A"},{"lyrics","Verse\n\nChorus"}};
    CHECK(!imported.setSong(1,{},historyDraft));
    CHECK(imported.setSong(1,{},song));
    const auto savedSong=imported.detail(1)["song"].toObject();
    CHECK(savedSong["revision"]==1 && savedSong["fields"].toObject()==song);
    CHECK(!imported.records().at(1).toObject().contains("song"));
    CHECK(!imported.setSong(1,{},song));
    CHECK(imported.setSong(1,savedSong,song) && imported.load());
    CHECK(imported.detail(1)["song"].toObject()==savedSong);
    const auto sidecar=root.filePath("song details.json");
    CHECK(imported.exportSong(1,savedSong,sidecar));
    CHECK(!imported.exportSong(1,savedSong,sidecar));
    QFile outputSong(sidecar);
    CHECK(outputSong.open(QIODevice::ReadOnly));
    CHECK(QJsonDocument::fromJson(outputSong.readAll()).object()==savedSong);
    CHECK(imported.setSong(1,savedSong,{{"title","Revised"}}) && imported.load());
    const auto revised=imported.detail(1)["song"].toObject();
    CHECK(revised["id"]==savedSong["id"] && revised["revision"]==2);
    CHECK(imported.detail(1)["project"].toObject()==historyDraft);
    CHECK(!imported.exportSong(1,savedSong,root.filePath("stale.json")));
    CHECK(!imported.setSong(1,revised,{{"lyrics",QString(65537,'x')}}));
    CHECK(!imported.setSong(1,revised,{{"artist",QString(257,'x')}}));
    CHECK(imported.setSong(1,revised,{}) && imported.load());
    const auto removed=imported.detail(1)["song"].toObject();
    CHECK(removed["id"]==revised["id"] && removed["revision"]==3);
    CHECK(!imported.exportSong(1,removed,root.filePath("deleted.json")));
    CHECK(imported.detail(1)["project"].toObject()==historyDraft);
    const auto manifest=root.filePath("Player history.json");
    CHECK(!imported.exportPlayer(1,path,manifest));
    const auto spaced=root.filePath("Müzik & mix '1'.wav");
    QFile pcm(spaced);
    CHECK(pcm.open(QIODevice::WriteOnly));
    const auto wave=QByteArray::fromHex("524946462800000057415645666d7420100000000100010080bb00000077010002001000646174610400000001000200");
    CHECK(pcm.write(wave)==wave.size());
    pcm.close();
    AudioLibrary incomplete(root.filePath("incomplete.json"));
    CHECK(incomplete.add({{"path",spaced},{"status","running"}}));
    CHECK(!incomplete.exportPlayer(0,spaced,manifest));
    const auto wrong=root.filePath("wrong.txt");
    CHECK(QFile::copy(spaced,wrong) && incomplete.add({{"path",wrong}}));
    CHECK(!incomplete.exportPlayer(0,wrong,manifest));
    CHECK(imported.add({{"path",spaced},{"title","Legacy"},{"project",historyDraft}}));
    CHECK(imported.setSong(0,{},song));
    CHECK(!imported.exportPlayer(0,path,manifest));
    CHECK(imported.exportPlayer(0,spaced,manifest));
    CHECK(!imported.exportPlayer(0,spaced,manifest));
    QFile linkFile(manifest);
    CHECK(linkFile.open(QIODevice::ReadOnly));
    const QJsonArray linkExpected{QJsonObject{{"path",QFileInfo(spaced).canonicalFilePath()},{"title","Şarkı"}}};
    CHECK(QJsonDocument::fromJson(linkFile.readAll()).array()==linkExpected);
    CHECK(pcm.open(QIODevice::ReadOnly) && pcm.readAll()==wave);
    pcm.close();

    const auto artwork=root.filePath("personal-cover.png");
    QImage image(1024,512,QImage::Format_RGB32);
    image.fill(Qt::blue);
    image.setText("Description","private location");
    CHECK(image.save(artwork,"PNG"));
    const auto cover=AudioLibrary::readCover(artwork);
    CHECK(!cover.isEmpty() && AudioLibrary::readCover(path).isEmpty());
    const auto png=QByteArray::fromBase64(cover["data"].toString().toLatin1());
    const auto preview=QImage::fromData(png,"PNG");
    CHECK(preview.size()==QSize(512,256) && preview.textKeys().isEmpty());
    auto withArt=song;
    withArt["cover"]=cover;
    if (!QStandardPaths::findExecutable("ffmpeg").isEmpty() &&
        !QStandardPaths::findExecutable("ffprobe").isEmpty()) {
        withArt["lyrics"]="A=#;\\test\n\nŞarkı";
        withArt["album"]="Album";
        withArt["language"]="tr";
        withArt["genre"]="Instrumental";
        const auto tagged=root.filePath("Müzik tagged.flac");
        auto invalid=withArt;
        invalid["project"]=historyDraft;
        CHECK(!AudioLibrary::taggedAudio(spaced,invalid,tagged));
        CHECK(AudioLibrary::taggedAudio(spaced,withArt,tagged));
        CHECK(!AudioLibrary::taggedAudio(spaced,withArt,tagged));
        QProcess decode;
        decode.start("ffmpeg",{"-v","error","-i",tagged,"-map","0:a:0","-f","s16le","pipe:1"});
        CHECK(decode.waitForFinished() && decode.exitCode()==0 && decode.readAll()==wave.mid(44));
        for (QString extension : {"mp3","opus"}) {
            const auto encoded=root.filePath("Yeni şarkı."+extension);
            CHECK(AudioLibrary::taggedAudio(spaced,withArt,encoded));
            CHECK(!AudioLibrary::taggedAudio(spaced,withArt,encoded));
            QProcess verify;
            verify.start("ffmpeg",{"-v","error","-i",encoded,"-map","0:v:0","-c","copy","-f","image2pipe","pipe:1"});
            CHECK(verify.waitForFinished() && verify.exitCode()==0 && verify.readAll()==png);
            const auto retagged=root.filePath("Retagged."+extension);
            CHECK(AudioLibrary::taggedAudio(encoded,{{"title","New title"}},retagged));
            const auto packetHash=[](const QString &input) {
                QProcess hash;
                hash.start("ffmpeg",{"-v","error","-i",input,"-map","0:a:0","-c","copy",
                                    "-f","hash","-hash","sha256","pipe:1"});
                if (!hash.waitForFinished() || hash.exitCode()!=0) return QByteArray{};
                return hash.readAllStandardOutput();
            };
            const auto fingerprint=packetHash(encoded);
            CHECK(!fingerprint.isEmpty() && packetHash(retagged)==fingerprint);
            const auto filtered=root.filePath("Şarkı plain."+extension);
            CHECK(AudioLibrary::taggedAudio(tagged,song,filtered));
        }
        const auto clean=root.filePath("clean.flac");
        CHECK(AudioLibrary::taggedAudio(tagged,{{"title","Only title"}},clean));
        QProcess probe;
        probe.start("ffprobe",{"-v","error","-show_format","-show_streams","-of","json",clean});
        CHECK(probe.waitForFinished() && probe.exitCode()==0);
        const auto info=QJsonDocument::fromJson(probe.readAll()).object();
        CHECK(info["streams"].toArray().size()==1);
        const auto tags=info["format"].toObject()["tags"].toObject();
        CHECK(tags["title"]=="Only title" && !tags.contains("lyrics") && !tags.contains("artist"));
    }
    CHECK(pcm.remove() && !imported.exportPlayer(0,spaced,root.filePath("missing.json")));
    CHECK(imported.setSong(2,removed,withArt) && imported.load());
    const auto illustrated=imported.detail(2)["song"].toObject();
    CHECK(illustrated["fields"].toObject()["cover"]==cover);
    const auto exported=root.filePath("cover.json");
    CHECK(imported.exportSong(2,illustrated,exported));
    QFile json(exported);
    CHECK(json.open(QIODevice::ReadOnly));
    const auto bytes=json.readAll();
    CHECK(!bytes.contains("personal-cover") && QJsonDocument::fromJson(bytes).object()==illustrated);
    auto tampered=cover;
    tampered["sha256"]="incorrect";
    CHECK(!imported.setSong(2,illustrated,{{"cover",tampered}}));
    CHECK(imported.setSong(2,illustrated,song) && imported.load());
    CHECK(!imported.detail(2)["song"].toObject()["fields"].toObject().contains("cover"));
    QFile changed(history);
    CHECK(changed.open(QIODevice::WriteOnly));
    CHECK(changed.write("[{},]")==5);
    changed.close();
    CHECK(!library.add({{"path",another}}));
    CHECK(reopened.detail(0).isEmpty() && !reopened.load());
    CHECK(reopened.records().size()==1);
    CHECK(!reopened.add(QJsonObject{{"path", "/nonexistent/file.wav"}}));
    const auto invalidPath = QDir(temp.path()).filePath("invalid.json");
    QFile invalid(invalidPath);
    CHECK(invalid.open(QIODevice::WriteOnly));
    CHECK(invalid.write("not JSON") == 8);
    invalid.close();
    AudioLibrary corrupted(invalidPath);
    CHECK(!corrupted.load());
    CHECK(!corrupted.add(QJsonObject{{"path", path}}));
    CHECK(invalid.open(QIODevice::ReadOnly));
    CHECK(invalid.readAll() == "not JSON");
    const auto system = HardwareMonitor::readSystem();
#if defined(Q_OS_LINUX) || defined(Q_OS_WIN) || defined(Q_OS_MACOS)
    CHECK(system.ramTotalMiB > 0);
    CHECK(system.ramAvailableMiB >= 0 && system.ramAvailableMiB <= system.ramTotalMiB);
#endif
    HardwareSample meminfo;
    HardwareMonitor::parseLinuxMeminfo("MemTotal:       16318412 kB\nMemFree: 1 kB\nMemAvailable:    8159206 kB\nSwapFree: 2048 kB\nBogus: x kB\n", meminfo);
    CHECK(meminfo.ramTotalMiB == 15935 && meminfo.ramAvailableMiB == 7967 && meminfo.swapAvailableMiB == 2);
    HardwareSample sample;
    CHECK(HardwareMonitor::parseNvidia("RTX 5060, 78, 2345, 8151\n", sample));
    CHECK(HardwareMonitor::parseNvidia("RTX 5060, 78, 2345, 8151, 580.82.07\n", sample));
    CHECK(sample.driverVersion=="580.82.07");
    CHECK(HardwareMonitor::cuda128DriverRecommended(sample.driverVersion,false));
    CHECK(!HardwareMonitor::cuda128DriverRecommended("570.26",true));
    CHECK(HardwareMonitor::cuda128DriverRecommended("570.65",true));
    CHECK(!HardwareMonitor::cuda128DriverRecommended("570.25",false));
    CHECK(!HardwareMonitor::cuda128DriverRecommended("580.invalid",false));
    CHECK(sample.gpuUtilization == 78 && sample.vramUsedMiB == 2345 && sample.vramTotalMiB == 8151);
    CHECK(!HardwareMonitor::parseNvidia("GPU, N/A, 100, 200", sample));
    CHECK(!HardwareMonitor::parseNvidia("GPU, 101, 100, 200", sample));
    CHECK(!HardwareMonitor::parseNvidia("GPU, 50, 300, 200", sample));
    CHECK(modelDefaults("acestep-v15-turbo-shift1").shift==1);
    CHECK(modelDefaults("acestep-v15-xl-base").nominal=="4B");
    CHECK(modelDefaults("acestep-v15-xl-base").steps==50);
    CHECK(modelDefaults("acestep-5Hz-lm-1.7B").nominal=="1.7B");
    const auto modelPath=QDir(temp.path()).filePath("acestep-v15-turbo");
    CHECK(QDir().mkpath(modelPath));
    QFile cfg(QDir(modelPath).filePath("config.json"));
    CHECK(cfg.open(QIODevice::WriteOnly));
    cfg.write("{\"model_type\":\"test\"}");
    cfg.close();
    QFile weights(QDir(modelPath).filePath("model.safetensors"));
    CHECK(weights.open(QIODevice::WriteOnly));
    const QByteArray header=R"({"test":{"dtype":"F32","shape":[2],"data_offsets":[0,8]}})";
    quint64 headerSize=qToLittleEndian<quint64>(quint64(header.size()));
    weights.write(reinterpret_cast<const char *>(&headerSize),8);
    weights.write(header);weights.write("12345678");weights.close();
    auto models=scanModels(temp.path());
    CHECK(models.size()==12);
    CHECK(models.first().complete&&models.first().elements==2&&models.first().tensors==1);
    CHECK(models.first().dtypes.contains("F32"));
    const auto single=inspectModel(temp.path(),"acestep-v15-turbo");
    CHECK(single.installed&&single.complete&&single.elements==2&&single.tensors==1);
    CHECK(single.dtypes.contains("F32"));
    const auto unsafe=inspectModel(temp.path(),"../escape");
    CHECK(!unsafe.installed&&!unsafe.complete);
    CHECK(weights.open(QIODevice::ReadWrite));
    CHECK(weights.resize(weights.size()-1));weights.close();
    CHECK(!scanModels(temp.path()).first().complete);
    CHECK(!inspectModel(temp.path(),"acestep-v15-turbo").complete);
    return 0;
}
