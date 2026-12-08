#pragma once
#include <QJsonArray>
#include <QJsonObject>
#include <QString>

class AudioLibrary {
public:
    explicit AudioLibrary(QString path);
    bool load(QString *error = nullptr);
    bool add(const QJsonObject &record, QString *error = nullptr);
    int importFile(const QString &path, QString *error = nullptr);
    const QJsonArray &records() const { return items; }
private:
    bool save(const QJsonArray &next, QString *error);
    QString filename;
    QJsonArray items;
    bool readable = true;
};
