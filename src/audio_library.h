#pragma once
#include <QJsonArray>
#include <QJsonObject>
#include <QString>

class AudioLibrary {
public:
    explicit AudioLibrary(QString path);
    bool load(QString *error = nullptr);
    QJsonObject detail(int index) const;
    static bool taggedAudio(const QString &source,const QJsonObject &fields,const QString &path);
    static QJsonObject readCover(const QString &path);
    static QByteArray coverBytes(const QJsonObject &cover);
    bool setSong(int index,const QJsonObject &expected,const QJsonObject &fields);
    bool exportSettings(int index,const QString &expectedPath,const QJsonArray &schema,const QString &path) const;
    bool exportPlayer(int index,const QString &expectedPath,const QString &path) const;
    bool exportSong(int index,const QJsonObject &expected,const QString &path) const;
    bool add(const QJsonObject &record, QString *error = nullptr);
    int importFile(const QString &path, QString *error = nullptr);
    const QJsonArray &records() const { return items; }
private:
    struct Entry { qint64 offset, size; QByteArray hash; };
    QList<Entry> entries;
    bool save(const QJsonObject &added, const AudioLibrary *incoming, const QList<int> &indices, QString *error, int replace=-1);
    void indexRecord(const QJsonObject &record, qint64 offset, const QByteArray &bytes);
    QByteArray raw(int index) const;
    QByteArray fileHash;
    QString filename;
    QJsonArray items;
    bool readable = true;
};
