#pragma once
#include <QJsonArray>
#include <QJsonObject>
#include <QString>

class QFile;

// PCM16 mono/stereo. Project timestamps are integer milliseconds at the UI boundary.
class EditProject {
public:
    QList<int> peaks(const QString &path) const;
    bool create(const QString &file, const QString &source);
    bool open(const QString &file, const QString &relocate={});
    static bool padForExtension(const QString &input, const QString &dest, int seconds);
    static bool finishExtension(const QString &input, const QString &generated, const QString &dest, int seconds);
    static bool crop(const QString &input, const QString &dest, qint64 a, qint64 b);
    static bool split(const QString &input, const QString &directory, qint64 at);
    static bool merge(const QString &first, const QString &second, const QString &dest);
    static bool encodeMix(const QString &accepted, const QString &dest);
    bool importCompressed(const QString &file, const QString &source);
    QJsonArray sections() const { return doc["sections"].toArray(); }
    bool setSection(QString id, QString name, qint64 a, qint64 b, bool locked, QString notes);
    bool writable(qint64 a, qint64 b) const;
    QJsonArray tracks() const;
    bool proposeTracks(const QJsonArray &tracks, qint64 a, qint64 b, bool unlock=false);
    bool proposeCrossfade(const QString &audio, qint64 a, qint64 b);
    bool proposeFade(qint64 a, qint64 b, bool rising);
    QString vocalDigest(const QString &path) const;
    bool proposeStem(const QString &oldStem, const QString &newStem, qint64 a, qint64 b, qint64 expected, bool locked,
                     const QString &expectedOld={}, const QString &expectedNew={});
    bool propose(const QString &audio, qint64 a, qint64 b, qint64 expected, QJsonObject recipe);
    bool autosavePreview();
    bool recoverPreview(const QString &dest);
    bool discardPreview();
    QJsonObject preview() const { return doc.value("preview").toObject(); }
    bool saveVariant(QString label);
    QJsonArray variants(qint64 a, qint64 b) const;
    bool recallVariant(const QString &id, qint64 a, qint64 b);
    bool cleanUnused();
    bool accept();
    bool move(int step);
    bool render(const QString &dest, bool preview=false) const;
    qint64 revision() const { return doc["revision"].toInteger(); }
    qint64 frame(qint64 ms) const { return (ms*rate()+500)/1000; }
    int rate() const { return doc["rate"].toInt(); }
    qint64 frames() const { return doc["frames"].toInteger(); }
    bool openOriginal(QFile &audio) const;
    QString source() const { return doc["source"].toString(); }
    QString filename() const { return file; }
private:
    enum class Mix { Replacement, Crossfade, FadeIn, FadeOut };
    bool preparePatch(const QString &audio, qint64 a, qint64 b, qint64 expected, QJsonObject recipe, Mix mode);
    bool save(QJsonObject next);
    QString chunk(const QString &key) const;
    QString file;
    QJsonObject doc, pending;
};
