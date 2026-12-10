#pragma once
#include <QString>
#include <QStringList>
#include <QJsonObject>
#include <QList>
struct ModelInfo {
    QString id, family, nominal;
    bool known=false, installed=false, complete=false, turbo=false, base=false;
    qint64 bytes=0;
    quint64 elements=0;
    int tensors=0, steps=0;
    double cfg=0, shift=0;
    QStringList dtypes;
    QJsonObject config;
};
QList<ModelInfo> scanModels(const QString &root);
ModelInfo inspectModel(const QString &root, const QString &id);
ModelInfo modelDefaults(const QString &id);
