#include "controller_fixture.h"
#include "../src/workspace.h"
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QPlainTextEdit>
#include <QTemporaryDir>
#include <QProgressBar>
#include <QStatusBar>

bool Workspace::workerSmokeTest(const QString &python)
{
    if (QCoreApplication::arguments().contains("--headless") && isVisible()) return false;
    ControllerFixture fixture{controller};
    const auto &jobs=controller.records();
    const auto &active=controller.currentRequest();
    if (QCoreApplication::arguments().contains("--compare-worker")) {
        QFile input("comparison.json");
        if (!input.open(QIODevice::ReadOnly)) return false;
        const auto spec=QJsonDocument::fromJson(input.readAll()).object();
        auto engine=spec.value("engine").toObject();
        engine.insert("env",python);
        const auto project=spec.value("project").toObject();
        QJsonArray schema;
        for (const auto &key : project.keys())
            if (key!="caption") schema.append(QJsonObject{{"key",key}});
        QString error;
        const auto request=generationRequest(project,schema,engine,QDir::current().filePath("studio"),&error);
        QJsonArray audio;
        QObject scope;
        connect(&controller,&GenerationController::audioReady,&scope,
                [&](const QJsonObject &item){ audio.append(item); });
        if (!controller.enqueue(request)) { qWarning() << error; return false; }
        while (!active.isEmpty()) {
            if (!fixture.process()->waitForReadyRead(30000)) return false;
        }
        const auto job=jobs.value(request.value("id").toString());
        if (job.state!="Completed" || audio.size()!=1 || job.outputs.size()!=1 ||
            QFileInfo(job.outputs.first().toObject().value("path").toString())!=
                QFileInfo(audio.first().toObject().value("path").toString())) {
            qWarning() << job.message << engineLog->toPlainText();
            return false;
        }
        QFile report("studio.json");
        const auto bytes=QJsonDocument(QJsonObject{{"request",job.request},{"result",audio}}).toJson();
        return report.open(QIODevice::WriteOnly|QIODevice::NewOnly) && report.write(bytes)==bytes.size();
    }
    QTemporaryDir root;
    if (!root.isValid() || !QDir(root.path()).mkdir("acestep")) return false;
    const QJsonObject engine{{"repo",root.path()},{"env",python}};
    const auto run = [&](const QString &id) {
        const QJsonObject request{{"id",id},{"op","generate"},{"engine",engine},{"output",root.path()}};
        controller.enqueue(request);
        controller.setQueuePaused(false);
    };
    // Override the fixture's first frame before it has received any job.
    QFile handshake(root.filePath("handshake.json"));
    const auto incompatible=trKey("Incompatible worker protocol. Reinstall matching application and backend.");
    int attempt=0;
    for (const QByteArray frame : {
             R"({"event":"ready","protocol_version":2})",
             R"({"event":"ready","protocol_version":"1"})",
             R"({"event":"ready","protocol_version":1,"request_id":"old"})",
             R"({"event":"ready","protocol_version":1,"capabilities":[]})",
             R"({"event":"ready","protocol_version":1,"capabilities":{"generate":true,"request_id":false}})",
             R"({"event":"ready","protocol_version":1,"capabilities":{"generate":true,"request_id":true,"extra":"yes"}})"}) {
        if (!handshake.open(QIODevice::WriteOnly) || handshake.write(frame)!=frame.size()) return false;
        handshake.close();
        const auto id=QStringLiteral("incompatible-%1").arg(++attempt);
        run(id);
        if (!fixture.process()->waitForFinished(5000) || !controller.isPaused() ||
            jobs[id].state!="Failed" || jobs[id].message!=incompatible || !jobs[id].outputs.isEmpty()) {
            qWarning() << "Unexpected handshake outcome" << id << jobs[id].message;
            return false;
        }
    }
    if (!handshake.open(QIODevice::WriteOnly)) return false;
    handshake.write(R"({"event":"ready","protocol_version":1,"capabilities":{"generate":true,"request_id":true}})");
    handshake.close();
    run("warm");
    while (!active.isEmpty()) {
        if (!fixture.process()->waitForReadyRead(5000)) return false;
    }
    if (jobs["warm"].message!="first done") return false;
    const auto warmEpoch=fixture.epoch();
    run("next");
    if (!fixture.process()->waitForFinished(10000) || fixture.epoch()!=warmEpoch ||
        jobs["next"].state!="Completed" || !jobs["next"].diagnosticsPath.isEmpty() ||
        engineLog->toPlainText().contains("stale-") || !engineLog->toPlainText().contains("current")) {
        qWarning() << "Late event affected warm worker" << jobs["next"].message;
        return false;
    }
    if (!handshake.remove()) return false;
    for (const QString id : {"untagged","json","utf8","shape","progress","payload","partial","oversized","unterminated","recover"}) {
        engineLog->clear();
        run(id);
        if (!fixture.process()->waitForFinished(10000)) {
            qWarning() << "Worker fixture timeout" << id << fixture.process()->errorString();
            return false;
        }
        const auto record=jobs.value(id);
        const auto log=engineLog->toPlainText();
        const bool success=id=="recover";
        if (success) {
            QFile diagnostics(record.diagnosticsPath);
            if (!diagnostics.open(QIODevice::ReadOnly) || diagnostics.size()>4096) return false;
            const auto report=QJsonDocument::fromJson(diagnostics.readAll()).object();
            if (!report.value("event_limit_reached").toBool() ||
                report.value("events").toArray().size()!=1 || log.count('z')>4096) return false;
        }
        if (!active.isEmpty() || !fixture.drained() ||
            log.contains("bad-private-text") || log.contains("discarded-tail") ||
            (success ? (record.state!="Completed" || record.outputs.size()!=1 ||
                        !log.contains("ok") || log.count('x')!=65536)
                     : (record.state!="Failed" || !controller.isPaused() || !record.outputs.isEmpty() ||
                        record.message!=trKey("Invalid or incomplete worker response.")))) {
            qWarning() << "Worker fixture failed" << id << record.state << record.message << log.size();
            return false;
        }
    }
    for (const QString stage : {"loading","generation"}) {
        for (const QString action : {"cancel","crash","eof"}) {
            const auto id="interrupt-"+stage+"-"+action;
            const auto next="after-"+stage+"-"+action;
            bool interrupted=false;
            const auto during=connect(statusBar(), &QStatusBar::messageChanged, this, [&](const QString &message) {
                if (message!=id) return;
                interrupted=true;
                if (action=="cancel") interrupted=controller.cancelById(id);
                if (action=="crash") fixture.process()->kill();
            });
            run(id);
            const auto epoch=fixture.epoch();
            const bool stopped=fixture.process()->waitForFinished(5000);
            disconnect(during);
            const auto record=jobs.value(id);
            const bool cancelled=action=="cancel";
            if (!interrupted || !stopped || !active.isEmpty() || !controller.isPaused() ||
                !fixture.drained() || !record.outputs.isEmpty() ||
                record.progress!=(stage=="generation" ? 50 : 0) ||
                record.state!=(cancelled ? "Cancelled" : "Failed") ||
                (!cancelled && record.message!=trKey("Worker exited unexpectedly."))) {
                qWarning() << "Interruption failed" << id << record.state << record.message;
                return false;
            }
            bool restarted=false;
            const auto after=connect(statusBar(), &QStatusBar::messageChanged, this, [&](const QString &message) {
                if (message!=next) return;
                restarted=fixture.epoch()!=epoch;
                fixture.inject(epoch, {{"event","result"},{"request_id",next},{"data",QJsonArray{}}});
            });
            run(next);
            const bool recovered=fixture.process()->waitForFinished(5000);
            disconnect(after);
            if (!restarted || !recovered || jobs[next].state!="Completed" || jobs[next].outputs.size()!=1 ||
                !jobs[id].outputs.isEmpty() || jobs[id].state!=record.state) {
                qWarning() << "Recovery failed" << next << jobs[next].state;
                return false;
            }
        }
    }

    // Complete the first job from inside the progress signal, then start its
    // replacement before the original workerEvent call has returned.
    bool replaced=false, staleProgress=false;
    const auto watch=connect(statusBar(), &QStatusBar::messageChanged, this, [&](const QString &message) {
        if (message=="stale-progress") staleProgress=true;
    });
    const auto nested=connect(progress, &QProgressBar::valueChanged, this, [&](int value) {
        if (value!=41) return;
        fixture.inject(fixture.epoch(), {{"event","error"},{"request_id","reenter"},{"message","nested"}});
        run("replacement");
        replaced=true;
    });
    run("reenter");
    const bool finished=fixture.process()->waitForFinished(10000);
    disconnect(nested);
    disconnect(watch);
    if (!finished || !replaced || staleProgress || jobs["reenter"].message!="nested" ||
        jobs["replacement"].state!="Completed") return false;

    run("shutdown");
    while (!controller.isReady()) {
        if (!fixture.process()->waitForReadyRead(5000)) return false;
    }
    const QJsonObject late{{"event","error"},{"request_id","shutdown"},{"message","late"}};
    if (fixture.epoch()==warmEpoch) return false;
    fixture.inject(warmEpoch, late);
    if (active.value("id")!="shutdown" || controller.isPaused()) return false;
    controller.shutdown();
    fixture.inject(fixture.epoch(), late);
    if (controller.workerRunning() || controller.isPaused() || jobs["shutdown"].state!="Running" ||
        active.value("id")!="shutdown") return false;
    return true;
}
