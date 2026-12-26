#include "workspace.h"
#include "generation_request.h"
#include "local_session.h"
#include <cmath>
#include <optional>
#include <QtWidgets>
#include <QJsonDocument>
#include <QSaveFile>
#include <QUuid>
#include <QDir>
#include <QFileInfo>
#include "model_catalog.h"
#include "audio_library.h"
#include <QDateTime>

void Workspace::connectGeneration()
{
    connect(&controller, &GenerationController::jobAdded, this, &Workspace::appendJobRow);
    connect(&controller, &GenerationController::stateChanged, this,
            [this](int row, const QString &state, const QString &message) {
        if (auto *item=queueTable->item(row,1)) {
            item->setData(Qt::UserRole,state);
            item->setText(trKey(state));
            item->setToolTip(message);
        }
        if (state=="Running") {
            const auto engine=controller.currentRequest().value("engine").toObject();
            idleAdaptive=engine.value("memory_mode").toString()=="adaptive";
            idleSinceMs=0;
            idlePressureSamples=0;
            progress->show();
        }
    });
    connect(&controller, &GenerationController::progressChanged, progress, &QProgressBar::setValue);
    connect(&controller, &GenerationController::queueChanged, this, [this] {
        updateQueueActions();
        if (recoveryLock && !importingJobs && !saveQueueRecovery()) {
            const auto message=trKey("Queue recovery could not save all jobs.");
            writeLog(message);
            statusBar()->showMessage(message,10000);
        }
    });
    connect(&controller, &GenerationController::logMessage, this, &Workspace::writeLog);
    connect(&controller, &GenerationController::audioReady, this, &Workspace::appendAudio);
    connect(&controller, &GenerationController::statusMessage, this,
            [this](const QString &message) { statusBar()->showMessage(message); });
    connect(&controller, &GenerationController::jobFinished, this,
            [this](const QString &state, const QString &message) {
        idleSinceMs=QDateTime::currentMSecsSinceEpoch();
        progress->hide();
        statusBar()->showMessage(message.isEmpty() ? trKey(state) : message, 6000);
    });
}

void Workspace::writeLog(const QString &message)
{
    if (!message.isEmpty()) engineLog->appendPlainText(message);
}

void Workspace::updateQueueActions()
{
    if (cancelAction) cancelAction->setEnabled(!controller.currentRequest().isEmpty());
    if (resumeAction) resumeAction->setEnabled(controller.isPaused());
    if (!queueTable || !retryButton || !removeButton) return;
    pauseButton->setText(trKey(controller.isPaused() ? "Resume" : "Pause queue"));
    const int row=queueTable->currentRow();
    const auto *name=queueTable->item(row,0);
    const auto &jobs=controller.records();
    const auto job=name ? jobs.constFind(name->data(Qt::UserRole).toString()) : jobs.cend();
    const bool waiting=job!=jobs.cend() && job->state=="Waiting";
    retryButton->setEnabled(job!=jobs.cend() && (job->state=="Failed" || job->state=="Cancelled") &&
        !job->request["editPreview"].toBool() &&
        (job->dependency.isEmpty() || jobs.value(job->dependency).state=="Completed"));
    removeButton->setEnabled(waiting);
    jobPriority->setEnabled(waiting);
    jobPriority->setCurrentIndex(job==jobs.cend() ? 1 : job->priority+1);
    jobDependency->clear();
    if (waiting) {
        jobDependency->addItem(trKey("No dependency"),QString{});
        for (int i=0;i<row;++i) {
            const auto *item=queueTable->item(i,0);
            if (!item) continue;
            const auto id=item->data(Qt::UserRole).toString();
            const auto parent=jobs.constFind(id);
            if (parent==jobs.cend() || (parent->state!="Waiting" && parent->state!="Running" &&
                                       id!=job->dependency)) continue;
            jobDependency->addItem(trKey("Wait for job")+" #"+QString::number(i+1)+" — "+item->text(),id);
        }
        jobDependency->setCurrentIndex(jobDependency->findData(job->dependency));
    }
    jobDependency->setVisible(jobDependency->count()>1);
}

void Workspace::enqueue()
{
    QString error;
    if (enqueueSnapshot(project(),&error).isEmpty())
        QMessageBox::warning(this,windowTitle(),trKey(error));
}

QString Workspace::enqueueSnapshot(const QJsonObject &snapshot,QString *error)
{
    if (controller.isClosing()) { if (error) *error="Session is closing."; return {}; }
    const auto job = generationRequest(snapshot, schema, engineSettings(), outputDirectory(), error);
    if (job.isEmpty()) return {};
    const auto id = job.value("id").toString();
    if (!controller.enqueue(job)) return {};
    if(settings.value("show-queue-on-generate",true).toBool()){
        queueDock->show();queueDock->raise();
    }
    return id;
}

void Workspace::appendJobRow(const QJsonObject &job)
{
    const auto id=job.value("id").toString();
    const int row=job.value("row").toInt();
    queueTable->insertRow(row);
    const auto title=job.value("project").toObject().value("title").toString();
    auto *name=new QTableWidgetItem(title.isEmpty()?trKey("Untitled"):title);
    name->setData(Qt::UserRole,id);
    queueTable->setItem(row,0,name);
    auto *state=new QTableWidgetItem(trKey("Waiting"));
    state->setData(Qt::UserRole,"Waiting");
    queueTable->setItem(row,1,state);
}

QJsonObject Workspace::sessionCommand(const QString &method,const QJsonObject &params,bool allowGenerate,bool allowControl,bool allowResults)
{
    using local_session::error;
    using local_session::result;
    const auto &jobs=controller.records();
    const auto &jobOrder=controller.order();
    if (controller.isClosing()) return error("session_closing","Session is closing");
    if (method=="capabilities") {
        QJsonArray methods{"capabilities","status","models.list","models.info","queue.list","job.status","hardware.status"};
        if (allowGenerate) methods.append("generate");
        if (allowControl) { methods.append("job.cancel"); methods.append("job.priority"); methods.append("job.dependency"); methods.append("queue.pause"); }
        if (allowControl && allowGenerate) { methods.append("job.retry"); methods.append("queue.resume"); }
        if (allowResults) { methods.append("job.result"); methods.append("job.diagnostics"); methods.append("library.list"); }
        return result({{"protocol",local_session::Version},{"methods",methods},
                       {"generation_enabled",allowGenerate},{"control_enabled",allowControl},
                       {"results_enabled",allowResults},{"transport","local-json-lines"}});
    }
    if (method=="status")
        return result({{"paused",controller.isPaused()},{"pending",qint64(controller.waitingCount())},
                       {"active_job_id",controller.currentRequest().value("id").toString()},
                       {"worker_running",controller.workerRunning()}});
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
        controller.setQueuePaused(method=="queue.pause");
        return result({{"paused",controller.isPaused()},{"pending",qint64(controller.waitingCount())}});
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
    const auto jobInfo=[&jobs](const QString &id) {
        const auto record=jobs.constFind(id);
        if (record==jobs.cend()) return QJsonObject{};
        const auto &job=record->request;
        QJsonObject data{{"job_id",id},{"status",record->state.toLower()},
                         {"model",job.value("params").toObject().value("model").toString(job.value("engine").toObject().value("config").toString())},
                         {"priority",record->priority},{"progress_percent",record->progress}};
        if (!record->dependency.isEmpty()) data.insert("depends_on",record->dependency);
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
    if (method=="job.dependency") {
        if (!allowControl) return error("permission_denied","Job control permission required");
        const auto id=params.value("job_id").toString();
        if (params.size()!=2 || id.isEmpty() || !params["depends_on"].isString())
            return error("invalid_params","Expected job_id and depends_on strings");
        if (!controller.setDependency(id,params["depends_on"].toString()))
            return error("invalid_job_state","Expected a waiting job and an earlier viable dependency");
        return result(jobInfo(id));
    }
    if (method=="job.priority") {
        if (!allowControl) return error("permission_denied","Job control permission required");
        const auto id=params.value("job_id").toString();
        const int priority=params.value("priority").toInt(2);
        if (params.size()!=2 || id.isEmpty() || priority < -1 || priority > 1)
            return error("invalid_params","Expected job_id and integer priority -1, 0 or 1");
        if (!jobs.contains(id)) return error("job_not_found","Job not found in this session");
        if (!controller.setPriority(id,priority))
            return error("invalid_job_state","Only waiting jobs can change priority");
        return result(jobInfo(id));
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
            if (!controller.cancelById(id)) return error("invalid_job_state","Only waiting or running jobs can be cancelled");
            return result(jobInfo(id));
        }
        if (controller.waitingCount()>=32) return error("queue_full","External generation limit is 32 waiting jobs");
        const auto retry=controller.retryJob(id,false);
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
        if (controller.waitingCount()>=32) return error("queue_full","External generation limit is 32 waiting jobs");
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

void Workspace::retrySelectedJob()
{
    const auto *name=queueTable->item(queueTable->currentRow(),0);
    if (name) controller.retryJob(name->data(Qt::UserRole).toString(),true);
}

void Workspace::removeSelectedJob()
{
    const auto *name=queueTable->item(queueTable->currentRow(),0);
    const auto *state=queueTable->item(queueTable->currentRow(),1);
    if (name && state && state->data(Qt::UserRole).toString()=="Waiting")
        controller.cancelById(name->data(Qt::UserRole).toString());
}

void Workspace::cancelJob()
{
    if (controller.currentRequest().isEmpty()) return;
    const auto id=controller.currentRequest().value("id").toString();
    if (QMessageBox::question(this,windowTitle(),trKey("Cancel active inference?"))!=QMessageBox::Yes) return;
    // A nested dialog event loop may have completed the original job.
    if (controller.currentRequest().value("id").toString()==id) controller.cancelById(id);
}

namespace {
constexpr int maxBundleBytes=1024*1024;
constexpr int maxBundleJobs=32;

// Only portable new-music projects. Paths, runtime configuration, output
// directories and executable choices must come from this session.
bool portableProject(const QJsonObject &project,const QJsonArray &schema)
{
    if (project.size()!=schema.size()+5 || project["task_type"]!="text2music" ||
        !project["title"].isString() || !project["caption"].isString() ||
        !project["lyrics"].isString() || !project["instrumental"].isBool() ||
        !QStringList{"idea","manual","advanced"}.contains(project["input_mode"].toString())) return false;
    for (const auto &entry : schema) {
        const auto spec=entry.toObject();
        const auto key=spec["key"].toString();
        const auto kind=spec["kind"].toString();
        const auto value=project.value(key);
        const auto options=spec["options"].toArray();
        if (key=="model") {
            const auto model=modelDefaults(value.toString());
            if (!model.known || model.family!="DiT") return false;
        } else if (kind=="bool") {
            if (!value.isBool()) return false;
        } else if (kind=="text") {
            if (!value.isString()) return false;
        } else if (kind=="combo") {
            bool found=false;
            for (const auto &choice : options)
                if ((choice.isArray() ? choice.toArray().at(1) : choice)==value) found=true;
            if (!found) return false;
        } else if (kind=="int" || kind=="float") {
            const double x=value.toDouble();
            if (!value.isDouble() || x<options.at(0).toDouble() || x>options.at(1).toDouble() ||
                (kind=="int" && x!=std::floor(x))) return false;
        } else return false;
    }
    return true;
}

// Explicit exports are all-or-nothing. Recovery records the self-contained
// subset, never a child whose unfinished prerequisite cannot be restored.
// An empty value means remove the snapshot. A missing value means retain it.
std::optional<QByteArray> queueBundle(const GenerationController &controller,
                                      const QJsonArray &schema,bool recovery)
{
    QJsonArray items;
    QSet<QString> included;
    const auto &records=controller.records();
    for (const auto &id : controller.order()) {
        const auto &record=records.value(id);
        if (record.state!="Waiting" && !(recovery && record.state=="Running")) continue;
        const auto &job=record.request;
        auto snapshot=job["project"].toObject();
        const bool linked=!record.dependency.isEmpty() &&
            records.value(record.dependency).state!="Completed";
        if (job["op"]!="generate" || job["editPreview"].toBool() ||
            snapshot["task_type"]!="text2music" || !snapshot["source"].toString().isEmpty() ||
            !snapshot["reference"].toString().isEmpty() ||
            (linked && !included.contains(record.dependency))) {
            if (recovery) continue;
            return std::nullopt;
        }
        snapshot.remove("source");
        snapshot.remove("reference");
        if (snapshot["model"].toString().isEmpty()) snapshot["model"]=job["engine"].toObject()["config"];
        if (items.size()>=maxBundleJobs || !portableProject(snapshot,schema)) return std::nullopt;
        QJsonObject item{{"id",id},{"priority",record.priority},{"project",snapshot}};
        if (linked) item["depends_on"]=record.dependency;
        items.append(item);
        included.insert(id);
    }
    if (items.isEmpty()) return QByteArray{};
    const auto bytes=QJsonDocument(QJsonObject{{"version",1},{"jobs",items}}).toJson(QJsonDocument::Compact);
    if (bytes.size()>maxBundleBytes) return std::nullopt;
    return bytes;
}
}

QByteArray Workspace::waitingJobsJson(bool includeRunning) const
{
    return queueBundle(controller,schema,includeRunning).value_or(QByteArray{});
}

bool Workspace::importJobsJson(const QByteArray &bytes)
{
    if (bytes.size()>maxBundleBytes || controller.isClosing()) return false;
    const auto bundle=QJsonDocument::fromJson(bytes).object();
    const auto items=bundle["jobs"].toArray();
    if (bundle.size()!=2 || bundle["version"]!=1 || items.isEmpty() ||
        items.size()+controller.waitingCount()>maxBundleJobs) return false;
    const auto engine=engineSettings();
    const auto output=outputDirectory();
    QHash<QUuid,QString> ids;
    struct PreparedJob { QJsonObject job; int priority; QString dependency; };
    QList<PreparedJob> prepared;
    for (const auto &entry : items) {
        const auto item=entry.toObject();
        const QUuid id(item["id"].toString());
        const int priority=item["priority"].toInt(2);
        const auto snapshot=item["project"].toObject();
        const bool linked=item.contains("depends_on");
        const auto dependency=ids.value(QUuid(item["depends_on"].toString()));
        if ((linked && dependency.isEmpty()) || item.size()!=(linked ? 4 : 3) || id.isNull() || ids.contains(id) || priority < -1 || priority > 1 ||
            !portableProject(snapshot,schema)) return false;
        const auto job=generationRequest(snapshot,schema,engine,output,nullptr);
        if (job.isEmpty()) return false;
        ids.insert(id,job["id"].toString());
        prepared.append(PreparedJob{job,priority,dependency});
    }
    QScopedValueRollback guard(importingJobs,true);
    controller.setQueuePaused(true);
    for (const auto &[job,priority,dependency] : prepared) {
        const auto id=job["id"].toString();
        if (!controller.enqueue(job) || !controller.setPriority(id,priority) ||
            (!dependency.isEmpty() && !controller.setDependency(id,dependency))) return false;
    }
    if (recoveryLock && !saveQueueRecovery())
        statusBar()->showMessage(trKey("Queue recovery could not save all jobs."),10000);
    return true;
}

bool Workspace::startQueueRecovery(const QString &path)
{
    const QFileInfo file(path);
    if (recoveryLock || path.isEmpty() || file.isSymLink() || !QDir().mkpath(file.absolutePath())) return false;
    auto lock=std::make_unique<QLockFile>(path+".lock");
    lock->setStaleLockTime(0);
    if (!lock->tryLock() || QFileInfo(path).isSymLink()) return false;
    const bool restoring=QFileInfo::exists(path);
    if (restoring) {
        QFile input(path);
        if (controller.busy() || !QFileInfo(path).isFile() || !input.open(QIODevice::ReadOnly) ||
            !importJobsJson(input.read(maxBundleBytes+1))) return false;
        // Keep the complete previous checkpoint until the next queue change.
        queueDock->show();
        queueDock->raise();
    }
    recoveryPath=path;
    recoveryLock=std::move(lock);
    if (restoring || saveQueueRecovery()) return true;
    stopQueueRecovery();
    return false;
}

void Workspace::stopQueueRecovery()
{
    recoveryLock.reset();
    recoveryPath.clear();
}

bool Workspace::saveQueueRecovery() const
{
    if (QFileInfo(recoveryPath).isSymLink()) return false;
    const auto snapshot=queueBundle(controller,schema,true);
    if (!snapshot) return false;
    const auto &bytes=*snapshot;
    if (bytes.isEmpty()) return !QFileInfo::exists(recoveryPath) || QFile::remove(recoveryPath);
    QSaveFile output(recoveryPath);
    return output.open(QIODevice::WriteOnly) &&
           output.setPermissions(QFile::ReadOwner|QFile::WriteOwner) &&
           output.write(bytes)==bytes.size() && output.commit();
}

void Workspace::transferJobs(bool importing)
{
    const auto label=trKey(importing ? "Import waiting jobs" : "Export waiting jobs");
    if (importing) {
        const auto path=QFileDialog::getOpenFileName(this,label,{},"JSON (*.json)");
        if (path.isEmpty()) return;
        QFile input(path);
        if (!QFileInfo(input).isFile() || !input.open(QIODevice::ReadOnly) ||
            !importJobsJson(input.read(maxBundleBytes+1))) {
            QMessageBox::warning(this,label,trKey("Invalid or oversized job file."));
            return;
        }
        queueDock->show();
        queueDock->raise();
        statusBar()->showMessage(trKey("Jobs imported. Review the queue before resuming."),6000);
        return;
    }
    const auto bytes=waitingJobsJson();
    if (bytes.isEmpty()) {
        QMessageBox::warning(this,label,trKey("Export requires 1–32 waiting new music jobs without audio inputs."));
        return;
    }
    if (QMessageBox::question(this,label,trKey("Include private prompts and lyrics in this JSON file?"),
                              QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
    auto path=QFileDialog::getSaveFileName(this,label,{},"JSON (*.json)");
    if (path.isEmpty()) return;
    if (!path.endsWith(".json",Qt::CaseInsensitive)) path+=".json";
    QSaveFile output(path);
    if (QFileInfo(path).isSymLink() || QFileInfo::exists(path) ||
        !output.open(QIODevice::WriteOnly) || !output.setPermissions(QFile::ReadOwner|QFile::WriteOwner) ||
        output.write(bytes)!=bytes.size() || !output.commit())
        QMessageBox::warning(this,label,trKey("Could not save file."));
}
