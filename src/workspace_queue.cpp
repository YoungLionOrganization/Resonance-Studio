#include "workspace.h"
#include "local_session.h"
#include <cmath>
#include <QtWidgets>
#include <QJsonDocument>
#include <QDir>
#include <QFileInfo>
#include <QStandardPaths>
#include "runtime_paths.h"
#include "model_catalog.h"
#include "audio_library.h"
#include <QProcessEnvironment>
#include <QSaveFile>
#include <QUuid>
#include <QDateTime>
#include <QTimer>
#include <QScopedValueRollback>

void Workspace::setupWorker()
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

void Workspace::writeLog(const QString &message)
{
    if (!message.isEmpty()) engineLog->appendPlainText(message);
}

void Workspace::updateQueueActions()
{
    if (cancelAction) cancelAction->setEnabled(!active.isEmpty());
    if (resumeAction) resumeAction->setEnabled(paused && !pending.isEmpty());
    if (!queueTable || !retryButton || !removeButton) return;
    const auto *state = queueTable->item(queueTable->currentRow(), 1);
    const auto key = state ? state->data(Qt::UserRole).toString() : QString{};
    retryButton->setEnabled(key == "Failed" || key == "Cancelled");
    removeButton->setEnabled(key == "Waiting");
}

void Workspace::enqueue()
{
    QString error;
    if (enqueueSnapshot(project(),&error).isEmpty())
        QMessageBox::warning(this,windowTitle(),trKey(error));
}

QString Workspace::enqueueSnapshot(const QJsonObject &snapshot,QString *error)
{
    if (closing) { if (error) *error="Session is closing."; return {}; }
    const auto task = snapshot.value("task_type").toString();
    const bool idea = snapshot.value("input_mode").toString() == "idea";
    const auto source = snapshot.value("source").toString();
    const auto reference = snapshot.value("reference").toString();
    const auto fail = [error](const QString &message) { if (error) *error=message; };
    if (idea && (task != "text2music" || snapshot.value("instrumental").toBool() ||
                 snapshot.value("caption").toString().trimmed().isEmpty())) {
        fail("Song idea mode requires a description, vocal generation and New music.");
        return {};
    }
    if (task == "text2music" && snapshot.value("caption").toString().trimmed().isEmpty() &&
        (snapshot.value("instrumental").toBool() || snapshot.value("lyrics").toString().trimmed().isEmpty())) {
        fail("Enter a description or lyrics.");
        return {};
    }
    if ((task != "text2music" || !source.isEmpty()) && !QFileInfo(source).isFile()) {
        fail("Choose a valid source audio file.");
        return {};
    }
    if (!reference.isEmpty() && !QFileInfo(reference).isFile()) {
        fail("Choose a valid reference audio file.");
        return {};
    }
    QJsonObject params;
    for (const auto &entry : schema) {
        const auto key = entry.toObject().value("key").toString();
        params.insert(key, snapshot.value(key));
    }
    const auto chosen=params.value("model").toString();
    const auto modelInfo=modelDefaults(chosen.isEmpty()?engineSettings().value("config").toString():chosen);
    if(modelInfo.known && !modelInfo.base && (task=="extract"||task=="lego"||task=="complete")){
        fail("This task requires a Base model.");return {};
    }
    if(modelInfo.turbo){
        // Keep the saved project unchanged; normalize unsupported effective inputs.
        params.insert("guidance_scale",1.0);params.insert("use_adg",false);
        params.insert("cfg_interval_start",0);params.insert("cfg_interval_end",1);
    }
    if (params.value("cfg_interval_start").toDouble() > params.value("cfg_interval_end").toDouble() ||
        (!params.value("use_random_seed").toBool() && params.value("seed").toInt() < 0) ||
        (task == "repaint" && params.value("repainting_end").toDouble() != -1 &&
         params.value("repainting_end").toDouble() <= params.value("repainting_start").toDouble())) {
        fail("Invalid duration, BPM, seed, CFG range or repaint range.");
        return {};
    }
    const auto times = params.value("timesteps").toString().trimmed();
    if (!times.isEmpty()) {
        double previous = 2;
        const auto entries = times.split(',');
        if (entries.size() < 2) { fail("Timesteps must descend between 0 and 1."); return {}; }
        for (const auto &entry : entries) {
            bool ok = false;
            const double value = entry.toDouble(&ok);
            if (!ok || !(value >= 0 && value <= 1 && value < previous)) {
                fail("Timesteps must descend between 0 and 1.");
                return {};
            }
            previous = value;
        }
    }
    params.insert("sample_mode", idea);
    if (idea) params.insert("sample_query", snapshot.value("caption").toString().trimmed());
    params.insert("prompt", snapshot.value("caption").toString().trimmed());
    params.insert("lyrics", snapshot.value("instrumental").toBool() ? QString("[inst]") : snapshot.value("lyrics").toString().trimmed());
    for (const auto *key : {"audio_duration", "bpm"})
        if (params.value(key).toInt() == 0) params.remove(key);
    for (const auto *key : {"model", "key_scale", "time_signature", "timesteps", "instruction", "audio_code_string"})
        if (params.value(key).toString().isEmpty()) params.remove(key);
    if (task == "cover" || task == "repaint" || task == "extract") params.insert("thinking", false);
    const auto engine = engineSettings();
    if (engine.value("audio_codec").toString()!="native" &&
        (modelInfo.id!="acestep-v15-turbo" || task!="text2music" || idea ||
         params.value("use_format").toBool() || !source.isEmpty() || !reference.isEmpty())) {
        fail("Experimental codec requires Turbo text2music without source or reference audio.");
        return {};
    }
    if (idea && !engine.value("init_llm").toBool()) {
        fail("Enable LM");
        return {};
    }
    const auto output = outputDirectory();
    if (!QDir().mkpath(output)) { fail("Could not save file."); return {}; }
    const auto id = QUuid::createUuid().toString(QUuid::WithoutBraces);
    appendJob(QJsonObject{{"op","generate"},{"id",id},{"output",output},
                          {"params",params},{"project",snapshot},{"engine",engine}});
    if(settings.value("show-queue-on-generate",true).toBool()){
        queueDock->show();queueDock->raise();
    }
    startNext();
    updateQueueActions();
    return id;
}

void Workspace::appendJob(QJsonObject job)
{
    const auto id=job.value("id").toString();
    const int row=queueTable->rowCount();
    job.insert("row",row);
    jobs.insert(id,JobRecord{job});
    jobOrder.append(id);
    queueTable->insertRow(row);
    const auto title=job.value("project").toObject().value("title").toString();
    auto *name=new QTableWidgetItem(title.isEmpty()?trKey("Untitled"):title);
    name->setData(Qt::UserRole,id);
    queueTable->setItem(row,0,name);
    auto *state=new QTableWidgetItem(trKey("Waiting"));
    state->setData(Qt::UserRole,"Waiting");
    queueTable->setItem(row,1,state);
    pending.enqueue(job);
}

void Workspace::setJobState(const QString &id,const QString &state,const QString &message)
{
    auto record=jobs.find(id);
    if (record==jobs.end()) return;
    record->state=state;
    record->message=message;
    if (state=="Completed") record->progress=100;
    if (auto *item=queueTable->item(record->request.value("row").toInt(),1)) {
        item->setData(Qt::UserRole,state);
        item->setText(trKey(state));
        item->setToolTip(message);
    }
}

QJsonObject Workspace::sessionCommand(const QString &method,const QJsonObject &params,bool allowGenerate,bool allowControl,bool allowResults)
{
    using local_session::error;
    using local_session::result;
    if (closing) return error("session_closing","Session is closing");
    if (method=="capabilities") {
        QJsonArray methods{"capabilities","status","models.list","models.info","queue.list","job.status","hardware.status"};
        if (allowGenerate) methods.append("generate");
        if (allowControl) { methods.append("job.cancel"); methods.append("queue.pause"); }
        if (allowControl && allowGenerate) { methods.append("job.retry"); methods.append("queue.resume"); }
        if (allowResults) { methods.append("job.result"); methods.append("job.diagnostics"); methods.append("library.list"); }
        return result({{"protocol",local_session::Version},{"methods",methods},
                       {"generation_enabled",allowGenerate},{"control_enabled",allowControl},
                       {"results_enabled",allowResults},{"transport","local-json-lines"}});
    }
    if (method=="status")
        return result({{"paused",paused},{"pending",qint64(pending.size())},
                       {"active_job_id",active.value("id").toString()},
                       {"worker_running",worker->state()!=QProcess::NotRunning}});
    if (method=="hardware.status") {
        // Reuse the asynchronous desktop monitor; never launch a probe on
        // the GUI thread in response to an automation request.
        const auto number=[](qint64 n){return n<0?QJsonValue(QJsonValue::Null):QJsonValue(n);};
        const auto &s=latestHardware;
        const auto timestamp=latestHardwareAt.isValid()?QJsonValue(latestHardwareAt.toString(Qt::ISODateWithMs)):QJsonValue(QJsonValue::Null);
        const auto age=latestHardwareAt.isValid()?QJsonValue(qMax(qint64(0),latestHardwareAt.msecsTo(QDateTime::currentDateTimeUtc()))):QJsonValue(QJsonValue::Null);
        return result({{"sampled_at",timestamp},{"sample_age_ms",age},
                       {"ram_total_mib",number(s.ramTotalMiB)},{"ram_available_mib",number(s.ramAvailableMiB)},
                       {"swap_available_mib",number(s.swapAvailableMiB)},{"gpu_name",s.gpuName.isEmpty()?QJsonValue(QJsonValue::Null):QJsonValue(s.gpuName)},
                       {"gpu_utilization_percent",number(s.gpuUtilization)},{"vram_used_mib",number(s.vramUsedMiB)},
                       {"vram_total_mib",number(s.vramTotalMiB)}});
    }
    if (method=="queue.pause" || method=="queue.resume") {
        if (!allowControl || (method=="queue.resume" && !allowGenerate))
            return error("permission_denied","Queue control requires --automation-control; resume also requires --automation-generate");
        if (!params.isEmpty()) return error("invalid_params","Queue control takes no parameters");
        setQueuePaused(method=="queue.pause");
        return result({{"paused",paused},{"pending",qint64(pending.size())}});
    }
    if (method=="models.list") {
        const auto engine=engineSettings();
        const QDir root(QDir(engine.value("repo").toString()).filePath("checkpoints"));
        QJsonArray models;
        // Directory discovery is lightweight; the worker still validates the
        // checkpoint at execution. Do not scan tensor headers on every API call.
        for (const auto &id:root.entryList({"acestep-v15*"},QDir::Dirs|QDir::NoDotAndDotDot)) {
            const auto m=modelDefaults(id);
            if (m.known) models.append(QJsonObject{{"id",id},{"steps",m.steps},{"guidance",m.cfg},{"shift",m.shift}});
        }
        return result({{"models",models},{"default_model",engine.value("config")}});
    }
    if (method=="models.info") {
        for (auto it=params.begin();it!=params.end();++it)
            if (it.key()!="model_id") return error("invalid_params","Unsupported parameter: "+it.key());
        const auto idValue=params.value("model_id");
        const auto id=idValue.toString();
        if (!idValue.isString() || id.isEmpty() || QFileInfo(id).fileName()!=id || id=="." || id=="..")
            return error("invalid_params","model_id must be a valid model identifier");
        if (!modelDefaults(id).known) return error("invalid_model","Unknown model identifier");
        const QDir root(QDir(engineSettings().value("repo").toString()).filePath("checkpoints"));
        const auto m=inspectModel(root.path(),id);
        QJsonObject data{{"id",m.id},{"family",m.family},{"nominal",m.nominal},
                         {"installed",m.installed},{"complete",m.complete},
                         {"turbo",m.turbo},{"base",m.base},{"bytes",m.bytes},
                         {"tensors",m.tensors},{"dtypes",QJsonArray::fromStringList(m.dtypes)}};
        if (m.family=="DiT") {
            data.insert("steps",m.steps);
            data.insert("guidance",m.cfg);
            data.insert("shift",m.shift);
        }
        return result(data);
    }
    const auto jobInfo=[this](const QString &id) {
        const auto record=jobs.constFind(id);
        if (record==jobs.cend()) return QJsonObject{};
        const auto &job=record->request;
        QJsonObject data{{"job_id",id},{"status",record->state.toLower()},
                         {"model",job.value("params").toObject().value("model").toString(job.value("engine").toObject().value("config").toString())},
                         {"progress_percent",record->progress}};
        if (job.contains("retry_of")) data.insert("retry_of",job.value("retry_of"));
        return data;
    };
    if (method=="queue.list") {
        const auto number=params.value("offset");
        const int total=int(jobOrder.size());
        const double offset=number.toDouble(0);
        if ((!number.isUndefined() && !number.isDouble()) || offset<0 || offset>total || std::floor(offset)!=offset)
            return error("invalid_params","offset must be an integer within the queue");
        QJsonArray items;
        const int start=int(offset),end=start+qMin(100,total-start);
        for (int row=start;row<end;++row) items.append(jobInfo(jobOrder.at(row)));
        return result({{"jobs",items},{"total",total},{"next_offset",end<total?QJsonValue(end):QJsonValue(QJsonValue::Null)}});
    }
    if (method=="library.list") {
        if (!allowResults)
            return error("permission_denied","Start with --automation-results to allow library queries");
        const QStringList allowed{"offset","limit","query"};
        for (auto it=params.begin();it!=params.end();++it)
            if (!allowed.contains(it.key())) return error("invalid_params","Unsupported parameter: "+it.key());
        const auto queryVal=params.value("query");
        if (!queryVal.isUndefined() && (!queryVal.isString() || queryVal.toString().size()>128))
            return error("invalid_params","query must be a string of at most 128 characters");
        const auto limitVal=params.value("limit");
        const double limitD=limitVal.toDouble(50);
        if (!limitVal.isUndefined() && (!limitVal.isDouble() || limitD<1 || limitD>100 || std::floor(limitD)!=limitD))
            return error("invalid_params","limit must be an integer from 1 to 100");
        const auto offsetVal=params.value("offset");
        const double offsetD=offsetVal.toDouble(0);
        if (!offsetVal.isUndefined() && (!offsetVal.isDouble() || offsetD<0 || std::floor(offsetD)!=offsetD))
            return error("invalid_params","offset must be a non-negative integer");
        const auto query=queryVal.toString().trimmed();
        const auto &records=audioLibrary ? audioLibrary->records() : QJsonArray{};
        QJsonArray matched;
        for (const auto &entry : records) {
            const auto record=entry.toObject();
            const auto rawPath=record.value("path").toString();
            const QFileInfo info(rawPath);
            auto title=record.value("title").toString();
            if (title.isEmpty()) title=info.baseName();
            if (!query.isEmpty() && !title.contains(query,Qt::CaseInsensitive) &&
                !info.fileName().contains(query,Qt::CaseInsensitive))
                continue;
            const bool exists=info.isFile();
            const auto canonical=exists ? info.canonicalFilePath() : QString{};
            QJsonObject item{{"title",title},{"format",info.suffix().toUpper()},
                             {"date",record.value("date").toString()},
                             {"exists",exists && !canonical.isEmpty()},
                             {"path",(exists && !canonical.isEmpty())?QJsonValue(canonical):QJsonValue(QJsonValue::Null)}};
            const auto metas=record.value("meta").toObject().value("metas").toObject();
            for (const auto *key : {"bpm","seed","duration"}) {
                const auto val=metas.value(key);
                if (!val.isUndefined() && !val.isNull()) item.insert(key,val);
            }
            matched.append(item);
        }
        const int total=int(matched.size());
        if (offsetD>total) return error("invalid_params","offset exceeds matched library entries");
        const int start=int(offsetD),end=start+qMin(int(limitD),total-start);
        QJsonArray page;
        for (int i=start;i<end;++i) page.append(matched.at(i));
        return result({{"items",page},{"total",total},{"next_offset",end<total?QJsonValue(end):QJsonValue(QJsonValue::Null)}});
    }
    if (method=="job.status" || method=="job.result" || method=="job.diagnostics" || method=="job.cancel" || method=="job.retry") {
        if ((method=="job.cancel" || method=="job.retry") && !allowControl)
            return error("permission_denied","Start with --automation-control to allow job control");
        if (method=="job.retry" && !allowGenerate)
            return error("permission_denied","Retry also requires --automation-generate");
        if ((method=="job.result" || method=="job.diagnostics") && !allowResults)
            return error("permission_denied","Start with --automation-results to allow result paths");
        const auto id=params.value("job_id").toString();
        if (id.isEmpty()) return error("invalid_params","job_id is required");
        const auto record=jobs.constFind(id);
        if (record==jobs.cend()) return error("job_not_found","Job not found in this session");
        if (method=="job.status") return result(jobInfo(id));
        if (method=="job.result" || method=="job.diagnostics") {
            if (record->state!="Completed" && record->state!="Failed" && record->state!="Cancelled")
                return error("job_not_finished","Job is not in a terminal state");
            auto data=jobInfo(id);
            if (method=="job.result") data.insert("outputs",record->outputs);
            else {
                const QFileInfo file(record->diagnosticsPath);
                const bool available=!record->diagnosticsPath.isEmpty() && file.isFile() &&
                                     file.canonicalFilePath()==record->diagnosticsPath;
                data.insert("available",available);
                if (available) data.insert("path",record->diagnosticsPath);
            }
            return result(data);
        }
        if (method=="job.cancel") {
            if (!cancelById(id)) return error("invalid_job_state","Only waiting or running jobs can be cancelled");
            return result(jobInfo(id));
        }
        if (pending.size()>=32) return error("queue_full","External generation limit is 32 waiting jobs");
        const auto retry=retryJob(id,false);
        if (retry.isEmpty()) return error("invalid_job_state","Only failed or cancelled jobs can be retried");
        return result({{"job_id",retry},{"retry_of",id},{"accepted",true}});
    }
    if (method=="generate") {
        if (!allowGenerate) return error("permission_denied","Start with --automation-generate to allow generation");
        // Initial public surface is deliberately limited to new music.
        // Never accept arbitrary source paths, engine overrides or commands.
        const QStringList allowed{"prompt","duration","model","instrumental","lyrics","title","seed","idempotency_key"};
        for (auto it=params.begin();it!=params.end();++it)
            if (!allowed.contains(it.key())) return error("invalid_params","Unsupported generation parameter: "+it.key());
        const auto keyValue=params.value("idempotency_key");
        const auto key=keyValue.toString();
        if (!keyValue.isUndefined() && (!keyValue.isString() || key.isEmpty() || key.size()>128))
            return error("invalid_params","idempotency_key must be a nonempty string of at most 128 characters");
        auto body=params;
        body.remove("idempotency_key");
        const auto fingerprint=QCryptographicHash::hash(QJsonDocument(body).toJson(QJsonDocument::Compact),
                                                       QCryptographicHash::Sha256);
        if (!key.isEmpty()) {
            const auto previous=generationKeys.constFind(key);
            if (previous!=generationKeys.cend()) {
                if (previous->first!=fingerprint)
                    return error("idempotency_conflict","This key is already bound to a different request");
                return result({{"job_id",previous->second},{"accepted",true},{"replayed",true}});
            }
            // Do not silently forget a key and risk duplicate generation.
            if (generationKeys.size()>=4096)
                return error("idempotency_capacity","Session idempotency key capacity reached");
        }
        if (pending.size()>=32) return error("queue_full","External generation limit is 32 waiting jobs");
        const auto prompt=params.value("prompt");
        const auto duration=params.value("duration");
        const auto instrumentalValue=params.value("instrumental");
        const auto seed=params.value("seed");
        for (const auto *key : {"model","lyrics","title"})
            if (params.contains(key) && !params.value(key).isString())
                return error("invalid_params",QString(key)+" must be a string");
        if (!prompt.isString() || prompt.toString().trimmed().isEmpty() ||
            !duration.isDouble() || duration.toDouble()<10 || duration.toDouble()>600 ||
            std::floor(duration.toDouble())!=duration.toDouble() ||
            (!instrumentalValue.isUndefined() && !instrumentalValue.isBool()) ||
            (!seed.isUndefined() && (!seed.isDouble() || seed.toDouble()<0 ||
             seed.toDouble()>2147483647 || std::floor(seed.toDouble())!=seed.toDouble())))
            return error("invalid_params","Use a nonempty prompt, integer duration 10–600, optional boolean instrumental and integer seed");
        const auto engine=engineSettings();
        const auto model=params.value("model").toString(engine.value("config").toString());
        const auto info=modelDefaults(model);
        if (!info.known || !model.startsWith("acestep-v15") ||
            !QFileInfo(QDir(engine.value("repo").toString()).filePath("checkpoints/"+model)).isDir())
            return error("invalid_model","Choose a supported installed DiT model");
        QJsonObject snapshot;
        for (const auto &entry:schema) {
            const auto spec=entry.toObject();
            snapshot.insert(spec.value("key").toString(),spec.value("default"));
        }
        snapshot.insert("title",params.value("title").toString());
        snapshot.insert("caption",prompt);
        snapshot.insert("lyrics",params.value("lyrics").toString());
        snapshot.insert("instrumental",instrumentalValue.toBool(true));
        snapshot.insert("input_mode","advanced");
        snapshot.insert("task_type","text2music");
        snapshot.insert("model",model);
        snapshot.insert("audio_duration",duration);
        snapshot.insert("inference_steps",info.steps);
        snapshot.insert("guidance_scale",info.cfg);
        snapshot.insert("shift",info.shift);
        snapshot.insert("thinking",false);
        snapshot.insert("use_format",false);
        snapshot.insert("use_cot_metas",false);
        snapshot.insert("use_cot_caption",false);
        snapshot.insert("use_cot_language",false);
        if (!seed.isUndefined()) { snapshot.insert("seed",seed);snapshot.insert("use_random_seed",false); }
        QString failure;
        const auto id=enqueueSnapshot(snapshot,&failure);
        if (id.isEmpty()) return error("generation_rejected",failure);
        if (!key.isEmpty()) generationKeys.insert(key,qMakePair(fingerprint,id));
        return result({{"job_id",id},{"accepted",true},{"replayed",false}});
    }
    return error("unknown_method","Unsupported local session method");
}

void Workspace::setQueuePaused(bool value)
{
    paused=value;
    if (!paused) startNext();
    updateQueueActions();
}

void Workspace::startNext()
{
    if (closing || paused || workerStopping || finishingJob || modelSetupRunning || !active.isEmpty() || pending.isEmpty()) return;
    const auto engine = pending.head().value("engine").toObject();
    const auto repo = engine.value("repo").toString();
    const auto python = pythonInterpreter(engine.value("env").toString());
    if (worker->state() != QProcess::NotRunning && (repo != workerRepo || python != workerPython)) {
        stopWorker();
        return;
    }
    active = pending.dequeue();
    idleAdaptive=engine.value("memory_mode").toString()=="adaptive";
    idleSinceMs=0;idlePressureSamples=0;
    activeTelemetry = QJsonArray{};
    workerDiagnosticBytes = telemetryBytes = 0;
    telemetryLimited = false;
    const auto id = active.value("id").toString();
    const auto starting = [this, id] { return !closing && active.value("id").toString() == id; };
    setJobState(id,"Running");
    if (!starting()) return;
    progress->setValue(0);
    if (!starting()) return;
    progress->show();
    updateQueueActions();
    if (!starting()) return;
    if (worker->state() == QProcess::NotRunning) {
        const auto script = workerScript(QCoreApplication::applicationDirPath(), qEnvironmentVariable("RESONANCE_WORKER_DIR"));
        if (!QFileInfo(script).isFile() || !QFileInfo(python).isFile() ||
            !QFileInfo(QDir(repo).filePath("acestep")).isDir()) {
            paused = true;
            finishJob("Failed", trKey("Backend or Python environment not found."));
            return;
        }
        if (!worker->program().isEmpty()) setupWorker();
        workerRepo = repo;
        workerPython = python;
        workerReady = false;
        workerBuffer.clear();
        auto env = QProcessEnvironment::systemEnvironment();
        env.insert("PYTHONUTF8", "1");
        env.remove("PYTHONHOME");
        env.remove("PYTHONPATH");
        env.insert("PYTHONNOUSERSITE","1");
        env.insert("PYTHONDONTWRITEBYTECODE","1");
        env.insert("HF_HUB_OFFLINE", "1");
        env.insert("TRANSFORMERS_OFFLINE", "1");
        worker->setProcessEnvironment(env);
        worker->setWorkingDirectory(repo);
        worker->setProgram(python);
        worker->setArguments({"-u", script});
        const auto epoch = workerEpoch;
        worker->start();
        QTimer::singleShot(20000, this, [this, epoch, starting] {
            if (epoch != workerEpoch || workerReady || workerStopping || !starting()) return;
            paused = true;
            stopWorker();
            finishJob("Failed", trKey("Worker exited unexpectedly."));
        });
    } else if (workerReady) {
        if (worker->write(QJsonDocument(active).toJson(QJsonDocument::Compact) + '\n') < 0) {
            paused = true;
            const auto error = worker->errorString();
            stopWorker();
            finishJob("Failed", error);
        }
    }
}

namespace {
constexpr qsizetype MaxWorkerFrame = 8 * 1024 * 1024; // Includes LF, as in wire.py.
constexpr qsizetype MaxTelemetry = 8 * 1024 * 1024;
constexpr qsizetype MaxDiagnostics = 64 * 1024;
constexpr qsizetype ReadChunk = 16 * 1024;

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

void Workspace::readWorkerDiagnostics()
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
            writeLog(text);
        }
    }
}

void Workspace::rejectWorkerResponse()
{
    workerBuffer.clear();
    paused = true;
    stopWorker();
    const auto message = trKey("Invalid or incomplete worker response.");
    if (active.isEmpty()) writeLog(message);
    else finishJob("Failed", message);
}

void Workspace::readWorker()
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

void Workspace::workerEvent(quint64 epoch, const QJsonObject &event)
{
    if (closing || workerStopping || epoch != workerEpoch || finishingJob) return;
    const auto kind = event.value("event").toString();
    const auto id = event.value("request_id").toString();
    const auto current = [this, epoch, id] {
        return !closing && !workerStopping && epoch == workerEpoch && active.value("id").toString() == id;
    };
    if (kind == "ready") {
        if (event.contains("request_id")) return;
    } else {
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
    }
    const auto message = event.value("message").toString().left(4096);
    if (kind == "ready") {
        if (workerReady) return;
        if (event.value("protocol_version").toInt(-1)!=1) {
            paused=true;
            stopWorker();
            finishJob("Failed",trKey("Incompatible worker protocol. Reinstall matching application and backend."));
            return;
        }
        workerReady = true;
        if (!active.isEmpty() && worker->write(QJsonDocument(active).toJson(QJsonDocument::Compact)+'\n') < 0) {
            paused = true;
            const auto error = worker->errorString();
            stopWorker();
            finishJob("Failed", error);
        }
    } else if (kind == "streaming" || kind == "metrics" || kind == "memory_plan" || kind == "stage_metrics" || kind == "vae_cuda_audit" || kind == "model_cache" || kind == "lm_loader" || kind == "component_lifecycle") {
        const auto bytes = QJsonDocument(event).toJson(QJsonDocument::Compact);
        if (!active.isEmpty() && !telemetryLimited) {
            if (activeTelemetry.size() >= 8192 || telemetryBytes + bytes.size() > MaxTelemetry) {
                telemetryLimited = true;
            } else {
                activeTelemetry.append(event);
                telemetryBytes += bytes.size();
            }
        }
        writeLog(QString::fromUtf8(bytes.left(4096)));
    } else if (kind == "log" || kind == "status") {
        writeLog(message);
        if (kind == "status" && current()) statusBar()->showMessage(message);
    } else if (kind == "progress" && !active.isEmpty()) {
        const int value=qBound(0,qRound(event.value("value").toDouble()*100),100);
        progress->setValue(value);
        if (!current()) return;
        if (auto record=jobs.find(id);record!=jobs.end()) record->progress=value;
        statusBar()->showMessage(message);
    } else if (kind == "error" && !active.isEmpty()) {
        paused = true;
        finishJob("Failed", message);
    } else if (kind == "result" && !active.isEmpty()) {
        bool any = false;
        for (const auto &entry : event.value("data").toArray()) {
            const auto audio = entry.toObject();
            if (!QFileInfo(audio.value("path").toString()).isFile()) continue;
            appendAudio(audio);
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

void Workspace::saveJobDiagnostics(const QString &state)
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
        writeLog(trKey("Could not save file.")+": "+file.fileName());
        return;
    }
    // Only advertise diagnostics actually written by this job.
    const auto path=QFileInfo(file.fileName()).canonicalFilePath();
    const auto root=QFileInfo(directory).canonicalFilePath();
    if (!root.isEmpty() && !path.isEmpty() && QFileInfo(path).absolutePath()==root) {
        if (auto record=jobs.find(id);record!=jobs.end()) record->diagnosticsPath=path;
    }
}

void Workspace::finishJob(const QString &state, const QString &message)
{
    if (active.isEmpty() || finishingJob) return;
    QScopedValueRollback guard(finishingJob, true);
    setJobState(active.value("id").toString(),state,message);
    writeLog(message);
    statusBar()->showMessage(message.isEmpty() ? trKey(state) : message, 6000);
    saveJobDiagnostics(state);
    activeTelemetry=QJsonArray{};
    active = {};
    idleSinceMs=QDateTime::currentMSecsSinceEpoch();
    progress->hide();
    updateQueueActions();
    if (!closing && !paused) QTimer::singleShot(0, this, [this] { startNext(); });
}

QString Workspace::retryJob(const QString &id,bool resume)
{
    const auto record=jobs.constFind(id);
    if (record==jobs.cend() || (record->state!="Failed" && record->state!="Cancelled")) return {};
    auto job=record->request;
    const auto newId=QUuid::createUuid().toString(QUuid::WithoutBraces);
    job.insert("id",newId);
    job.insert("retry_of",id);
    appendJob(job);
    if (resume) paused=false;
    startNext();
    updateQueueActions();
    return newId;
}

void Workspace::retrySelectedJob()
{
    const auto *name=queueTable->item(queueTable->currentRow(),0);
    if (name) retryJob(name->data(Qt::UserRole).toString(),true);
}

bool Workspace::cancelById(const QString &id)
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
        updateQueueActions();
        return true;
    }
    return false;
}

void Workspace::removeSelectedJob()
{
    const auto *name=queueTable->item(queueTable->currentRow(),0);
    const auto *state=queueTable->item(queueTable->currentRow(),1);
    if (name && state && state->data(Qt::UserRole).toString()=="Waiting")
        cancelById(name->data(Qt::UserRole).toString());
}

void Workspace::cancelJob()
{
    if (active.isEmpty()) return;
    const auto id=active.value("id").toString();
    if (QMessageBox::question(this,windowTitle(),trKey("Cancel active inference?"))!=QMessageBox::Yes) return;
    // A nested dialog event loop may have completed the original job.
    if (active.value("id").toString()==id) cancelById(id);
}

void Workspace::stopWorker()
{
    if (worker->state() == QProcess::NotRunning) return;
    workerStopping = true;
    workerReady = false;
    worker->kill();
}

