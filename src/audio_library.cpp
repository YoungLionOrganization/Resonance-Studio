#include "audio_library.h"
#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QSaveFile>
#include <QSet>
#include <utility>

namespace {
bool readArray(const QString &path, QJsonArray &out, QString *error)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) {
        if (error) *error = file.errorString();
        return false;
    }
    QJsonParseError parse;
    const auto doc = QJsonDocument::fromJson(file.readAll(), &parse);
    if (!doc.isArray()) {
        if (error) *error = parse.errorString();
        return false;
    }
    out = doc.array();
    return true;
}
QString identity(const QString &path)
{
    const QFileInfo info(path);
    const auto canonical = info.canonicalFilePath();
    return canonical.isEmpty() ? info.absoluteFilePath() : canonical;
}
}
AudioLibrary::AudioLibrary(QString path) : filename(std::move(path)) {}
bool AudioLibrary::load(QString *error)
{
    if (!QFileInfo::exists(filename)) return true;
    readable = readArray(filename, items, error);
    return readable;
}
bool AudioLibrary::save(const QJsonArray &next, QString *error)
{
    if (!readable) {
        if (error) *error = filename;
        return false;
    }
    if (!QDir().mkpath(QFileInfo(filename).absolutePath())) {
        if (error) *error = filename;
        return false;
    }
    QSaveFile file(filename);
    const auto bytes = QJsonDocument(next).toJson(QJsonDocument::Indented);
    if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit()) {
        if (error) *error = file.errorString();
        return false;
    }
    items = next;
    return true;
}
bool AudioLibrary::add(const QJsonObject &record, QString *error)
{
    const auto path = record.value("path").toString();
    if (path.isEmpty() || !QFileInfo(path).isFile()) return false;
    for (const auto &entry : items)
        if (identity(entry.toObject().value("path").toString()) == identity(path)) return true;
    QJsonArray next = items;
    next.prepend(record);
    return save(next, error);
}
int AudioLibrary::importFile(const QString &path, QString *error)
{
    QJsonArray incoming;
    if (!readArray(path, incoming, error)) return -1;
    QSet<QString> seen;
    for (const auto &entry : items) seen.insert(identity(entry.toObject().value("path").toString()));
    QJsonArray next = items;
    int added = 0;
    for (const auto &entry : incoming) {
        auto record = entry.toObject();
        auto audioPath = record.value("path").toString();
        if (audioPath.isEmpty()) continue;
        if (QDir::isRelativePath(audioPath)) audioPath = QDir(QFileInfo(path).absolutePath()).absoluteFilePath(audioPath);
        if (!QFileInfo(audioPath).isFile()) continue;
        const auto key = identity(audioPath);
        if (seen.contains(key)) continue;
        record.insert("path", key);
        seen.insert(key);
        next.append(record);
        ++added;
    }
    if (added && !save(next, error)) return -1;
    return added;
}
