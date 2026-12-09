#pragma once
#include <QString>

// Paths are relative to the installed executable, not the source checkout.
QString workerScript(const QString &applicationDir, const QString &overrideDirectory = {});
QString pythonInterpreter(const QString &environment);
