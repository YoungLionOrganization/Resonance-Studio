#include "workspace.h"
#include <QtWidgets>
#include <QJsonDocument>
#include <QDir>
#include <QFileInfo>
#include <QStandardPaths>
#include "audio_library.h"
#include "audio_player.h"

void Workspace::setupLibrary()
{
    const auto dataDir = QCoreApplication::arguments().contains("--smoke-test")
        ? QFileInfo(settings.fileName()).absolutePath()
        : QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
    audioLibrary = std::make_unique<AudioLibrary>(QDir(dataDir).filePath("history.json"));
    QString error;
    if (!audioLibrary->load(&error)) writeLog(trKey("Invalid project") + ": " + error);
    audioPlayer = new AudioPlayer(this);
    audioPlayer->translate(trKey("Play / pause"), trKey("Stop"), trKey("No track selected"), trKey("Volume"));
    bind("Player", [this](const QString &s) { audioPlayer->toolbar()->setWindowTitle(s); });
    refreshLibrary();
}

void Workspace::refreshLibrary()
{
    if (!audioLibrary) return;
    libraryTable->setRowCount(0);
    const auto query = librarySearch->text().trimmed();
    for (const auto &entry : audioLibrary->records()) {
        const auto record = entry.toObject();
        const auto name = record.value("title").toString();
        const auto path = record.value("path").toString();
        if (!name.contains(query, Qt::CaseInsensitive) && !path.contains(query, Qt::CaseInsensitive)) continue;
        const auto row = libraryTable->rowCount();
        libraryTable->insertRow(row);
        auto *item = new QTableWidgetItem(name.isEmpty() ? QFileInfo(path).baseName() : name);
        item->setData(Qt::UserRole, record.toVariantMap());
        item->setToolTip(path);
        libraryTable->setItem(row, 0, item);
        libraryTable->setItem(row, 1, new QTableWidgetItem(QFileInfo(path).suffix().toUpper()));
        libraryTable->setItem(row, 2, new QTableWidgetItem(record.value("date").toString().replace('T', ' ').left(16)));
        const auto meta = record.value("meta").toObject().value("metas").toObject();
        libraryTable->setItem(row, 3, new QTableWidgetItem(meta.value("bpm").toVariant().toString()));
    }
}

QJsonObject Workspace::selectedAudio() const
{
    const auto *item = libraryTable->item(libraryTable->currentRow(), 0);
    return item ? QJsonObject::fromVariantMap(item->data(Qt::UserRole).toMap()) : QJsonObject{};
}

void Workspace::playSelected()
{
    const auto record = selectedAudio();
    if (record.isEmpty()) return;
    const auto path = record.value("path").toString();
    if (!QFileInfo(path).isFile()) {
        QMessageBox::warning(this, windowTitle(), trKey("Audio file not found."));
        return;
    }
    audioPlayer->open(path, record.value("title").toString());
}

void Workspace::restoreSelected()
{
    const auto record = selectedAudio();
    auto snapshot = record.value("project").toObject();
    if (snapshot.isEmpty()) return;
    // Earlier Python projects may store the generation fields in a values object.
    const auto nested = snapshot.value("values").toObject();
    for (auto it = nested.begin(); it != nested.end(); ++it) snapshot.insert(it.key(), it.value());
    if (!snapshot.contains("caption")) snapshot.insert("caption", snapshot.value("prompt"));
    if (QMessageBox::question(this, windowTitle(), trKey("Discard current draft?")) == QMessageBox::Yes) applyProject(snapshot);
}

void Workspace::exportSelected()
{
    const auto path = selectedAudio().value("path").toString();
    if (path.isEmpty()) return;
    if (!QFileInfo(path).isFile()) {
        QMessageBox::warning(this, windowTitle(), trKey("Audio file not found."));
        return;
    }
    const auto target = QFileDialog::getSaveFileName(this, trKey("Export"), QFileInfo(path).fileName());
    if (target.isEmpty() || QFileInfo(target).absoluteFilePath() == QFileInfo(path).absoluteFilePath()) return;
    QFile in(path);
    QSaveFile out(target);
    bool ok = in.open(QIODevice::ReadOnly) && out.open(QIODevice::WriteOnly);
    while (ok && !in.atEnd()) {
        const auto block = in.read(1024*1024);
        ok = !block.isEmpty() && out.write(block) == block.size();
    }
    if (!ok || !out.commit()) QMessageBox::warning(this, windowTitle(), trKey("Could not export file."));
}

void Workspace::importHistory()
{
    const auto path = QFileDialog::getOpenFileName(this, trKey("Import legacy history"), QDir::homePath(), "JSON (*.json)");
    if (path.isEmpty()) return;
    QString error;
    const auto count = audioLibrary->importFile(path, &error);
    if (count < 0) QMessageBox::warning(this, windowTitle(), trKey("Invalid project") + ": " + error);
    else { refreshLibrary(); statusBar()->showMessage(trKey("Saved") + ": " + QString::number(count), 5000); }
}

void Workspace::appendAudio(const QJsonObject &audio)
{
    const auto snapshot = active.value("project").toObject();
    auto meta = audio.value("metas").toObject();
    if (!meta.contains("bpm")) meta.insert("bpm", snapshot.value("bpm"));
    const auto path = audio.value("path").toString();
    const QJsonObject record{{"title", snapshot.value("title").toString().isEmpty() ? QFileInfo(path).baseName() : snapshot.value("title").toString()},
        {"path", path}, {"date", QDateTime::currentDateTime().toString(Qt::ISODate)},
        {"project", snapshot}, {"meta", QJsonObject{{"metas", meta}}}, {"engine", active.value("engine")}};
    QString error;
    if (!audioLibrary->add(record, &error)) writeLog(trKey("Could not save file.") + ": " + path + " " + error);
    refreshLibrary();
}

