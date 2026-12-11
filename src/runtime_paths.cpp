#include "runtime_paths.h"
#include <QDir>
#include <QFileInfo>
#include <QStringList>
#include <QStandardPaths>
#include <QCoreApplication>

QString workerScript(const QString &applicationDir, const QString &overrideDirectory)
{
    const QDir app(applicationDir);
    const QStringList roots = overrideDirectory.isEmpty()
        ? QStringList{app.filePath("backends/ace_step"),
                      app.filePath("../share/resonance-studio/backends/ace_step"),
                      app.filePath("../Resources/backends/ace_step")}
        : QStringList{overrideDirectory};
    for (const auto &root : roots) {
        const QFileInfo file(QDir(root).filePath("local_worker.py"));
        if (file.isFile()) return file.absoluteFilePath();
    }
    return {};
}

QString pythonInterpreter(const QString &environment)
{
    auto path = environment.trimmed();
    if (path.isEmpty()) return {};
    if (path == "~") path = QDir::homePath();
    else if (path.startsWith("~/") || path.startsWith("~\\"))
        path = QDir(QDir::homePath()).filePath(path.mid(2));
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
    add(configured);
    add(qEnvironmentVariable("VIRTUAL_ENV"));
    add(qEnvironmentVariable("CONDA_PREFIX"));
    add(defaultPythonEnvironment());
    for (const auto &name : QStringList{"python3","python","python3.14","python3.13","python3.12","python3.11","python3.10"})
        add(QStandardPaths::findExecutable(name));
#ifdef Q_OS_WIN
    const QDir root(QDir(qEnvironmentVariable("LOCALAPPDATA")).filePath("Programs/Python"));
    if (!qEnvironmentVariable("LOCALAPPDATA").isEmpty())
        for (const auto &dir:root.entryList({"Python*"},QDir::Dirs|QDir::NoDotAndDotDot,QDir::Name|QDir::Reversed))
            add(root.filePath(dir));
#endif
    return result;
}
