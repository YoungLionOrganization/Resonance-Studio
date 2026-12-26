#pragma once
#include "generation_request.h"
#include <QHash>
#include <QJsonArray>
#include <QJsonObject>
#include <QProcess>
#include <QQueue>
#include <functional>

// One session, one priority queue with FIFO ties and at most one in-flight generation request.
class GenerationController final : public QObject {
    Q_OBJECT
public:
    using ResolveWorker = std::function<WorkerLaunch(const QJsonObject &)>;
    GenerationController(ResolveWorker resolve, std::function<QString(const QString &)> translate);
    ~GenerationController() override;

    struct JobRecord {
        QJsonObject request;
        QString state="Waiting";
        QString message;
        int progress=0;
        int priority=0;
        QString dependency;
        QJsonArray outputs;
        QString diagnosticsPath;
    };
    const QHash<QString,JobRecord> &records() const { return jobs; }
    const QStringList &order() const { return jobOrder; }
    const QJsonObject &currentRequest() const { return active; }
    qsizetype waitingCount() const { return pending.size(); }
    bool busy() const { return !active.isEmpty() || !pending.isEmpty(); }
    bool isPaused() const { return paused; }
    bool isClosing() const { return closing; }
    bool isReady() const { return !closing && workerReady && !workerStopping; }
    bool workerRunning() const { return worker->state()!=QProcess::NotRunning; }
    bool setupRunning() const { return modelSetupRunning; }
    void setSetupRunning(bool running) { modelSetupRunning=running; }

    bool enqueue(QJsonObject job);
    void setQueuePaused(bool value);
    void startNext();
    void updateMemory(qint64 totalMiB, qint64 availableMiB, int freeVramMiB, int totalVramMiB=-1);
    QString retryJob(const QString &id, bool resume);
    bool setDependency(const QString &id, const QString &parent);
    bool setPriority(const QString &id, int priority);
    bool cancelById(const QString &id);
    void releaseIdleWorker();
    void abortActive(const QString &message);
    void shutdown();

signals:
    void jobAdded(QJsonObject request);
    void stateChanged(int row, QString state, QString message);
    void queueChanged();
    void progressChanged(int value);
    void statusMessage(QString message);
    void logMessage(QString message);
    void previewReady(QString id, QJsonObject meta);
    void audioReady(QJsonObject audio);
    void jobFinished(QString state, QString message);

private:
#ifdef RESONANCE_CLI_SMOKE
    friend struct ControllerFixture;
#endif
    void setupWorker();
    void stopWorker();
    void sendActive();
    void readWorker();
    void readWorkerDiagnostics();
    void rejectWorkerResponse();
    void workerEvent(quint64 epoch, const QJsonObject &event);
    void setJobState(const QString &id, const QString &state, const QString &message={});
    void finishJob(const QString &state, const QString &message={});
    void saveJobDiagnostics(const QString &state);

    bool fitsMemory(const QJsonObject &job) const;
    qint64 ramTotal=-1, ramAvailable=-1;
    int vramFree=-1, vramTotal=-1;
    ResolveWorker resolveWorker;
    std::function<QString(const QString &)> trKey;
    QHash<QString,JobRecord> jobs;
    QStringList jobOrder;
    QQueue<QJsonObject> pending;
    QJsonObject active;
    QJsonArray activeTelemetry;
    QProcess *worker{};
    QByteArray workerBuffer;
    qsizetype workerDiagnosticBytes = 0, telemetryBytes = 0;
    bool telemetryLimited = false;
    bool workerReady = false, workerStopping = false, paused = false, closing = false;
    bool finishingJob = false, modelSetupRunning = false;
    quint64 workerEpoch = 0;
};
