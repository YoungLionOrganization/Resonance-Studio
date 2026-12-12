#include "../src/workspace.h"
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QPlainTextEdit>
#include <QTemporaryDir>

bool Workspace::workerSmokeTest(const QString &python)
{
    QTemporaryDir root;
    if (!root.isValid() || !QDir(root.path()).mkdir("acestep")) return false;
    const QJsonObject engine{{"repo",root.path()},{"env",python}};
    for (const QString id : {"json","utf8","shape","progress","payload","partial","oversized","unterminated","recover"}) {
        engineLog->clear();
        const QJsonObject request{{"id",id},{"op","generate"},{"engine",engine},{"output",root.path()}};
        jobs[id].request=request;
        pending.enqueue(request);
        setQueuePaused(false);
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
    return true;
}
