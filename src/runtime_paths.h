#pragma once
#include <QString>
#include <QStringList>

// Paths are relative to the installed executable, not the source checkout.
QString workerScript(const QString &applicationDir, const QString &overrideDirectory = {});
QString pythonInterpreter(const QString &environment);

// Prefer platform app data; discover the previous developer layout if present.
QString defaultAceRepository();
QString defaultPythonEnvironment();

// Read-only installer payload. User checkpoints are kept in the writable ACE repository.
QString bundledRuntimePath(const QString &applicationDir,const QString &relative);

QStringList discoverPythonInterpreters(const QString &configured);

QString isolatedPython(const QString &directory);
