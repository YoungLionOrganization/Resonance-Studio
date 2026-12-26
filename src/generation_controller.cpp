#include "generation_controller.h"
#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QSaveFile>
#include <QScopedValueRollback>
#include <QTimer>
#include <QUuid>
#include <utility>

GenerationController::GenerationController(ResolveWorker resolve, std::function<QString(const QString &)> translate)
    : resolveWorker(std::move(resolve)), trKey(std::move(translate))
{
    setupWorker();
}

GenerationController::~GenerationController()
{
    shutdown();
}

void GenerationController::shutdown()
{
    closing = true;
    if (workerRunning()) {
        worker->kill();
        worker->waitForFinished(2000);
    }
}

void GenerationController::releaseIdleWorker()
{
    if (active.isEmpty()) stopWorker();
}

void GenerationController::abortActive(const QString &message)
{
    if (active.isEmpty() || finishingJob) return;
    paused = true;
    stopWorker();
    finishJob("Failed", message);
}

bool GenerationController::enqueue(QJsonObject job)
{
    const auto id=job.value("id").toString();
    if (closing || id.isEmpty() || jobs.contains(id)) return false;
    job.insert("row",int(jobOrder.size()));
    jobs.insert(id,JobRecord{job});
    jobOrder.append(id);
    pending.enqueue(job);
    emit jobAdded(job);
    startNext();
    emit queueChanged();
    return true;
}

void GenerationController::setupWorker()
{
    // A QProcess and its signal connections belong to exactly one launch.
    if (worker) {
        worker->disconnect(this);
        worker->deleteLater();
    }
    const auto epoch = ++workerEpoch;
    const auto current = [this, epoch] { return !closing && epoch == workerEpoch; };
    worker = new QProcess(this);
    worker->setProcessChannelMode(QProcess::SeparateChannels);
    connect(worker, &QProcess::readyReadStandardOutput, this, [this, current] { if (current()) readWorker(); });
    connect(worker, &QProcess::readyReadStandardError, this, [this, current] { if (current()) readWorkerDiagnostics(); });
    connect(worker, &QProcess::errorOccurred, this, [this, current](QProcess::ProcessError error) {
        if (!current()) return;
        if (error == QProcess::FailedToStart) {
            workerReady = false;
            workerStopping = false;
            paused = true;
            finishJob("Failed", worker->errorString());
        }
    });
    connect(worker, qOverload<int, QProcess::ExitStatus>(&QProcess::finished), this,
            [this, current](int, QProcess::ExitStatus) {
        if (!current()) return;
        readWorkerDiagnostics();
        if (!current()) return;
        readWorker();
        if (!current()) return;
        if (!workerBuffer.isEmpty() && !workerStopping && !closing) rejectWorkerResponse();
        if (!current()) return;
        workerReady = false;
        workerStopping = false;
        workerBuffer.clear();
        if (!active.isEmpty()) {
            paused = true;
            finishJob("Failed", trKey("Worker exited unexpectedly."));
        }
        if (current()) QTimer::singleShot(0, this, [this, current] { if (current()) startNext(); });
    });
}

void GenerationController::setJobState(const QString &id,const QString &state,const QString &message)
{
    auto record=jobs.find(id);
    if (record==jobs.end()) return;
    record->state=state;
    record->message=message;
    if (state=="Completed") record->progress=100;
    emit stateChanged(record->request.value("row").toInt(),state,message);
    if (state!="Cancelled" && state!="Failed") return;
    // Pending order is topological. Propagate failure without recursive calls.
    for (qsizetype i=0; i<pending.size();) {
        auto child=jobs.find(pending.at(i)["id"].toString());
        const auto parent=jobs.constFind(child->dependency);
        if (parent==jobs.cend() || (parent->state!="Cancelled" && parent->state!="Failed")) {
            ++i;
            continue;
        }
        pending.removeAt(i);
        child->state="Cancelled";
        child->message=trKey("Dependency did not complete.");
        emit stateChanged(child->request["row"].toInt(),child->state,child->message);
    }
}

void GenerationController::setQueuePaused(bool value)
{
    paused=value;
    if (!paused) startNext();
    emit queueChanged();
}

bool GenerationController::setPriority(const QString &id, int priority)
{
    auto record=jobs.find(id);
    if (closing || priority < -1 || priority > 1 || record==jobs.end() || record->state!="Waiting")
        return false;
    record->priority=priority;
    emit queueChanged();
    return true;
}

bool GenerationController::setDependency(const QString &id, const QString &parent)
{
    auto child=jobs.find(id);
    if (closing || child==jobs.end() || child->state!="Waiting") return false;
    if (!parent.isEmpty()) {
        const auto before=jobs.constFind(parent);
        if (before==jobs.cend() || before->state=="Failed" || before->state=="Cancelled" ||
            before->request["row"].toInt()>=child->request["row"].toInt()) return false;
    }
    child->dependency=parent;
    emit queueChanged();
    return true;
}

void GenerationController::updateMemory(qint64 totalMiB,qint64 availableMiB,int freeVramMiB,int totalVramMiB)
{
    ramTotal=totalMiB;
    ramAvailable=availableMiB;
    vramFree=freeVramMiB;
    vramTotal=totalVramMiB;
    startNext();
}

bool GenerationController::fitsMemory(const QJsonObject &job) const
{
    const auto engine=job["engine"].toObject();
    const int configured=engine["desktop_ram_reserve_mib"].toInt();
    const qint64 reserve=configured>0?qMax(1024,configured):
        qBound(qint64(2048),((ramTotal>0?ramTotal:16384)*15+99)/100,qint64(8192));
    if (job["op"]=="audio_task") {
        // Match the worker's CPU adapter admission floors. Stages run sequentially.
        static const QHash<QString,int> floors{
            {"hdemucs_high_trained",4},{"DeepFilterNet3",4},{"whisper-large-v3-turbo",7},
            {"RVC",8},{"stable-audio-open-1.0",12},{"Qwen3-ASR-1.7B",12},
            {"Qwen3-TTS-12Hz-1.7B-CustomVoice",12},{"VoxCPM2",12}};
        const auto params=job["params"].toObject();
        const int gib=qMax(floors.value(params["model"].toString()),
                           floors.value(params["followup"].toObject()["model"].toString()));
        return ramAvailable<0 || ramAvailable>=reserve+1024*gib;
    }
    if (ramAvailable>=0 && ramAvailable<=reserve) return false;
    if (engine["device"]!="cuda" || vramFree<0) return true;
    const int gpu=engine["desktop_vram_reserve_mib"].toInt();
    return vramFree>(gpu>0?qMax(256,gpu):qBound(512,(vramTotal*8+99)/100,2048));
}

void GenerationController::startNext()
{
    if (closing || paused || workerStopping || finishingJob || modelSetupRunning || !active.isEmpty() || pending.isEmpty()) return;
    // Keep insertion order for equal priorities, even after repeated changes.
    qsizetype next=-1;
    int best=-2;
    bool constrained=false;
    for (qsizetype i=0; i<pending.size(); ++i) {
        const auto job=jobs.constFind(pending.at(i).value("id").toString());
        if (!job->dependency.isEmpty() && jobs.constFind(job->dependency)->state!="Completed") continue;
        if (!fitsMemory(job->request)) {
            constrained=true;
            continue;
        }
        const int priority=job->priority;
        if (priority>best) {
            best=priority;
            next=i;
            if (best==1) break;
        }
    }
    if (next<0) {
        if (constrained) {
            releaseIdleWorker();
            emit statusMessage(trKey("Waiting for available memory. Free RAM or VRAM, or cancel the job."));
        }
        return;
    }
    const auto engine = pending.at(next).value("engine").toObject();
    const auto launch = resolveWorker(engine);
    if (workerRunning() && (worker->workingDirectory()!=launch.workingDirectory ||
                            worker->program()!=launch.program || worker->arguments()!=launch.arguments)) {
        stopWorker();
        return;
    }
    active = pending.takeAt(next);
    activeTelemetry = QJsonArray{};
    workerDiagnosticBytes = telemetryBytes = 0;
    telemetryLimited = false;
    const auto id = active.value("id").toString();
    const auto starting = [this, id] { return !closing && active.value("id").toString() == id; };
    setJobState(id,"Running");
    if (!starting()) return;
    emit progressChanged(0);
    if (!starting()) return;
    emit queueChanged();
    if (!starting()) return;
    if (!workerRunning()) {
        if (launch.program.isEmpty()) {
            paused = true;
            finishJob("Failed", trKey("Backend or Python environment not found."));
            return;
        }
        if (!worker->program().isEmpty()) setupWorker();
        workerReady = false;
        workerBuffer.clear();
        worker->setProcessEnvironment(launch.environment);
        worker->setWorkingDirectory(launch.workingDirectory);
        worker->setProgram(launch.program);
        worker->setArguments(launch.arguments);
        const auto epoch = workerEpoch;
        worker->start();
        QTimer::singleShot(20000, this, [this, epoch, starting] {
            if (epoch != workerEpoch || workerReady || workerStopping || !starting()) return;
            paused = true;
            stopWorker();
            finishJob("Failed", trKey("Worker exited unexpectedly."));
        });
    } else if (workerReady) {
        sendActive();
    }
}

void GenerationController::sendActive()
{
    if (active.isEmpty()) return;
    const auto frame=QJsonDocument(active).toJson(QJsonDocument::Compact) + '\n';
    if (worker->write(frame) < 0) abortActive(worker->errorString());
}

namespace {
constexpr qsizetype MaxWorkerFrame = 8 * 1024 * 1024; // Includes LF, as in wire.py.
constexpr qsizetype MaxTelemetry = 8 * 1024 * 1024;
constexpr qsizetype MaxDiagnostics = 64 * 1024;
constexpr qsizetype ReadChunk = 16 * 1024;

bool compatibleHandshake(const QJsonObject &event)
{
    if (event.contains("request_id") || event.value("protocol_version").toInt(-1)!=1)
        return false;
    // The original v1 worker sends a bare ready. Explicit flags must support
    // both generation and the request identity required by the queue.
    const auto caps=event.value("capabilities");
    if (caps.isUndefined()) return true;
    if (!caps.isObject()) return false;
    const auto flags=caps.toObject();
    for (auto it=flags.constBegin(); it!=flags.constEnd(); ++it)
        if (it.key().trimmed().isEmpty() || !it.value().isBool()) return false;
    return flags.value("generate").toBool() && flags.value("request_id").toBool();
}

bool validWorkerEvent(const QJsonObject &event)
{
    const auto kind = event.value("event").toString();
    if (kind.isEmpty()) return false;
    if (kind == "result") {
        const auto data = event.value("data");
        if (!data.isArray()) return false;
        for (const auto &audio : data.toArray())
            if (audio.toObject().value("path").toString().isEmpty()) return false;
    }
    if (kind == "error" || kind == "log" || kind == "status")
        return event.value("message").isString();
    if (kind == "progress") {
        const auto value = event.value("value").toDouble(-1);
        return value >= 0 && value <= 1;
    }
    // Version negotiation and optional diagnostic events remain extensible.
    return true;
}
}

void GenerationController::readWorkerDiagnostics()
{
    // Keep draining after the display budget is exhausted so the worker can write.
    const auto epoch = workerEpoch;
    while (!closing && epoch == workerEpoch) {
        worker->setReadChannel(QProcess::StandardError);
        const auto bytes = worker->read(ReadChunk);
        worker->setReadChannel(QProcess::StandardOutput);
        if (bytes.isEmpty()) break;
        if (workerStopping) continue;
        const auto count = qMin(bytes.size(), MaxDiagnostics - workerDiagnosticBytes);
        if (count > 0) {
            workerDiagnosticBytes += count;
            auto text = QString::fromUtf8(bytes.constData(), count).trimmed();
            if (workerDiagnosticBytes == MaxDiagnostics) text += QStringLiteral("…");
            emit logMessage(text);
        }
    }
}

void GenerationController::rejectWorkerResponse()
{
    workerBuffer.clear();
    paused = true;
    stopWorker();
    const auto message = trKey("Invalid or incomplete worker response.");
    if (active.isEmpty()) emit logMessage(message);
    else finishJob("Failed", message);
}

void GenerationController::readWorker()
{
    const auto epoch = workerEpoch;
    char chunk[ReadChunk + 1];
    while (!closing && epoch == workerEpoch && worker->bytesAvailable() > 0) {
        const auto size = worker->readLine(chunk, sizeof(chunk));
        if (size <= 0) break;
        if (closing || workerStopping) continue;
        const bool complete = chunk[size - 1] == '\n';
        const auto total = workerBuffer.size() + size;
        if (total > MaxWorkerFrame || (!complete && total == MaxWorkerFrame)) {
            rejectWorkerResponse();
            return;
        }
        workerBuffer.append(chunk, size);
        if (!complete) continue;
        const auto doc = workerBuffer.isValidUtf8()
            ? QJsonDocument::fromJson(workerBuffer) : QJsonDocument{};
        workerBuffer.clear();
        if (!doc.isObject()) {
            rejectWorkerResponse();
            return;
        }
        workerEvent(epoch, doc.object());
    }
}

void GenerationController::workerEvent(quint64 epoch, const QJsonObject &event)
{
    if (closing || workerStopping || epoch != workerEpoch || finishingJob) return;
    const auto kind = event.value("event").toString();
    const auto id = event.value("request_id").toString();
    const auto current = [this, epoch, id] {
        return !closing && !workerStopping && epoch == workerEpoch && active.value("id").toString() == id;
    };
    if (kind == "ready") {
        if (workerReady || !compatibleHandshake(event)) {
            abortActive(trKey("Incompatible worker protocol. Reinstall matching application and backend."));
            return;
        }
        workerReady = true;
        sendActive();
        return;
    }
    if (active.isEmpty()) return;
    if (!workerReady || id.isEmpty()) {
        rejectWorkerResponse();
        return;
    }
    if (!current()) return;
    if (!validWorkerEvent(event)) {
        rejectWorkerResponse();
        return;
    }
    const auto message = event.value("message").toString().left(4096);
    if (kind == "streaming" || kind == "metrics" || kind == "memory_plan" || kind == "stage_metrics" || kind == "vae_cuda_audit" || kind == "model_cache" || kind == "lm_loader" || kind == "component_lifecycle") {
        const auto bytes = QJsonDocument(event).toJson(QJsonDocument::Compact);
        if (!active.isEmpty() && !telemetryLimited) {
            if (activeTelemetry.size() >= 8192 || telemetryBytes + bytes.size() > MaxTelemetry) {
                telemetryLimited = true;
            } else {
                activeTelemetry.append(event);
                telemetryBytes += bytes.size();
            }
        }
        emit logMessage(QString::fromUtf8(bytes.left(4096)));
    } else if (kind == "log" || kind == "status") {
        emit logMessage(message);
        if (kind == "status" && current()) emit statusMessage(message);
    } else if (kind == "progress" && !active.isEmpty()) {
        const int value=qBound(0,qRound(event.value("value").toDouble()*100),100);
        emit progressChanged(value);
        if (!current()) return;
        if (auto record=jobs.find(id);record!=jobs.end()) record->progress=value;
        emit statusMessage(message);
    } else if (kind == "error" && !active.isEmpty()) {
        paused = true;
        finishJob("Failed", message);
    } else if (kind == "result" && !active.isEmpty()) {
        bool any = false;
        for (const auto &entry : event.value("data").toArray()) {
            const auto audio = entry.toObject();
            if (!QFileInfo(audio.value("path").toString()).isFile()) continue;
            if (active.value("editPreview").toBool()) emit previewReady(id,audio.value("metas").toObject());
            else emit audioReady(audio);
            if (!current()) return;
            any = true;
            // Only expose canonical files inside this job's output directory.
            const auto root=QFileInfo(QDir(active.value("output").toString()).filePath(active.value("id").toString())).canonicalFilePath();
            const auto path=QFileInfo(audio.value("path").toString()).canonicalFilePath();
            const auto relative=QDir(root).relativeFilePath(path);
            if (!root.isEmpty() && !path.isEmpty() && relative!=".." && !relative.startsWith("../") &&
                !QDir::isAbsolutePath(relative)) {
                if (auto record=jobs.find(active.value("id").toString());record!=jobs.end())
                    record->outputs.append(QJsonObject{{"path",path}});
            }
        }
        if (!any) paused = true;
        finishJob(any ? "Completed" : "Failed", any ? QString{} : trKey("No valid audio returned."));
    }
}

void GenerationController::saveJobDiagnostics(const QString &state)
{
    if(active.isEmpty() || (activeTelemetry.isEmpty() && !telemetryLimited))return;
    const auto id=active.value("id").toString();
    if(id.isEmpty()||QFileInfo(id).fileName()!=id)return;
    const auto directory=QDir(active.value("output").toString()).filePath(id);
    if(!QDir().mkpath(directory))return;
    const auto params=active.value("params").toObject(),engine=active.value("engine").toObject();
    const QJsonObject document{{"schema_version",1},{"job_id",id},{"status",state},
        {"recorded_at",QDateTime::currentDateTimeUtc().toString(Qt::ISODate)},
        {"model",params.value("model").toString(engine.value("config").toString())},
        {"lm",engine.value("lm")},{"lm_enabled",engine.value("init_llm")},
        {"duration",params.value("audio_duration")},{"steps",params.value("inference_steps")},
        {"profile",engine.value("memory_mode")},{"device",engine.value("device")},
        {"events",activeTelemetry},{"event_limit_reached",telemetryLimited || activeTelemetry.size()>=8192}};
    QSaveFile file(QDir(directory).filePath("diagnostics.json"));
    const auto bytes=QJsonDocument(document).toJson(QJsonDocument::Indented);
    if(!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit()) {
        emit logMessage(trKey("Could not save file.")+": "+file.fileName());
        return;
    }
    // Only advertise diagnostics actually written by this job.
    const auto path=QFileInfo(file.fileName()).canonicalFilePath();
    const auto root=QFileInfo(directory).canonicalFilePath();
    if (!root.isEmpty() && !path.isEmpty() && QFileInfo(path).absolutePath()==root) {
        if (auto record=jobs.find(id);record!=jobs.end()) record->diagnosticsPath=path;
    }
}

void GenerationController::finishJob(const QString &state, const QString &message)
{
    if (active.isEmpty() || finishingJob) return;
    QScopedValueRollback guard(finishingJob, true);
    setJobState(active.value("id").toString(),state,message);
    emit logMessage(message);
    saveJobDiagnostics(state);
    activeTelemetry=QJsonArray{};
    active = {};
    emit jobFinished(state,message);
    emit queueChanged();
    if (!closing && !paused) QTimer::singleShot(0, this, [this] { startNext(); });
}

QString GenerationController::retryJob(const QString &id,bool resume)
{
    if (closing) return {};
    const auto record=jobs.constFind(id);
    if (record==jobs.cend() || (record->state!="Failed" && record->state!="Cancelled")) return {};
    if (!record->dependency.isEmpty() && jobs.constFind(record->dependency)->state!="Completed") return {};
    auto job=record->request;
    if (job.value("editPreview").toBool()) return {};
    const auto newId=QUuid::createUuid().toString(QUuid::WithoutBraces);
    job.insert("id",newId);
    job.insert("retry_of",id);
    if (resume) paused=false;
    return enqueue(job) ? newId : QString{};
}

bool GenerationController::cancelById(const QString &id)
{
    if (!id.isEmpty() && active.value("id").toString()==id) {
        if (finishingJob) return false;
        paused=true;
        stopWorker();
        finishJob("Cancelled");
        return true;
    }
    for (qsizetype i=0;i<pending.size();++i) {
        if (pending.at(i).value("id").toString()!=id) continue;
        pending.removeAt(i);
        setJobState(id,"Cancelled");
        emit queueChanged();
        return true;
    }
    return false;
}

void GenerationController::stopWorker()
{
    if (worker->state() == QProcess::NotRunning) return;
    workerStopping = true;
    workerReady = false;
    worker->kill();
}
