#include <QFile>
#include "runtime_paths.h"
#include <QDir>
#include <QFileInfo>
#include <QProcess>
#include <QRegularExpression>
#include <QStringList>
#include <QStandardPaths>
#include <QCoreApplication>

namespace {
QString configuredPath(const QString &input)
{
    auto path = input.trimmed();
    if (path.isEmpty()) return {};
    if (path == "~") path = QDir::homePath();
    else if (path.startsWith("~/") || path.startsWith("~\\"))
        path = QDir(QDir::homePath()).filePath(path.mid(2));
    return path;
}
}

QString workerScript(const QString &applicationDir, const QString &overrideDirectory)
{
    const auto overridePath = configuredPath(overrideDirectory);
    // A supplied override must never fall through to another worker or the CWD.
    if (!overrideDirectory.isEmpty() && overridePath.isEmpty()) return {};
    if (overrideDirectory.isEmpty() && applicationDir.isEmpty()) return {};
    const QDir app(applicationDir);
    const QStringList roots = overrideDirectory.isEmpty()
        ? QStringList{app.filePath("backends/ace_step"),
                      app.filePath("../share/resonance-studio/backends/ace_step"),
                      app.filePath("../Resources/backends/ace_step")}
        : QStringList{overridePath};
    for (const auto &root : roots) {
        const QFileInfo file(QDir(root).filePath("local_worker.py"));
        if (file.isFile()) return file.absoluteFilePath();
    }
    return {};
}

QString pythonInterpreter(const QString &environment)
{
    const auto path = configuredPath(environment);
    if (path.isEmpty()) return {};
    const QFileInfo explicitFile(path);
    if (explicitFile.isFile()) return explicitFile.absoluteFilePath();
#ifdef Q_OS_WIN
    const QStringList candidates{"Scripts/python.exe", "python.exe"};
#else
    const QStringList candidates{"bin/python", "bin/python3"};
#endif
    for (const auto &candidate : candidates) {
        const QFileInfo file(QDir(path).filePath(candidate));
        if (file.isFile()) return file.absoluteFilePath();
    }
    return {};
}

namespace {
QString runtimeDefault(const QString &relative, const QString &legacy)
{
    const auto base = QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
    const auto preferred = QDir(base.isEmpty() ? QDir::homePath() : base).filePath(relative);
    if (QFileInfo(preferred).isDir()) return preferred;
    const auto previous = QDir::home().filePath(legacy);
    return QFileInfo(previous).isDir() ? previous : preferred;
}
}

QString defaultAceRepository()
{
    return runtimeDefault("runtime/ace-step", "AI/music/ACE-Step-1.5");
}

QString bundledRuntimePath(const QString &applicationDir,const QString &relative)
{
    if (applicationDir.isEmpty()) return {};
    const QDir app(applicationDir);
    for (const auto &base : {app.filePath("../share/resonance-studio/runtime"),
                            app.filePath("../Resources/runtime")}) {
        const auto path=QDir(base).filePath(relative);
        if (QFileInfo::exists(path)) return QDir::cleanPath(path);
    }
    return {};
}

QString defaultPythonEnvironment()
{
    const auto preferred=runtimeDefault("runtime/python", "AI/.envs/ace");
    if (!pythonInterpreter(preferred).isEmpty()) return preferred;
    const auto bundled=bundledRuntimePath(QCoreApplication::applicationDirPath(),"python");
    return pythonInterpreter(bundled).isEmpty()?preferred:bundled;
}

QStringList discoverPythonInterpreters(const QString &configured)
{
    QStringList result;
    const auto add=[&](const QString &candidate) {
        const auto path=pythonInterpreter(candidate);
        if (!path.isEmpty() && !result.contains(path)) result.append(path);
    };
    const auto addSubdirs=[&](const QDir &dir,const QStringList &filters={}) {
        if (!dir.exists()) return;
        for (const auto &entry:dir.entryList(filters,QDir::Dirs|QDir::NoDotAndDotDot,QDir::Name|QDir::Reversed))
            add(dir.filePath(entry));
    };
    add(configured);
    add(qEnvironmentVariable("VIRTUAL_ENV"));
    add(qEnvironmentVariable("CONDA_PREFIX"));
    add(defaultPythonEnvironment());
    const auto appData=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
    if (!appData.isEmpty()) {
        addSubdirs(QDir(QDir(appData).filePath("runtime/environments")));
        addSubdirs(QDir(QDir(appData).filePath("runtime/interpreters")),{"cpython-*"});
    }
    for (const auto &name : QStringList{"python3","python","python3.14","python3.13","python3.12","python3.11","python3.10"})
        add(QStandardPaths::findExecutable(name));
#ifdef Q_OS_WIN
    const auto localAppData=qEnvironmentVariable("LOCALAPPDATA");
    if (!localAppData.isEmpty()) {
        addSubdirs(QDir(QDir(localAppData).filePath("Programs/Python")),{"Python*"});
        addSubdirs(QDir(QDir(localAppData).filePath("uv/python")),{"cpython-*"});
    }
    const auto appDataRoaming=qEnvironmentVariable("APPDATA");
    if (!appDataRoaming.isEmpty())
        addSubdirs(QDir(QDir(appDataRoaming).filePath("uv/python")),{"cpython-*"});
    const auto pyLauncher=QStandardPaths::findExecutable("py");
    if (!pyLauncher.isEmpty()) {
        QProcess probe;
        probe.start(pyLauncher,{"-0p"});
        if (probe.waitForFinished(1500) && probe.exitCode()==0) {
            const auto out=QString::fromUtf8(probe.readAllStandardOutput());
            const QRegularExpression re("([A-Za-z]:[\\\\/][^\\r\\n]+python\\.exe)",QRegularExpression::CaseInsensitiveOption);
            auto it=re.globalMatch(out);
            while (it.hasNext()) add(it.next().captured(1).trimmed());
        }
    }
#else
    const auto xdgData=qEnvironmentVariable("XDG_DATA_HOME");
    const auto uvRoot=xdgData.isEmpty()?QDir::home().filePath(".local/share/uv/python"):QDir(xdgData).filePath("uv/python");
    addSubdirs(QDir(uvRoot),{"cpython-*"});
    const auto pyenvRoot=qEnvironmentVariable("PYENV_ROOT");
    addSubdirs(QDir(pyenvRoot.isEmpty()?QDir::home().filePath(".pyenv/versions"):QDir(pyenvRoot).filePath("versions")));
#ifdef Q_OS_MACOS
    for (const auto &brewBin:QStringList{"/opt/homebrew/bin","/usr/local/bin"})
        for (const auto &name:QStringList{"python3","python3.14","python3.13","python3.12","python3.11","python3.10"})
            add(QDir(brewBin).filePath(name));
    addSubdirs(QDir("/Library/Frameworks/Python.framework/Versions"));
#endif
#endif
    for (const auto &condaDir:QStringList{"miniforge3","miniconda3","anaconda3"}) {
        const QDir base(QDir::home().filePath(condaDir));
        add(base.path());
        addSubdirs(QDir(base.filePath("envs")));
    }
    return result;
}

QString isolatedPython(const QString &directory)
{
    if (!QDir::isAbsolutePath(directory) || !QFileInfo(directory).isDir()) return {};
    QFile config(QDir(directory).filePath("pyvenv.cfg"));
    if (!config.open(QIODevice::ReadOnly) || config.size()>65536) return {};
    bool isolated=false;
    while (!config.atEnd()) {
        const auto line=config.readLine().trimmed().toLower();
        const auto separator=line.indexOf('=');
        if (separator<0 || line.left(separator).trimmed()!="include-system-site-packages") continue;
        if (isolated || line.mid(separator+1).trimmed()!="false") return {};
        isolated=true;
    }
    return isolated ? pythonInterpreter(directory) : QString{};
}
