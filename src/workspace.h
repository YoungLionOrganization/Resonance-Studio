#pragma once

#include <QMainWindow>
#include <QJsonObject>
#include <QJsonArray>
#include <QSettings>
#include <QHash>
#include <QQueue>
#include <QPair>
#include <QDateTime>
#include "hardware_monitor.h"
#include <QProcess>
#include <memory>
#include <functional>
#include <vector>

class QDockWidget;
class QLineEdit;
class QPlainTextEdit;
class QCheckBox;
class QCloseEvent;
class QMenu;
class QAction;
class QTableWidget;
class QProgressBar;
class AudioLibrary;
class AudioPlayer;
class HardwareMonitor;
class QLabel;
class QComboBox;
class QTabWidget;
class QPushButton;

class Workspace final : public QMainWindow {
public:
    Workspace();
    ~Workspace() override;
    bool smokeTest();
    void offerRuntimeSetup();
#ifdef RESONANCE_CLI_SMOKE
    bool workerSmokeTest(const QString &python);
    static bool prepareCliSmoke(const QString &directory);
    bool cliSmokeTest(const QString &cli,const QString &directory,bool allowGenerate,bool allowControl,bool allowResults);
    static bool cliSmokeNoSession(const QString &cli,const QString &directory);
#endif
    QJsonObject sessionCommand(const QString &method,const QJsonObject &params,bool allowGenerate,bool allowControl=false,bool allowResults=false);

protected:
    void closeEvent(QCloseEvent *event) override;

private:
    QString trKey(const QString &key) const;
    void bind(const QString &key, std::function<void(const QString &)> setter);
    void setLanguage(const QString &code);
    void setTheme(const QString &mode);
    QAction *action(const QString &key, std::function<void()> callback);
    QMenu *menu(const QString &key);
    QDockWidget *dock(const QString &key, const QString &id, QWidget *body, Qt::DockWidgetArea area);
    QWidget *parameterPage(const QString &group);
    void refreshModels();
    void showModelManager();
    void showRuntimeSetup();
    void applyModelDefaults();
    void updateModelTooltip();
    void chooseRepository();
    void setupEditor();
    void updateSummary();
    void setupHardwareMonitor();
    void applyProfile(const QString &id);
    void setupWorker();
    void chooseEngineSettings();
    void showGeneralSettings();
    void applyGeneralSettings();
    QString outputDirectory() const;
    QJsonObject engineSettings() const;
    void enqueue();
    QString enqueueSnapshot(const QJsonObject &snapshot,QString *error);
    void appendJob(QJsonObject job);
    void setJobState(const QString &id,const QString &state,const QString &message={});
    QString retryJob(const QString &id,bool resume);
    bool cancelById(const QString &id);
    void setQueuePaused(bool value);
    void startNext();
    void readWorker();
    void readWorkerDiagnostics();
    void rejectWorkerResponse();
    void workerEvent(quint64 epoch, const QJsonObject &event);
    void finishJob(const QString &state, const QString &message = {});
    void cancelJob();
    void retrySelectedJob();
    void removeSelectedJob();
    void showSource();
    void stopWorker();
    void updateQueueActions();
    void appendAudio(const QJsonObject &audio);
    void setupLibrary();
    void refreshLibrary();
    void filterLibrary();
    void importHistory();
    QJsonObject selectedAudio() const;
    void playSelected();
    void restoreSelected();
    void exportSelected();
    void writeLog(const QString &message);
    void setupDocks();
    void setupMenus();
    void resetLayout();
    void newProject();
    void openProject();
    void saveProject();
    QJsonObject project() const;
    void applyProject(const QJsonObject &value);

    QSettings settings;
    QJsonObject dictionary;
    QJsonArray schema;
    QHash<QString, QWidget *> fields;
    std::vector<std::pair<QString, std::function<void(const QString &)>>> bindings;
    QString languageCode;
    QLineEdit *title{};
    QPlainTextEdit *caption{}, *lyrics{};
    QCheckBox *instrumental{};
    QLineEdit *sourceAudio{}, *referenceAudio{};
    QTableWidget *queueTable{}, *libraryTable{};
    QLineEdit *librarySearch{};
    std::unique_ptr<AudioLibrary> audioLibrary;
    AudioPlayer *audioPlayer{};
    HardwareMonitor *hardwareMonitor{};
    HardwareSample latestHardware;
    QDateTime latestHardwareAt;
    QLabel *summaryLabel{}, *hardwareLabel{};
    QComboBox *inputMode{};
    QTabWidget *advancedTabs{};
    int pressureSamples = 0, idlePressureSamples = 0;
    qint64 idleSinceMs = 0;
    bool idleAdaptive = false;
    bool modelSetupRunning = false;
    QPlainTextEdit *engineLog{};
    QProgressBar *progress{};
    QAction *cancelAction{}, *resumeAction{};
    QPushButton *retryButton{}, *removeButton{};
    QProcess *worker{};
    struct JobRecord {
        QJsonObject request;
        QString state="Waiting";
        QString message;
        int progress=0;
        QJsonArray outputs;
        QString diagnosticsPath;
    };
    QHash<QString,JobRecord> jobs;
    QStringList jobOrder;
    QHash<QString,QPair<QByteArray,QString>> generationKeys;
    QQueue<QJsonObject> pending;
    QJsonObject active;
    QJsonArray activeTelemetry;
    void saveJobDiagnostics(const QString &state);
    QByteArray workerBuffer;
    qsizetype workerDiagnosticBytes = 0, telemetryBytes = 0;
    bool telemetryLimited = false;
    QString workerRepo, workerPython;
    bool workerReady = false, workerStopping = false, paused = false, closing = false;
    bool finishingJob = false;
    quint64 workerEpoch = 0;
    QDockWidget *libraryDock{}, *queueDock{}, *trackDock{}, *advancedDock{}, *logDock{};
};
