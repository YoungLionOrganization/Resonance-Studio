#include "workspace.h"
#include "runtime_paths.h"
#include "combo_popup.h"
#include <QtWidgets>
#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QStandardPaths>
#include <QUuid>
#include <QProcessEnvironment>
#include <QJsonDocument>
#include <QTemporaryDir>
#include <QFile>
#ifdef Q_OS_UNIX
#include <signal.h>
#include <unistd.h>
#endif

void Workspace::offerRuntimeSetup()
{
    const auto seed=bundledRuntimePath(QCoreApplication::applicationDirPath(),"ace-source");
    if (seed.isEmpty() || settings.value("runtime-setup-offered",false).toBool()) return;
    const auto engine=engineSettings();
    if (!pythonInterpreter(engine.value("env").toString()).isEmpty() &&
        QFileInfo(QDir(engine.value("repo").toString()).filePath("acestep")).isDir()) return;
    settings.setValue("runtime-setup-offered",true);
    showRuntimeSetup();
}

void Workspace::showRuntimeSetup()
{
    if (modelSetupRunning || !active.isEmpty() || !pending.isEmpty()) {
        QMessageBox::warning(this,windowTitle(),trKey("Finish queued jobs before downloading models."));
        return;
    }
    const auto engine=engineSettings();
    const auto appDir=QCoreApplication::applicationDirPath();
    const auto repo=engine.value("repo").toString();
    const auto seed=bundledRuntimePath(appDir,"ace-source");
    const auto source=QFileInfo(QDir(repo).filePath("acestep")).isDir()?repo:seed;
    const auto workerPath=workerScript(appDir,qEnvironmentVariable("RESONANCE_WORKER_DIR"));
    const auto script=workerPath.isEmpty()?QString{}:QDir(QFileInfo(workerPath).absolutePath()).filePath("runtime_setup.py");
    const auto requirements=bundledRuntimePath(appDir,"requirements-inference.in");
    QDialog dialog(this);
    dialog.setWindowTitle(trKey("Runtime setup"));
    dialog.resize(760,520);
    auto *layout=new QVBoxLayout(&dialog);
    auto *info=new QLabel(trKey("Reuse a compatible Python environment. Check first; install dependencies only into a new private environment if needed."));
    info->setWordWrap(true);layout->addWidget(info);
    auto *python=new StudioComboBox(&dialog);
    python->setEditable(true);
    const auto configured=engine.value("env").toString();
    python->addItems(discoverPythonInterpreters(configured));
    // Keep a missing saved choice visible until the user selects a replacement.
    if (settings.contains("ace-env") && pythonInterpreter(configured).isEmpty())
        python->setEditText(configured);
    auto *browse=new QPushButton(trKey("Browse"),&dialog);
    auto *refresh=new QPushButton(trKey("Refresh"),&dialog);
    auto *row=new QHBoxLayout;
    row->addWidget(python,1);row->addWidget(browse);row->addWidget(refresh);layout->addLayout(row);
    auto *variant=new StudioComboBox(&dialog);
    variant->addItem(trKey("Existing runtime (check only)"),"existing");
    variant->addItem("CPU","cpu");
#ifndef Q_OS_MACOS
    variant->addItem("NVIDIA CUDA 12.8","cu128");
#endif
    layout->addWidget(variant);
    auto *hardwareHint=new QLabel(&dialog);
    hardwareHint->setWordWrap(true);
    layout->addWidget(hardwareHint);
    const auto updateHardwareHint=[&]{
        if (latestHardware.gpuName.isEmpty()) {
            hardwareHint->setText(trKey("NVIDIA GPU not detected yet. Check an existing runtime first; CPU is an alternative."));
            return;
        }
#ifdef Q_OS_WIN
        constexpr bool windows=true;
#else
        constexpr bool windows=false;
#endif
        const bool recommended=HardwareMonitor::cuda128DriverRecommended(latestHardware.driverVersion,windows);
        const auto description=latestHardware.gpuName+" · "+latestHardware.driverVersion;
        hardwareHint->setText(description+"\n"+trKey(recommended?
            "CUDA 12.8 is a recommended candidate. Actual PyTorch compatibility must be checked.":
            "Driver compatibility with CUDA 12.8 is uncertain. Check the existing runtime before downloading."));
    };
    QTimer hardwareHintTimer(&dialog);
    connect(&hardwareHintTimer,&QTimer::timeout,&dialog,updateHardwareHint);
    hardwareHintTimer.start(2000);
    updateHardwareHint();
    auto *log=new QPlainTextEdit(&dialog);log->setReadOnly(true);
    log->document()->setMaximumBlockCount(2000);
    layout->addWidget(log,1);
#ifdef Q_OS_WIN
    const auto bundledUv=bundledRuntimePath(appDir,"bootstrap/uv.exe");
#else
    const auto bundledUv=bundledRuntimePath(appDir,"bootstrap/uv");
#endif
    const auto uvExecutable=bundledUv.isEmpty()?QStandardPaths::findExecutable("uv"):bundledUv;
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close,&dialog);
    auto *check=buttons->addButton(trKey("Check runtime"),QDialogButtonBox::ActionRole);
    auto *use=buttons->addButton(trKey("Use checked runtime"),QDialogButtonBox::ActionRole);
    auto *install=buttons->addButton(trKey("Install missing dependencies"),QDialogButtonBox::ActionRole);
    auto *installPython=uvExecutable.isEmpty()?nullptr:buttons->addButton(trKey("Install Python (uv)"),QDialogButtonBox::ActionRole);
    auto *stop=buttons->addButton(trKey("Cancel"),QDialogButtonBox::ActionRole);
    use->setEnabled(false);install->setEnabled(false);stop->setEnabled(false);
    layout->addWidget(buttons);
    QTemporaryDir probeFiles;
    const auto probeReport=probeFiles.filePath("runtime-plan.json");
    QProcess process;
#ifdef Q_OS_UNIX
    // Put setup and its pip/uv descendants into a separate process group.
    process.setChildProcessModifier([] { if (::setpgid(0,0)!=0) ::_exit(126); });
#endif
    const auto cancelProcess=[&]{
        if (process.state()==QProcess::NotRunning) return;
#ifdef Q_OS_UNIX
        const auto pid=process.processId();
        if (pid>0) ::kill(-static_cast<pid_t>(pid),SIGKILL);
#endif
        process.kill();
    };
    process.setProcessChannelMode(QProcess::MergedChannels);
    auto env=QProcessEnvironment::systemEnvironment();
    env.remove("PYTHONHOME");env.remove("PYTHONPATH");
    env.insert("PYTHONUTF8","1");env.insert("PYTHONNOUSERSITE","1");env.insert("PYTHONDONTWRITEBYTECODE","1");
    process.setProcessEnvironment(env);
    QString checkedPython,checkedVariant,managed;
    bool probing=false,installing=false,installingPython=false,prepared=false,planAvailable=false;
    QJsonObject checkedPlan;
    QTimer probeDeadline;
    probeDeadline.setSingleShot(true);
    const auto reloadInterpreters=[&]{
        const auto current=python->currentText();
        python->clear();
        python->addItems(discoverPythonInterpreters(configured));
        if (!current.isEmpty()) python->setEditText(current);
        else if (python->count()>0) python->setCurrentIndex(0);
    };
    const auto enabled=[&]{
        const bool busy=process.state()!=QProcess::NotRunning;
        const bool available=!pythonInterpreter(python->currentText()).isEmpty() && QFileInfo(script).isFile() && !source.isEmpty();
        const bool same=checkedPython==pythonInterpreter(python->currentText()) && checkedVariant==variant->currentData().toString();
        python->setEnabled(!busy);browse->setEnabled(!busy);refresh->setEnabled(!busy);variant->setEnabled(!busy);
        check->setEnabled(!busy && available);
        use->setEnabled(!busy && prepared && same);
        install->setEnabled(!busy && available && same && !prepared && planAvailable && !requirements.isEmpty() && checkedVariant!="existing");
        if (installPython) installPython->setEnabled(!busy);
        stop->setEnabled(busy);
    };
    const auto reset=[&]{prepared=false;planAvailable=false;checkedPlan={};checkedPython.clear();checkedVariant.clear();enabled();};
    connect(python,&QComboBox::currentTextChanged,&dialog,reset);
    connect(variant,&QComboBox::currentIndexChanged,&dialog,reset);
    connect(browse,&QPushButton::clicked,&dialog,[&]{
        const auto path=QFileDialog::getOpenFileName(&dialog,trKey("Python environment"));
        if (!path.isEmpty()) python->setEditText(path);
    });
    connect(refresh,&QPushButton::clicked,&dialog,[&]{
        reloadInterpreters();
        reset();
    });
    const auto launch=[&](const QString &exe,const QStringList &args){
        modelSetupRunning=true;
        process.setProcessEnvironment(env);
#ifdef Q_OS_WIN
        const auto supervisor=QDir(appDir).filePath("resonance-setup-supervisor.exe");
        process.setProgram(supervisor);
        process.setArguments(QStringList{exe}+args);
#else
        process.setProgram(exe);process.setArguments(args);
#endif
        process.start();enabled();
    };
    connect(&process,&QProcess::readyRead,&dialog,[&]{
        log->moveCursor(QTextCursor::End);
        log->insertPlainText(QString::fromUtf8(process.readAll()));
    });
    connect(&probeDeadline,&QTimer::timeout,&dialog,[&]{
        if (probing && process.state()!=QProcess::NotRunning) cancelProcess();
    });
    connect(&process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),&dialog,[&](int code,QProcess::ExitStatus status){
        probeDeadline.stop();
        log->appendPlainText(QString::fromUtf8(process.readAll()));
        bool ok=code==0 && status==QProcess::NormalExit;
        if (probing && !requirements.isEmpty()) {
            QFile report(probeReport);
            if (ok && report.open(QIODevice::ReadOnly) && report.size()<=1024*1024) {
                checkedPlan=QJsonDocument::fromJson(report.readAll()).object();
                planAvailable=checkedPlan.value("variant").toString()==checkedVariant &&
                    checkedPlan.value("probe").isObject() && checkedPlan.value("wanted").isArray() &&
                    checkedPlan.value("ready").isBool() &&
                    checkedPlan.value("probe").toObject().value("abi_compatible").toBool() &&
                    checkedPlan.value("probe").toObject().value("source_python_compatible").toBool();
            }
            ok=planAvailable && checkedPlan.value("ready").toBool();
        }
        modelSetupRunning=false;
        if (installingPython) {
            installingPython=false;
            if (ok) {
                reloadInterpreters();
                // Prefer the newly provisioned managed interpreter, not an
                // earlier incompatible external interpreter in the list.
                const auto root=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
                const auto managedRoot=QDir(root).filePath("runtime/interpreters");
                for (int i=0;i<python->count();++i) {
                    if (QDir::fromNativeSeparators(python->itemText(i)).startsWith(QDir::fromNativeSeparators(managedRoot)+"/",
#ifdef Q_OS_WIN
                        Qt::CaseInsensitive
#else
                        Qt::CaseSensitive
#endif
                    )) {python->setCurrentIndex(i);break;}
                }
            }
            prepared=false;planAvailable=false;checkedPlan={};checkedPython.clear();checkedVariant.clear();
            log->appendPlainText(trKey(ok?"Python installation completed.":"Python installation failed."));
            enabled();
            startNext();
            return;
        }
        if (installing && ok) {
            python->setEditText(pythonInterpreter(managed));
            checkedPython=pythonInterpreter(managed);
            checkedVariant=variant->currentData().toString();
        }
        prepared=ok;probing=false;installing=false;
        log->appendPlainText(trKey(ok?"Runtime check passed.":"Runtime check failed."));
        enabled();
        startNext();
    });
    connect(&process,&QProcess::errorOccurred,&dialog,[&](QProcess::ProcessError error){
        if (error!=QProcess::FailedToStart) return;
        probeDeadline.stop();modelSetupRunning=false;probing=false;installing=false;installingPython=false;prepared=false;
        log->appendPlainText(process.errorString());enabled();startNext();
    });
    if (installPython) {
        connect(installPython,&QPushButton::clicked,&dialog,[&]{
            if (!active.isEmpty() || !pending.isEmpty() || modelSetupRunning) return;
            if (QMessageBox::question(&dialog,dialog.windowTitle(),
                trKey("Download a relocatable Python 3.12 interpreter using uv? Existing environments are not modified."))!=QMessageBox::Yes) return;
            if (!active.isEmpty() || !pending.isEmpty() || modelSetupRunning) return;
            installingPython=true;probing=false;installing=false;prepared=false;log->clear();
            const auto root=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
            if (root.isEmpty()) { installingPython=false; return; }
            auto original=env;
            // Ignore arbitrary uv config/mirrors and do not modify PATH or
            // the user's global uv-managed interpreter directory.
            for (const auto &name:env.keys())
                if (name.startsWith("UV_")) env.remove(name);
            env.insert("UV_PYTHON_INSTALL_DIR",QDir(root).filePath("runtime/interpreters"));
            env.insert("UV_CACHE_DIR",QDir(root).filePath("runtime/uv-cache"));
            env.insert("UV_NO_CONFIG","1");
            launch(uvExecutable,{"python","install","--no-bin","3.12"});
            env=original;
        });
    }
    connect(check,&QPushButton::clicked,&dialog,[&]{
        if (!active.isEmpty() || !pending.isEmpty() || modelSetupRunning) return;
        checkedPython=pythonInterpreter(python->currentText());checkedVariant=variant->currentData().toString();
        prepared=false;planAvailable=false;checkedPlan={};probing=true;installing=false;log->clear();
        QStringList args{"-E","-s","-B","-u",script,"--ace-source",source,"--variant",checkedVariant};
        if (!requirements.isEmpty()) {
            if (!probeFiles.isValid()) { probing=false;return; }
            QFile::remove(probeReport);
            args << "--plan" << "--requirements" << requirements << "--report" << probeReport;
        }
        launch(checkedPython,args);
        probeDeadline.start(90000);
    });
    connect(install,&QPushButton::clicked,&dialog,[&]{
        if (!active.isEmpty() || !pending.isEmpty() || modelSetupRunning) return;
        if (!planAvailable || checkedPython!=pythonInterpreter(python->currentText()) ||
            checkedVariant!=variant->currentData().toString()) return;
        QStringList wanted,preserved;
        for (const auto &item:checkedPlan.value("wanted").toArray()) wanted << item.toString();
        for (const auto &item:checkedPlan.value("preserved").toArray()) preserved << item.toString();
        const auto summary=trKey("Install missing packages in a new private environment? Compatible packages from the selected environment may be referenced without copying. Keep that environment available. Downloads may be large.")
            +"\n\n"+trKey("Reuse:")+" "+preserved.join(", ")+"\n\n"+trKey("Install:")+" "+wanted.join(", ")
            +"\n\n"+trKey("Download size is not yet known. Dependency resolution may require additional packages.");
        if (QMessageBox::question(&dialog,dialog.windowTitle(),summary)!=QMessageBox::Yes) return;
        if (!active.isEmpty() || !pending.isEmpty() || modelSetupRunning) return;
        const auto root=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
        if (root.isEmpty()) return;
        managed=QDir(root).filePath("runtime/environments/"+QUuid::createUuid().toString(QUuid::WithoutBraces));
        installing=true;probing=false;prepared=false;
        launch(checkedPython,{"-E","-s","-B","-u",script,"--ace-source",source,"--variant",checkedVariant,
                              "--install",managed,"--requirements",requirements});
    });
    connect(use,&QPushButton::clicked,&dialog,[&]{
        if (!prepared || modelSetupRunning || !active.isEmpty() || !pending.isEmpty()) return;
        settings.setValue("ace-env",checkedPython);
        if (checkedVariant=="cpu") settings.setValue("ace-device","cpu");
        else if (checkedVariant=="cu128") settings.setValue("ace-device","cuda");
        settings.sync();dialog.accept();
    });
    connect(stop,&QPushButton::clicked,&dialog,cancelProcess);
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    if (python->count()==0)
        log->appendPlainText(trKey("No Python interpreter detected. Install a compatible Python from your OS or python.org, then browse to it."));
    if (source.isEmpty()) log->appendPlainText(trKey("Backend or Python environment not found."));
    enabled();
    dialog.exec();
    probeDeadline.stop();
    if (process.state()!=QProcess::NotRunning) {
        cancelProcess();process.waitForFinished(3000);
    }
    modelSetupRunning=false;
    startNext();
    if (dialog.result()==QDialog::Accepted && !QFileInfo(QDir(repo).filePath("acestep")).isDir())
        showModelManager();
}
