#pragma once

#include <QMainWindow>
#include <QJsonObject>
#include <QJsonArray>
#include <QSettings>
#include <QLockFile>
#include <QHash>
#include "generation_controller.h"
#include <QPair>
#include <QDateTime>
#include "hardware_monitor.h"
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
    void connectGeneration();
    void chooseEngineSettings();
    void showGeneralSettings();
    void applyGeneralSettings();
    QString outputDirectory() const;
    static QStringList analysisModels();
    QJsonObject engineSettings() const;
    void enqueue();
    QString enqueueSnapshot(const QJsonObject &snapshot,QString *error);
    QByteArray waitingJobsJson(bool includeRunning=false) const;
    bool startQueueRecovery(const QString &path);
    void stopQueueRecovery();
    bool saveQueueRecovery() const;
    std::unique_ptr<QLockFile> recoveryLock;
    QString recoveryPath;
    bool importingJobs=false;
    bool importJobsJson(const QByteArray &bytes);
    void transferJobs(bool importing);
    void appendJobRow(const QJsonObject &job);
    void cancelJob();
    void retrySelectedJob();
    void removeSelectedJob();
    void showSource();
    void updateQueueActions();
    void appendAudio(const QJsonObject &audio);
    void setupLibrary();
    void editSelection();
    void refreshLibrary(int page=-1);
    int selectedLibraryIndex() const;
    void filterLibrary();
    void importHistory();
    QJsonObject selectedAudio(bool details=false) const;
    void playSelected();
    void restoreSelected();
    void exportSelected();
    void editSong();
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
    QPushButton *historyBack{}, *historyForward{};
    QLabel *historyPosition{};
    int historyPage=0;
    std::unique_ptr<AudioLibrary> audioLibrary;
    AudioPlayer *audioPlayer{};
    HardwareMonitor *hardwareMonitor{};
    HardwareSample latestHardware;
    QDateTime latestHardwareAt;
    QLabel *summaryLabel{}, *hardwareLabel{};
    QComboBox *inputMode{}, *jobPriority{}, *jobDependency{};
    QTabWidget *advancedTabs{};
    int pressureSamples = 0, idlePressureSamples = 0;
    qint64 idleSinceMs = 0;
    bool idleAdaptive = false;
    QPlainTextEdit *engineLog{};
    QProgressBar *progress{};
    QAction *cancelAction{}, *resumeAction{};
    QPushButton *retryButton{}, *removeButton{}, *pauseButton{};
    GenerationController controller{generationWorker, [this](const QString &key) { return trKey(key); }};
    QHash<QString,QPair<QByteArray,QString>> generationKeys;
    QDockWidget *libraryDock{}, *queueDock{}, *trackDock{}, *advancedDock{}, *logDock{};
};
