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

namespace {
constexpr int pageSize=100;
}

void Workspace::refreshLibrary(int page)
{
    if (!audioLibrary) return;
    // A new recording may already have shifted every index in the backing array.
    const auto current=libraryTable->currentRow();
    const auto *selected=current>=0 && !libraryTable->isRowHidden(current)
        ? libraryTable->item(current,0) : nullptr;
    const auto previous=selected ? selected->toolTip() : QString{};
    const bool updates = libraryTable->updatesEnabled();
    libraryTable->setUpdatesEnabled(false);
    libraryTable->setRowCount(0);
    const auto &records = audioLibrary->records();
    const bool paged=records.size()>pageSize;
    const auto query=paged?librarySearch->text().trimmed():QString{};
    QList<int> matches;
    int selectedIndex=-1;
    for (int index=0;index<records.size();++index) {
        if (!query.isEmpty() || !previous.isEmpty()) {
            const auto record=records.at(index).toObject();
            const auto path=record["path"].toString();
            if (!query.isEmpty() && !record["title"].toString().contains(query,Qt::CaseInsensitive) &&
                !path.contains(query,Qt::CaseInsensitive)) continue;
            if (page<0 && !previous.isEmpty() && path==previous) selectedIndex=matches.size();
        }
        matches.append(index);
    }
    const int count=int(matches.size());
    const int pages=qMax(1,(count+pageSize-1)/pageSize);
    historyPage=selectedIndex>=0?selectedIndex/pageSize:qBound(0,page,pages-1);
    historyBack->setVisible(paged);
    historyPosition->setVisible(paged);
    historyForward->setVisible(paged);
    historyBack->setEnabled(historyPage>0);
    historyForward->setEnabled(historyPage+1<pages);
    historyPosition->setText(QLocale().toString(historyPage+1)+" / "+QLocale().toString(pages));
    const int offset=historyPage*pageSize;
    libraryTable->setRowCount(qMin(pageSize,count-offset));
    for (int row=0;row<libraryTable->rowCount();++row) {
        const int index=matches.at(offset+row);
        const auto record = records.at(index).toObject();
        const auto name = record.value("title").toString();
        const auto path = record.value("path").toString();
        auto *item = new QTableWidgetItem(name.isEmpty() ? QFileInfo(path).baseName() : name);
        item->setData(Qt::UserRole, index);
        item->setToolTip(path);
        libraryTable->setItem(row, 0, item);
        libraryTable->setItem(row, 1, new QTableWidgetItem(QFileInfo(path).suffix().toUpper()));
        libraryTable->setItem(row, 2, new QTableWidgetItem(record.value("date").toString().replace('T', ' ').left(16)));
        const auto meta = record.value("meta").toObject().value("metas").toObject();
        libraryTable->setItem(row, 3, new QTableWidgetItem(meta.value("bpm").toVariant().toString()));
    }
    if (!paged) filterLibrary();
    if (selectedIndex>=0 && !libraryTable->isRowHidden(selectedIndex-offset))
        libraryTable->selectRow(selectedIndex-offset);
    libraryTable->setUpdatesEnabled(updates);
}

void Workspace::filterLibrary()
{
    if (audioLibrary && audioLibrary->records().size()>pageSize) {
        refreshLibrary();
        return;
    }
    const auto query = librarySearch->text().trimmed();
    const auto current = libraryTable->currentRow();
    const bool updates = libraryTable->updatesEnabled();
    libraryTable->setUpdatesEnabled(false);
    for (int row = 0; row < libraryTable->rowCount(); ++row) {
        const auto *item = libraryTable->item(row,0);
        const bool matches = item && (item->text().contains(query,Qt::CaseInsensitive) ||
                                     item->toolTip().contains(query,Qt::CaseInsensitive));
        libraryTable->setRowHidden(row,!matches);
    }
    if (current >= 0 && libraryTable->isRowHidden(current))
        libraryTable->selectionModel()->clear();
    libraryTable->setUpdatesEnabled(updates);
}

int Workspace::selectedLibraryIndex() const
{
    const int row=libraryTable->currentRow();
    const auto *item=row>=0 && !libraryTable->isRowHidden(row)?libraryTable->item(row,0):nullptr;
    return item?item->data(Qt::UserRole).toInt():-1;
}

QJsonObject Workspace::selectedAudio(bool details) const
{
    const auto row = libraryTable->currentRow();
    const auto *item = row >= 0 && !libraryTable->isRowHidden(row) ? libraryTable->item(row, 0) : nullptr;
    if (!item || !audioLibrary) return {};
    const auto &records=audioLibrary->records();
    const auto index=item->data(Qt::UserRole).toInt();
    if (index<0 || index>=records.size()) return {};
    const auto record=details ? audioLibrary->detail(index) : records.at(index).toObject();
    return record.value("path").toString()==item->toolTip() ? record : QJsonObject{};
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
    const auto record = selectedAudio(true);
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
    const auto snapshot = controller.currentRequest().value("project").toObject();
    auto meta = audio.value("metas").toObject();
    if (!meta.contains("bpm")) meta.insert("bpm", snapshot.value("bpm"));
    const auto path = audio.value("path").toString();
    const QJsonObject record{{"title", snapshot.value("title").toString().isEmpty() ? QFileInfo(path).baseName() : snapshot.value("title").toString()},
        {"path", path}, {"date", QDateTime::currentDateTime().toString(Qt::ISODate)},
        {"project", snapshot}, {"meta", QJsonObject{{"metas", meta}}}, {"engine", controller.currentRequest().value("engine")}};
    QString error;
    if (!audioLibrary->add(record, &error)) writeLog(trKey("Could not save file.") + ": " + path + " " + error);
    refreshLibrary();
}


void Workspace::editSong()
{
    const auto path=selectedAudio()["path"].toString();
    if (path.isEmpty()) {
        statusBar()->showMessage(trKey("No track selected"),5000);
        return;
    }
    const auto expected=selectedAudio(true)["song"].toObject();
    const auto fields=expected["fields"].toObject();
    QDialog dialog(this);
    dialog.setWindowTitle(trKey("Song details"));
    QFormLayout form(&dialog);
    auto *name=new QLabel(QFileInfo(path).fileName());
    name->setTextFormat(Qt::PlainText);
    name->setWordWrap(true);
    form.addRow(name);
    QMap<QString,QLineEdit *> inputs;
    auto add=[&](const QString &key,const QString &label) {
        auto *input=new QLineEdit(fields[key].toString());
        input->setMaxLength(256);
        inputs.insert(key,input);
        form.addRow(label,input);
    };
    add("title",trKey("Track title (optional)"));
    add("artist",trKey("Artist"));
    add("album",trKey("Album"));
    add("genre",trKey("Genre"));
    add("language",trKey("Language"));
    auto cover=fields["cover"].toObject();
    auto *art=new QHBoxLayout;
    auto *thumbnail=new QLabel;
    thumbnail->setAccessibleName(trKey("Cover artwork"));
    auto *choose=new QPushButton(trKey("Choose image"));
    auto *remove=new QPushButton(trKey("Remove image"));
    choose->setAutoDefault(false);
    remove->setAutoDefault(false);
    art->addWidget(thumbnail);
    art->addWidget(choose);
    art->addWidget(remove);
    art->addStretch();
    form.addRow(trKey("Cover artwork"),art);
    auto refreshArt=[&] {
        thumbnail->clear();
        remove->setEnabled(!cover.isEmpty());
        if (cover.isEmpty()) return;
        QPixmap preview;
        if (preview.loadFromData(AudioLibrary::coverBytes(cover),"PNG"))
            thumbnail->setPixmap(preview.scaled(64,64,Qt::KeepAspectRatio,Qt::SmoothTransformation));
    };
    refreshArt();
    connect(choose,&QPushButton::clicked,&dialog,[&] {
        const auto file=QFileDialog::getOpenFileName(&dialog,trKey("Choose image"),{},"PNG / JPEG (*.png *.jpg *.jpeg)");
        if (file.isEmpty()) return;
        const auto selected=AudioLibrary::readCover(file);
        if (selected.isEmpty()) {
            QMessageBox::warning(&dialog,windowTitle(),trKey("Choose a PNG or JPEG up to 8 MiB and 4096 × 4096 pixels."));
            return;
        }
        cover=selected;
        refreshArt();
    });
    connect(remove,&QPushButton::clicked,&dialog,[&] { cover={}; refreshArt(); });
    auto *lyrics=new QPlainTextEdit;
    lyrics->setPlainText(fields["lyrics"].toString());
    form.addRow(trKey("Lyrics"),lyrics);
    auto *exportMode=new QComboBox;
    exportMode->addItem(trKey("Save only"));
    exportMode->addItem("JSON");
    const auto suffix=QFileInfo(path).suffix().toLower();
    const bool lossless=suffix=="wav" || suffix=="flac";
    if (lossless) exportMode->addItem(trKey("FLAC with song details"),"flac");
    if (lossless || suffix=="mp3") exportMode->addItem(trKey("MP3 with song details"),"mp3");
    if (lossless || suffix=="opus") exportMode->addItem(trKey("Opus with song details"),"opus");
    form.addRow(trKey("Export"),exportMode);
    auto *buttons=new QDialogButtonBox;
    buttons->addButton(trKey("Cancel"),QDialogButtonBox::RejectRole);
    buttons->addButton(trKey("Save"),QDialogButtonBox::AcceptRole);
    form.addRow(buttons);
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    connect(buttons,&QDialogButtonBox::accepted,&dialog,[&] {
        QJsonObject values;
        if (!cover.isEmpty()) values["cover"]=cover;
        for (auto it=inputs.begin();it!=inputs.end();++it) {
            const auto text=it.value()->text().trimmed();
            if (!text.isEmpty()) values.insert(it.key(),text);
        }
        const auto text=lyrics->toPlainText();
        if (!text.trimmed().isEmpty()) values.insert("lyrics",text);
        if (text.size()>65536 || (values.isEmpty() && (expected.isEmpty() || exportMode->currentIndex()!=0))) {
            QMessageBox::warning(&dialog,windowTitle(),trKey("Enter song details and limit lyrics to 65536 characters."));
            return;
        }
        // A completed job may have shifted the selected record while editing.
        const auto index=selectedLibraryIndex();
        if (selectedAudio()["path"]!=path || !audioLibrary->setSong(index,expected,values)) {
            QMessageBox::warning(&dialog,windowTitle(),trKey("Could not save file."));
            return;
        }
        dialog.accept();
    });
    if (dialog.exec()!=QDialog::Accepted) return;
    statusBar()->showMessage(trKey("Saved"),5000);
    if (exportMode->currentIndex()==0) return;
    if (exportMode->currentIndex()>=2) {
        const auto published=selectedAudio(true)["song"].toObject()["fields"].toObject();
        const auto format=exportMode->currentData().toString();
        auto output=QFileDialog::getSaveFileName(this,exportMode->currentText(),{},
                format.toUpper()+" (*."+format+")");
        if (output.isEmpty()) return;
        if (!output.endsWith("."+format,Qt::CaseInsensitive)) output+="."+format;
        if (QFileInfo::exists(output) || QFileInfo(output).isSymLink()) {
            QMessageBox::warning(this,windowTitle(),trKey("Choose a new file name"));
            return;
        }
        QProgressDialog progress(trKey("Encoding audio"),trKey("Cancel"),0,0,this);
        progress.setMinimumDuration(0);
        bool ok=false;
        std::unique_ptr<QThread> thread(QThread::create([path,published,output,&ok] {
            ok=AudioLibrary::taggedAudio(path,published,output);
        }));
        connect(thread.get(),&QThread::finished,&progress,&QDialog::accept);
        thread->start();
        progress.exec();
        if (!thread->isFinished()) thread->requestInterruption();
        thread->wait();
        if (!ok && !progress.wasCanceled())
            QMessageBox::warning(this,windowTitle(),trKey("Check FFmpeg, codec support and free disk space."));
        return;
    }
    const auto saved=selectedAudio(true)["song"].toObject();
    auto dest=QFileDialog::getSaveFileName(this,trKey("Song details"),{},"JSON (*.json)");
    if (dest.isEmpty()) return;
    if (!dest.endsWith(".json",Qt::CaseInsensitive)) dest+=".json";
    if (selectedAudio()["path"]!=path || !audioLibrary->exportSong(selectedLibraryIndex(),saved,dest))
        QMessageBox::warning(this,windowTitle(),trKey("Could not export file."));
}
