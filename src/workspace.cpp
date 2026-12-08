#include "workspace.h"
#include <QtWidgets>
#include <QJsonDocument>
#include <QSaveFile>
#include <QLocale>
#include <QDir>
#include <QFileInfo>
#include <QSignalBlocker>
#include <utility>

namespace {
QByteArray readFile(const QString &path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray{};
}

QTableWidget *makeTable(int columns)
{
    auto *table = new QTableWidget(0, columns);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setAlternatingRowColors(true);
    table->setShowGrid(false);
    table->verticalHeader()->hide();
    table->horizontalHeader()->setSectionResizeMode(0, QHeaderView::Stretch);
    return table;
}
}

Workspace::Workspace()
{
    setWindowTitle("YoungLion Resonance Studio");
    resize(1550, 840);
    setMinimumSize(760, 480);
    setDockOptions(AllowTabbedDocks | AllowNestedDocks);
    setTabPosition(Qt::RightDockWidgetArea, QTabWidget::South);
    setCorner(Qt::BottomLeftCorner, Qt::BottomDockWidgetArea);
    setCorner(Qt::BottomRightCorner, Qt::BottomDockWidgetArea);
    schema = QJsonDocument::fromJson(readFile(":/studio/parameters.json")).array();
    setLanguage(settings.value("language", QLocale::system().name().section('_', 0, 0)).toString());
    setupEditor();
    setupDocks();
    setupMenus();
    refreshModels();
    setTheme(settings.value("theme", "dark").toString());
    applyProject(QJsonDocument::fromJson(settings.value("draft").toByteArray()).object());
    restoreGeometry(settings.value("geometry").toByteArray());
    if (!restoreState(settings.value("workspace-v1").toByteArray(), 1)) resetLayout();
}

QString Workspace::trKey(const QString &key) const
{
    return dictionary.value(key).toString(key);
}

void Workspace::bind(const QString &key, std::function<void(const QString &)> setter)
{
    setter(trKey(key));
    bindings.emplace_back(key, std::move(setter));
}

void Workspace::setLanguage(const QString &code)
{
    languageCode = (code == "tr" || code == "az") ? code : QString("en");
    dictionary = QJsonDocument::fromJson(readFile(":/studio/i18n/" + languageCode + ".json")).object();
    settings.setValue("language", languageCode);
    for (const auto &[key, setter] : bindings) setter(trKey(key));
    for (auto *widget : std::as_const(fields)) {
        if (auto *combo = qobject_cast<QComboBox *>(widget)) {
            QSignalBlocker blocker(combo);
            for (int i = 0; i < combo->count(); ++i)
                combo->setItemText(i, trKey(combo->itemData(i, Qt::UserRole + 1).toString()));
        }
    }
}

void Workspace::setTheme(const QString &mode)
{
    const auto effective = (mode == "dark" || mode == "light") ? mode : QString("system");
    qApp->setStyleSheet(effective == "system" ? QString{} :
        QString::fromUtf8(readFile(":/studio/styles/" + effective + ".qss")));
    settings.setValue("theme", effective);
}

QAction *Workspace::action(const QString &key, std::function<void()> callback)
{
    auto *item = new QAction(this);
    bind(key, [item](const QString &s) { item->setText(s); });
    connect(item, &QAction::triggered, this, [callback = std::move(callback)] { callback(); });
    return item;
}

QMenu *Workspace::menu(const QString &key)
{
    auto *item = menuBar()->addMenu(QString{});
    bind(key, [item](const QString &s) { item->setTitle(s); });
    return item;
}

QDockWidget *Workspace::dock(const QString &key, const QString &id, QWidget *body, Qt::DockWidgetArea area)
{
    auto *item = new QDockWidget(this);
    item->setObjectName(id);
    item->setWidget(body);
    bind(key, [item](const QString &s) { item->setWindowTitle(s); });
    addDockWidget(area, item);
    return item;
}

void Workspace::setupEditor()
{
    auto *editor = new QWidget;
    auto *layout = new QVBoxLayout(editor);
    layout->setContentsMargins(16, 12, 16, 12);
    layout->setSpacing(8);
    auto *heading = new QLabel;
    heading->setObjectName("editorHeading");
    bind("Track editor", [heading](const QString &s) { heading->setText(s); });
    layout->addWidget(heading);
    title = new QLineEdit;
    bind("Track title (optional)", [this](const QString &s) { title->setPlaceholderText(s); });
    layout->addWidget(title);
    auto *captionLabel = new QLabel;
    bind("Music description", [captionLabel](const QString &s) { captionLabel->setText(s); });
    layout->addWidget(captionLabel);
    caption = new QPlainTextEdit;
    captionLabel->setBuddy(caption);
    bind("Genre, instruments, mood, tempo…", [this](const QString &s) { caption->setPlaceholderText(s); });
    layout->addWidget(caption, 2);
    auto *line = new QHBoxLayout;
    auto *lyricsLabel = new QLabel;
    bind("Lyrics", [lyricsLabel](const QString &s) { lyricsLabel->setText(s); });
    line->addWidget(lyricsLabel);
    line->addStretch();
    instrumental = new QCheckBox;
    bind("Instrumental", [this](const QString &s) { instrumental->setText(s); });
    line->addWidget(instrumental);
    layout->addLayout(line);
    lyrics = new QPlainTextEdit;
    lyricsLabel->setBuddy(lyrics);
    connect(instrumental, &QCheckBox::toggled, lyrics, &QWidget::setDisabled);
    layout->addWidget(lyrics, 3);
    setCentralWidget(editor);
}

QWidget *Workspace::parameterPage(const QString &group)
{
    auto *body = new QWidget;
    auto *form = new QFormLayout(body);
    form->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
    for (const auto &entry : schema) {
        const auto spec = entry.toObject();
        if (spec.value("group").toString() != group) continue;
        const auto key = spec.value("key").toString();
        const auto kind = spec.value("kind").toString();
        const auto options = spec.value("options").toArray();
        QWidget *widget = nullptr;
        if (kind == "combo") {
            auto *combo = new QComboBox;
            for (const auto &option : options) {
                const auto pair = option.toArray();
                const auto name = option.isArray() ? pair.at(0).toString() : option.toString();
                const auto value = option.isArray() ? pair.at(1).toString() : option.toString();
                combo->addItem(trKey(name), value);
                combo->setItemData(combo->count()-1, name, Qt::UserRole + 1);
            }
            widget = combo;
        } else if (kind == "int") {
            auto *spin = new QSpinBox;
            spin->setRange(options.at(0).toInt(), options.at(1).toInt());
            widget = spin;
        } else if (kind == "float") {
            auto *spin = new QDoubleSpinBox;
            spin->setDecimals(3);
            spin->setRange(options.at(0).toDouble(), options.at(1).toDouble());
            spin->setSingleStep(0.05);
            widget = spin;
        } else if (kind == "bool") {
            widget = new QCheckBox;
        } else {
            widget = new QLineEdit;
        }
        widget->setObjectName(key);
        fields.insert(key, widget);
        auto *label = new QLabel;
        bind(spec.value("label").toString(), [label](const QString &s) { label->setText(s); });
        label->setBuddy(widget);
        form->addRow(label, widget);
    }
    auto *scroll = new QScrollArea;
    scroll->setWidgetResizable(true);
    scroll->setWidget(body);
    return scroll;
}

void Workspace::setupDocks()
{
    auto *library = new QWidget;
    auto *libraryLayout = new QVBoxLayout(library);
    auto *search = new QLineEdit;
    bind("Search library…", [search](const QString &s) { search->setPlaceholderText(s); });
    libraryLayout->addWidget(search);
    auto *list = makeTable(4);
    const QStringList columns{"Track", "Format", "Date", "BPM"};
    for (int i = 0; i < columns.size(); ++i) {
        list->setHorizontalHeaderItem(i, new QTableWidgetItem);
        bind(columns[i], [list, i](const QString &s) { list->horizontalHeaderItem(i)->setText(s); });
    }
    libraryLayout->addWidget(list);
    libraryDock = dock("Library", "libraryDock", library, Qt::RightDockWidgetArea);
    auto *queue = makeTable(2);
    for (int i = 0; i < 2; ++i) {
        queue->setHorizontalHeaderItem(i, new QTableWidgetItem);
        bind(i == 0 ? "Track" : "Status", [queue, i](const QString &s) { queue->horizontalHeaderItem(i)->setText(s); });
    }
    queueDock = dock("Queue", "queueDock", queue, Qt::RightDockWidgetArea);
    trackDock = dock("Track settings", "trackDock", parameterPage("track"), Qt::RightDockWidgetArea);
    auto *tabs = new QTabWidget;
    tabs->addTab(parameterPage("dit"), "DiT");
    tabs->addTab(parameterPage("lm"), "5Hz LM");
    tabs->addTab(parameterPage("source"), QString{});
    bind("Source", [tabs](const QString &s) { tabs->setTabText(2, s); });
    advancedDock = dock("Advanced settings", "advancedDock", tabs, Qt::RightDockWidgetArea);
    auto *log = new QPlainTextEdit;
    log->setReadOnly(true);
    logDock = dock("Engine log", "logDock", log, Qt::BottomDockWidgetArea);
}

void Workspace::chooseRepository()
{
    const auto current = settings.value("ace-repository", QDir::homePath() + "/AI/music/ACE-Step-1.5").toString();
    const auto path = QFileDialog::getExistingDirectory(this, trKey("ACE-Step repository"), current);
    if (path.isEmpty()) return;
    if (!QFileInfo(QDir(path).filePath("checkpoints")).isDir()) {
        QMessageBox::warning(this, windowTitle(), trKey("Backend or Python environment not found."));
        return;
    }
    settings.setValue("ace-repository", path);
    refreshModels();
}

void Workspace::refreshModels()
{
    auto *combo = qobject_cast<QComboBox *>(fields.value("model"));
    if (!combo) return;
    const auto selected = combo->currentData().toString();
    const auto root = settings.value("ace-repository", QDir::homePath() + "/AI/music/ACE-Step-1.5").toString();
    const QDir checkpoints(QDir(root).filePath("checkpoints"));
    const QSignalBlocker blocker(combo);
    combo->clear();
    const auto add = [this, combo](const QString &label, const QString &value) {
        combo->addItem(trKey(label), value);
        combo->setItemData(combo->count()-1, label, Qt::UserRole + 1);
    };
    add("Default model", "");
    for (const auto &name : checkpoints.entryList({"acestep-v15*"}, QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name)) {
        const QDir model(checkpoints.filePath(name));
        if (!QFileInfo(model.filePath("config.json")).isFile()) continue;
        const auto weight = QFileInfo(model.filePath("model.safetensors"));
        bool available = weight.isFile() && weight.size() > 0;
        if (!available) {
            const auto index = QJsonDocument::fromJson(readFile(model.filePath("model.safetensors.index.json"))).object();
            const auto map = index.value("weight_map").toObject();
            available = !map.isEmpty();
            for (auto it = map.constBegin(); it != map.constEnd() && available; ++it) {
                const auto shard = it.value().toString();
                const auto file = QFileInfo(model.filePath(shard));
                available = !shard.isEmpty() && QFileInfo(shard).fileName() == shard &&
                            file.isFile() && file.size() > 0;
            }
        }
        if (available) add(name, name);
    }
    // Preserve a project model identifier even if its checkpoint is absent.
    // The inference backend will validate availability before executing a job.
    if (!selected.isEmpty() && combo->findData(selected) < 0) add(selected, selected);
    combo->setCurrentIndex(qMax(0, combo->findData(selected)));
}

void Workspace::resetLayout()
{
    for (auto *item : {libraryDock, queueDock, trackDock, advancedDock}) {
        item->setFloating(false);
        addDockWidget(Qt::RightDockWidgetArea, item);
        item->show();
    }
    tabifyDockWidget(libraryDock, queueDock);
    tabifyDockWidget(libraryDock, trackDock);
    tabifyDockWidget(libraryDock, advancedDock);
    libraryDock->raise();
    logDock->setFloating(false);
    addDockWidget(Qt::BottomDockWidgetArea, logDock);
    logDock->show();
    resizeDocks({libraryDock}, {420}, Qt::Horizontal);
    resizeDocks({logDock}, {150}, Qt::Vertical);
}

void Workspace::setupMenus()
{
    auto *file = menu("File");
    auto *fresh = action("New", [this] { newProject(); });
    fresh->setShortcut(QKeySequence::New);
    auto *open = action("Open", [this] { openProject(); });
    open->setShortcut(QKeySequence::Open);
    auto *save = action("Save", [this] { saveProject(); });
    save->setShortcut(QKeySequence::Save);
    file->addActions({fresh, open, save});
    file->addSeparator();
    file->addAction(action("Quit", [this] { close(); }));
    auto *generation = menu("Generation");
    auto *generate = action("Generate", [] {});
    generate->setEnabled(false);
    bind("Backend or Python environment not found.", [generate](const QString &s) { generate->setToolTip(s); });
    generation->addAction(generate);
    auto *engine = menu("Engine");
    engine->addAction(action("ACE-Step repository", [this] { chooseRepository(); }));
    engine->addAction(action("Refresh models", [this] { refreshModels(); }));
    auto *view = menu("View");
    auto *bar = addToolBar("Workspace");
    bar->setObjectName("workspaceToolbar");
    bind("Workspace", [bar](const QString &s) { bar->setWindowTitle(s); });
    bar->addActions({fresh, open, save});
    bar->addSeparator();
    for (auto *item : {libraryDock, queueDock, trackDock, advancedDock, logDock}) {
        view->addAction(item->toggleViewAction());
        if (item != logDock) {
            auto *show = new QAction(this);
            show->setText(item->windowTitle());
            connect(item, &QDockWidget::windowTitleChanged, show, &QAction::setText);
            connect(show, &QAction::triggered, item, [item] { item->show(); item->raise(); });
            bar->addAction(show);
        }
    }
    auto *spacer = new QWidget;
    spacer->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred);
    bar->addWidget(spacer);
    bar->addAction(generate);
    view->addSeparator();
    view->addAction(action("Reset layout", [this] { resetLayout(); }));
    auto *languages = view->addMenu(QString{});
    bind("Language", [languages](const QString &s) { languages->setTitle(s); });
    auto *languageGroup = new QActionGroup(this);
    for (const auto &[name, code] : {std::pair{"English", "en"}, {"Türkçe", "tr"}, {"Azərbaycan dili", "az"}}) {
        auto *item = action(QString::fromUtf8(name), [this, code] { setLanguage(QString::fromLatin1(code)); });
        item->setCheckable(true);
        item->setChecked(languageCode == QString::fromLatin1(code));
        languageGroup->addAction(item);
        languages->addAction(item);
    }
    auto *themes = view->addMenu(QString{});
    bind("Theme", [themes](const QString &s) { themes->setTitle(s); });
    auto *themeGroup = new QActionGroup(this);
    for (const auto &[name, mode] : {std::pair{"Dark Gold", "dark"}, {"Light", "light"}, {"System", "system"}}) {
        auto *item = action(QString::fromLatin1(name), [this, mode] { setTheme(QString::fromLatin1(mode)); });
        item->setCheckable(true);
        item->setChecked(settings.value("theme", "dark").toString() == QString::fromLatin1(mode));
        themeGroup->addAction(item);
        themes->addAction(item);
    }
    auto *help = menu("Help");
    help->addAction(action("About", [this] {
        QMessageBox::about(this, windowTitle(), windowTitle() + "\n" + qApp->applicationVersion() + " (dev)");
    }));
    auto *status = new QLabel;
    bind("Model not loaded", [status](const QString &s) { status->setText(s); });
    statusBar()->addPermanentWidget(status);
}

QJsonObject Workspace::project() const
{
    QJsonObject result{{"title", title->text()}, {"caption", caption->toPlainText()},
                       {"lyrics", lyrics->toPlainText()}, {"instrumental", instrumental->isChecked()}};
    for (auto it = fields.cbegin(); it != fields.cend(); ++it) {
        auto *widget = it.value();
        if (auto *combo = qobject_cast<QComboBox *>(widget)) result.insert(it.key(), combo->currentData().toString());
        else if (auto *spin = qobject_cast<QSpinBox *>(widget)) result.insert(it.key(), spin->value());
        else if (auto *spin = qobject_cast<QDoubleSpinBox *>(widget)) result.insert(it.key(), spin->value());
        else if (auto *check = qobject_cast<QCheckBox *>(widget)) result.insert(it.key(), check->isChecked());
        else if (auto *line = qobject_cast<QLineEdit *>(widget)) result.insert(it.key(), line->text());
    }
    return result;
}

void Workspace::applyProject(const QJsonObject &value)
{
    title->setText(value.value("title").toString());
    caption->setPlainText(value.value("caption").toString());
    lyrics->setPlainText(value.value("lyrics").toString());
    instrumental->setChecked(value.value("instrumental").toBool());
    for (const auto &entry : schema) {
        const auto spec = entry.toObject();
        const auto key = spec.value("key").toString();
        auto *widget = fields.value(key);
        auto data = value.value(key);
        if (data.isUndefined()) data = spec.value("default");
        if (auto *combo = qobject_cast<QComboBox *>(widget)) {
            auto index = combo->findData(data.toString());
            if (key == "model" && index < 0 && !data.toString().isEmpty()) {
                combo->addItem(data.toString(), data.toString());
                combo->setItemData(combo->count()-1, data.toString(), Qt::UserRole + 1);
                index = combo->count()-1;
            }
            const auto fallback = combo->findData(spec.value("default").toString());
            combo->setCurrentIndex(index >= 0 ? index : qMax(0, fallback));
        } else if (auto *spin = qobject_cast<QSpinBox *>(widget)) spin->setValue(data.toInt(spec.value("default").toInt()));
        else if (auto *spin = qobject_cast<QDoubleSpinBox *>(widget)) spin->setValue(data.toDouble(spec.value("default").toDouble()));
        else if (auto *check = qobject_cast<QCheckBox *>(widget)) check->setChecked(data.toBool(spec.value("default").toBool()));
        else if (auto *line = qobject_cast<QLineEdit *>(widget)) line->setText(data.toString(spec.value("default").toString()));
    }
}

void Workspace::newProject()
{
    if (QMessageBox::question(this, windowTitle(), trKey("Discard current draft?")) == QMessageBox::Yes)
        applyProject({});
}

void Workspace::openProject()
{
    const auto path = QFileDialog::getOpenFileName(this, trKey("Open"), QString{}, "JSON (*.json)");
    if (path.isEmpty()) return;
    const auto doc = QJsonDocument::fromJson(readFile(path));
    if (!doc.isObject()) {
        QMessageBox::warning(this, windowTitle(), trKey("Invalid project"));
        return;
    }
    if (QMessageBox::question(this, windowTitle(), trKey("Discard current draft?")) == QMessageBox::Yes)
        applyProject(doc.object());
}

void Workspace::saveProject()
{
    const auto path = QFileDialog::getSaveFileName(this, trKey("Save"), QString{}, "JSON (*.json)");
    if (path.isEmpty()) return;
    QSaveFile file(path);
    const auto bytes = QJsonDocument(project()).toJson();
    if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
        QMessageBox::warning(this, windowTitle(), trKey("Could not save file."));
    else statusBar()->showMessage(trKey("Saved"), 3000);
}

void Workspace::closeEvent(QCloseEvent *event)
{
    settings.setValue("draft", QJsonDocument(project()).toJson(QJsonDocument::Compact));
    settings.setValue("geometry", saveGeometry());
    settings.setValue("workspace-v1", saveState(1));
    QMainWindow::closeEvent(event);
}

bool Workspace::smokeTest()
{
    resetLayout();
    if (schema.isEmpty() || fields.size() != schema.size()) return false;
    if (!tabifiedDockWidgets(libraryDock).contains(trackDock) ||
        dockWidgetArea(logDock) != Qt::BottomDockWidgetArea) return false;
    title->setText("I Divini Sette");
    caption->setPlainText("Dark synthwave");
    lyrics->setPlainText("Prima del tempo");
    auto snapshot = project();
    snapshot.insert("bpm", 122);
    snapshot.insert("vocal_language", "it");
    snapshot.insert("model", "acestep-v15-sft");
    applyProject(snapshot);
    for (const auto &code : {"tr", "az", "en"}) {
        setLanguage(QString::fromLatin1(code));
        if (dictionary.isEmpty() || project() != snapshot) return false;
    }
    setTheme("light");
    if (qApp->styleSheet().isEmpty()) return false;
    setTheme("dark");
    if (qApp->styleSheet().isEmpty()) return false;
    setTheme("system");
    return qApp->styleSheet().isEmpty();
}
