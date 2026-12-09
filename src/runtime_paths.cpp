#include "runtime_paths.h"
#include <QDir>
#include <QFileInfo>
#include <QStringList>

QString workerScript(const QString &applicationDir, const QString &overrideDirectory)
{
    const QDir app(applicationDir);
    const QStringList roots = overrideDirectory.isEmpty()
        ? QStringList{app.filePath("backends/ace_step"), app.filePath("../share/resonance-studio/backends/ace_step")}
        : QStringList{overrideDirectory};
    for (const auto &root : roots) {
        const QFileInfo file(QDir(root).filePath("local_worker.py"));
        if (file.isFile()) return file.absoluteFilePath();
    }
    return {};
}

QString pythonInterpreter(const QString &environment)
{
    if (environment.isEmpty()) return {};
    const QFileInfo explicitFile(environment);
    if (explicitFile.isFile()) return explicitFile.absoluteFilePath();
#ifdef Q_OS_WIN
    const QStringList candidates{"Scripts/python.exe", "python.exe"};
#else
    const QStringList candidates{"bin/python", "bin/python3"};
#endif
    for (const auto &candidate : candidates) {
        const QFileInfo file(QDir(environment).filePath(candidate));
        if (file.isFile()) return file.absoluteFilePath();
    }
    return {};
}
