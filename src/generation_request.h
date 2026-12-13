#pragma once
#include <QProcessEnvironment>
#include <QJsonArray>
#include <QJsonObject>

// Validate a snapshot and derive the effective worker parameters without
// modifying the project. On rejection return an empty object and a catalog key.
QJsonObject generationRequest(const QJsonObject &snapshot, const QJsonArray &schema,
                              const QJsonObject &engine, const QString &output, QString *error);

struct WorkerLaunch {
    QString program, workingDirectory;
    QStringList arguments;
    QProcessEnvironment environment;
};
WorkerLaunch generationWorker(const QJsonObject &engine);
