#include "../src/workspace.h"
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QPlainTextEdit>
#include <QTemporaryDir>
#include <QProgressBar>
#include <QStatusBar>

bool Workspace::workerSmokeTest(const QString &python)
{
    QTemporaryDir root;
    if (!root.isValid() || !QDir(root.path()).mkdir("acestep")) return false;
    const QJsonObject engine{{"repo",root.path()},{"env",python}};
    const auto run = [&](const QString &id) {
        const QJsonObject request{{"id",id},{"op","generate"},{"engine",engine},{"output",root.path()}};
        jobs[id].request=request;
        pending.enqueue(request);
        setQueuePaused(false);
    };
    run("warm");
    while (!active.isEmpty()) {
        if (!worker->waitForReadyRead(5000)) return false;
    }
    if (jobs["warm"].message!="first done") return false;
    const auto warmEpoch=workerEpoch;
    run("next");
    if (!worker->waitForFinished(10000) || workerEpoch!=warmEpoch ||
        jobs["next"].state!="Completed" || !jobs["next"].diagnosticsPath.isEmpty() ||
        engineLog->toPlainText().contains("stale-") || !engineLog->toPlainText().contains("current")) {
        qWarning() << "Late event affected warm worker" << jobs["next"].message;
        return false;
    }
    for (const QString id : {"untagged","json","utf8","shape","progress","payload","partial","oversized","unterminated","recover"}) {
        engineLog->clear();
        run(id);
        if (!worker->waitForFinished(10000)) {
            qWarning() << "Worker fixture timeout" << id << worker->errorString();
            return false;
        }
        const auto &record=jobs[id];
        const auto log=engineLog->toPlainText();
        const bool success=id=="recover";
        if (success) {
            QFile diagnostics(record.diagnosticsPath);
            if (!diagnostics.open(QIODevice::ReadOnly) || diagnostics.size()>4096) return false;
            const auto report=QJsonDocument::fromJson(diagnostics.readAll()).object();
            if (!report.value("event_limit_reached").toBool() ||
                report.value("events").toArray().size()!=1 || log.count('z')>4096) return false;
        }
        if (!active.isEmpty() || workerStopping || !workerBuffer.isEmpty() ||
            log.contains("bad-private-text") || log.contains("discarded-tail") ||
            (success ? (record.state!="Completed" || record.outputs.size()!=1 ||
                        !log.contains("ok") || log.count('x')!=65536)
                     : (record.state!="Failed" || !paused || !record.outputs.isEmpty() ||
                        record.message!=trKey("Invalid or incomplete worker response.")))) {
            qWarning() << "Worker fixture failed" << id << record.state << record.message << log.size();
            return false;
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
        workerEvent(workerEpoch, {{"event","error"},{"request_id","reenter"},{"message","nested"}});
        run("replacement");
        replaced=true;
    });
    run("reenter");
    const bool finished=worker->waitForFinished(10000);
    disconnect(nested);
    disconnect(watch);
    if (!finished || !replaced || staleProgress || jobs["reenter"].message!="nested" ||
        jobs["replacement"].state!="Completed") return false;

    run("shutdown");
    while (!workerReady) {
        if (!worker->waitForReadyRead(5000)) return false;
    }
    const QJsonObject late{{"event","error"},{"request_id","shutdown"},{"message","late"}};
    if (workerEpoch==warmEpoch) return false;
    workerEvent(warmEpoch, late);
    if (active.value("id")!="shutdown" || paused) return false;
    closing=true;
    workerEvent(workerEpoch, late);
    worker->kill();
    if (!worker->waitForFinished(5000) || paused || jobs["shutdown"].state!="Running" ||
        active.value("id")!="shutdown") return false;
    return true;
}
