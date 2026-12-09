#include "workspace.h"
#include "audio_library.h"
#include "audio_player.h"
#include "hardware_monitor.h"
#include "model_catalog.h"
#include <QtWidgets>
#include <QJsonDocument>
#include <QSaveFile>
#include <QLocale>
#include <QDir>
#include <QFileInfo>
#include <QSignalBlocker>
#include <utility>
#include <QStandardPaths>
#include <QUuid>
#include <QDateTime>
#include <QTimer>
#include <QProcessEnvironment>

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
    if (auto *model=qobject_cast<QComboBox *>(fields.value("model")))
        connect(model,qOverload<int>(&QComboBox::activated),this,[this]{
            updateModelTooltip();
            if(settings.value("auto-model-defaults",true).toBool())applyModelDefaults();
        });
    setupWorker();
    setupLibrary();
    setupHardwareMonitor();
    refreshModels();
    setTheme(settings.value("theme", "dark").toString());
    applyGeneralSettings();
    const auto draft = settings.value("restore-draft", true).toBool() ?
        QJsonDocument::fromJson(settings.value("draft").toByteArray()).object() : QJsonObject{};
    applyProject(draft);
    if (draft.isEmpty() && settings.value("auto-model-defaults",true).toBool()) applyModelDefaults();
    if (settings.value("restore-layout",true).toBool()) {
        restoreGeometry(settings.value("geometry").toByteArray());
        if (!restoreState(settings.value("workspace-v1").toByteArray(),1)) resetLayout();
    } else resetLayout();
    updateSummary();
    updateModelTooltip();
}

Workspace::~Workspace() = default;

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
    for(auto *item:findChildren<QAction *>())
        if(item->property("languageCode").isValid()) item->setChecked(item->property("languageCode").toString()==languageCode);
    for (const auto &[key, setter] : bindings) setter(trKey(key));
    if (audioPlayer) audioPlayer->translate(trKey("Play / pause"), trKey("Stop"), trKey("No track selected"), trKey("Volume"));
    updateSummary();
    if (queueTable) {
        for (int row = 0; row < queueTable->rowCount(); ++row) {
            auto *item = queueTable->item(row, 1);
            if (item) item->setText(trKey(item->data(Qt::UserRole).toString()));
        }
    }
    for (auto *widget : std::as_const(fields)) {
        if (auto *combo = qobject_cast<QComboBox *>(widget)) {
            QSignalBlocker blocker(combo);
            for (int i = 0; i < combo->count(); ++i)
                combo->setItemText(i, trKey(combo->itemData(i, Qt::UserRole + 1).toString()));
        }
    }
    updateModelTooltip();
}

void Workspace::updateSummary()
{
    if (!summaryLabel || !fields.contains("model")) return;
    const auto *model = qobject_cast<QComboBox *>(fields.value("model"));
    const auto *duration = qobject_cast<QSpinBox *>(fields.value("audio_duration"));
    const auto *batch = qobject_cast<QSpinBox *>(fields.value("batch_size"));
    const auto *steps = qobject_cast<QSpinBox *>(fields.value("inference_steps"));
    if (!model || !duration || !batch || !steps) return;
    const auto engine=engineSettings();
    const auto modelId=model->currentData().toString().isEmpty()?engine.value("config").toString():model->currentData().toString();
    const auto dit=modelDefaults(modelId);
    const auto lm=modelDefaults(engine.value("lm").toString());
    QString ditLabel=modelId;
    if(!dit.nominal.isEmpty())ditLabel+=" ("+dit.nominal+")";
    QString lmLabel=engine.value("init_llm").toBool()?lm.id:trKey("Off");
    if(engine.value("init_llm").toBool()&&!lm.nominal.isEmpty())lmLabel+=" ("+lm.nominal+")";
    summaryLabel->setText(QString("%1  ·  LM: %2  ·  %3  ·  %4 %5  ·  %6 %7")
        .arg(ditLabel,lmLabel,
             duration->value() == 0 ? trKey("Auto") : QString::number(duration->value()) + " " + trKey("seconds"),
             QString::number(batch->value()), trKey("variants"), QString::number(steps->value()), trKey("steps")));
}

void Workspace::applyProfile(const QString &id)
{
    auto snapshot = project();
    const bool base = id == "base", low = id == "low";
    snapshot.insert("model", base ? QString("acestep-v15-base") : QString("acestep-v15-turbo"));
    snapshot.insert("inference_steps", base ? 50 : 8);
    snapshot.insert("guidance_scale", base ? 7.0 : 1.0);
    snapshot.insert("shift", base ? 1.0 : 3.0);
    snapshot.insert("use_adg", false);
    snapshot.insert("timesteps", "");
    snapshot.insert("infer_method", "ode");
    snapshot.insert("batch_size", 1);
    snapshot.insert("thinking", !low);
    if (low) {
        for (const auto *key : {"use_format", "use_cot_metas", "use_cot_caption", "use_cot_language"}) snapshot.insert(key, false);
    }
    applyProject(snapshot);
    updateSummary();
}

void Workspace::setupHardwareMonitor()
{
    if (QCoreApplication::arguments().contains("--smoke-test")) return;
    hardwareMonitor = new HardwareMonitor(this, [this](const HardwareSample &s) {
        QStringList fields;
        if (s.gpuUtilization >= 0)
            fields << QString("GPU 0: %1% · VRAM %2/%3 MiB").arg(s.gpuUtilization).arg(s.vramUsedMiB).arg(s.vramTotalMiB);
        if (s.ramTotalMiB > 0 && s.ramAvailableMiB >= 0)
            fields << QString("RAM %1/%2 MiB").arg(s.ramTotalMiB-s.ramAvailableMiB).arg(s.ramTotalMiB);
        hardwareLabel->setText(fields.join("  |  "));
        hardwareLabel->setToolTip(s.gpuName);
        const auto engine=active.value("engine").toObject();
        const bool adaptive=engine.value("memory_mode").toString()=="adaptive";
        const auto configured=adaptive?engine.value("desktop_ram_reserve_mib").toInt():settings.value("desktop-ram-reserve",0).toInt();
        const auto reserve=configured>0?qMax(qint64(1024),qint64(configured)):qBound(qint64(2048),qint64(s.ramTotalMiB*15/100),qint64(8192));
        const auto emergency=qBound(qint64(768),qint64(reserve/2),qint64(2048));
        const bool critical = s.ramAvailableMiB >= 0 && (adaptive ?
            s.ramAvailableMiB < emergency :
            (s.ramAvailableMiB < 768 && s.swapAvailableMiB >= 0 && s.swapAvailableMiB < 1024));
        const bool idle=active.isEmpty() && idleAdaptive && worker && workerReady && !workerStopping;
        idlePressureSamples=idle && s.ramAvailableMiB>=0 && s.ramAvailableMiB<reserve ? idlePressureSamples+1:0;
        const auto timeout=settings.value("desktop-idle-seconds",120).toInt();
        if(idle && (idlePressureSamples>=3 || (timeout>0 && idleSinceMs>0 &&
                   QDateTime::currentMSecsSinceEpoch()-idleSinceMs>=qint64(timeout)*1000))){
            idlePressureSamples=0;idleSinceMs=0;
            writeLog(trKey("Idle model cache released to protect desktop resources."));
            stopWorker();
        }
        pressureSamples = critical && !active.isEmpty() ? pressureSamples + 1 : 0;
        if (pressureSamples >= 3) {
            pressureSamples = 0;
            paused = true;
            stopWorker();
            finishJob("Failed", trKey("Critical system memory pressure. Inference stopped."));
        }
    });
    hardwareMonitor->start();
}

void Workspace::setTheme(const QString &mode)
{
    const auto effective = (mode == "dark" || mode == "light") ? mode : QString("system");
    // Restore the original platform palette before applying a new theme.
    static const QPalette nativePalette = qApp->palette();
    qApp->setStyleSheet({});
    QPalette palette = nativePalette;
    if (effective != "system") {
        const auto colors = QJsonDocument::fromJson(readFile(":/studio/styles/palette.json")).object().value(effective).toObject();
        const auto color = [&colors](const char *key) { return QColor(colors.value(key).toString()); };
        palette.setColor(QPalette::Window, color("bg"));
        palette.setColor(QPalette::WindowText, color("text"));
        palette.setColor(QPalette::Base, color("field"));
        palette.setColor(QPalette::AlternateBase, color("panel"));
        palette.setColor(QPalette::Text, color("text"));
        palette.setColor(QPalette::Button, color("raised"));
        palette.setColor(QPalette::ButtonText, color("text"));
        palette.setColor(QPalette::Highlight, color("selected"));
        palette.setColor(QPalette::HighlightedText, color("text"));
        palette.setColor(QPalette::ToolTipBase, color("raised"));
        palette.setColor(QPalette::ToolTipText, color("text"));
        palette.setColor(QPalette::PlaceholderText, color("muted"));
        palette.setColor(QPalette::Link, color("accent"));
        for (auto role : {QPalette::WindowText, QPalette::Text, QPalette::ButtonText})
            palette.setColor(QPalette::Disabled, role, color("disabled"));
    }
    qApp->setPalette(palette);
    qApp->setStyleSheet(effective == "system" ? QString{} :
        QString::fromUtf8(readFile(":/studio/styles/" + effective + ".qss")));
    settings.setValue("theme", effective);
    for(auto *item:findChildren<QAction *>())
        if(item->property("themeMode").isValid()) item->setChecked(item->property("themeMode").toString()==effective);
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
    auto *header = new QHBoxLayout;
    header->addWidget(heading);
    header->addStretch();
    inputMode = new QComboBox;
    inputMode->addItem(trKey("Manual"), "manual");
    inputMode->addItem(trKey("Song from idea"), "idea");
    bind("Manual", [this](const QString &s) { inputMode->setItemText(0, s); });
    bind("Song from idea", [this](const QString &s) { inputMode->setItemText(1, s); });
    header->addWidget(inputMode);
    layout->addLayout(header);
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
    summaryLabel = new QLabel;
    summaryLabel->setObjectName("summaryLabel");
    summaryLabel->setWordWrap(true);
    layout->addWidget(summaryLabel);
    setCentralWidget(editor);
}

QWidget *Workspace::parameterPage(const QString &group)
{
    auto *body = new QWidget;
    auto *form = new QFormLayout(body);
    form->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
    form->setRowWrapPolicy(QFormLayout::WrapLongRows);
    form->setLabelAlignment(Qt::AlignLeft | Qt::AlignVCenter);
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
            combo->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon);
            combo->setMinimumContentsLength(12);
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
    if (group == "source") {
        auto addPath = [&](const QString &key, QLineEdit *&target) {
            auto *label = new QLabel;
            bind(key, [label](const QString &s) { label->setText(s); });
            auto *row = new QWidget;
            auto *layout = new QHBoxLayout(row);
            layout->setContentsMargins(0, 0, 0, 0);
            target = new QLineEdit(row);
            layout->addWidget(target, 1);
            auto *button = new QPushButton(row);
            bind("Browse…", [button](const QString &s) { button->setText(s); });
            auto *edit = target;
            connect(button, &QPushButton::clicked, this, [this, edit, key] {
                auto path = QFileDialog::getOpenFileName(this, trKey(key), edit->text(),
                    "Audio (*.wav *.mp3 *.flac *.ogg *.opus *.m4a);;All files (*)");
                if (!path.isEmpty()) edit->setText(path);
            });
            label->setBuddy(target);
            layout->addWidget(button);
            form->addRow(label, row);
        };
        addPath("Source audio", sourceAudio);
        addPath("Reference audio", referenceAudio);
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
    auto *search = librarySearch = new QLineEdit;
    bind("Search library…", [search](const QString &s) { search->setPlaceholderText(s); });
    libraryLayout->addWidget(search);
    auto *list = libraryTable = makeTable(4);
    const QStringList columns{"Track", "Format", "Date", "BPM"};
    for (int i = 0; i < columns.size(); ++i) {
        list->setHorizontalHeaderItem(i, new QTableWidgetItem);
        bind(columns[i], [list, i](const QString &s) { list->horizontalHeaderItem(i)->setText(s); });
    }
    libraryLayout->addWidget(list);
    list->setSelectionMode(QAbstractItemView::SingleSelection);
    list->horizontalHeader()->setSectionResizeMode(1, QHeaderView::ResizeToContents);
    list->horizontalHeader()->setSectionResizeMode(2, QHeaderView::ResizeToContents);
    list->horizontalHeader()->setSectionResizeMode(3, QHeaderView::ResizeToContents);
    auto *controls = new QHBoxLayout;
    for (const auto &entry : {std::pair<QString, void (Workspace::*)()>{"Play", &Workspace::playSelected}, {"Restore settings", &Workspace::restoreSelected}, {"Export", &Workspace::exportSelected}}) {
        auto *button = new QPushButton;
        bind(entry.first, [button](const QString &s) { button->setText(s); });
        connect(button, &QPushButton::clicked, this, entry.second);
        controls->addWidget(button);
    }
    controls->addStretch();
    libraryLayout->addLayout(controls);
    connect(search, &QLineEdit::textChanged, this, [this] { refreshLibrary(); });
    connect(list, &QTableWidget::itemDoubleClicked, this, [this] { playSelected(); });
    libraryDock = dock("Library", "libraryDock", library, Qt::RightDockWidgetArea);
    auto *queue = queueTable = makeTable(2);
    for (int i = 0; i < 2; ++i) {
        queue->setHorizontalHeaderItem(i, new QTableWidgetItem);
        bind(i == 0 ? "Track" : "Status", [queue, i](const QString &s) { queue->horizontalHeaderItem(i)->setText(s); });
    }
    queue->setSelectionMode(QAbstractItemView::SingleSelection);
    auto *queueBody = new QWidget;
    auto *queueLayout = new QVBoxLayout(queueBody);
    queueLayout->addWidget(queue);
    auto *queueControls = new QHBoxLayout;
    retryButton = new QPushButton;
    removeButton = new QPushButton;
    auto *resume = new QPushButton;
    bind("Retry", [this](const QString &s) { retryButton->setText(s); });
    bind("Remove", [this](const QString &s) { removeButton->setText(s); });
    bind("Resume", [resume](const QString &s) { resume->setText(s); });
    connect(retryButton, &QPushButton::clicked, this, [this] { retrySelectedJob(); });
    connect(removeButton, &QPushButton::clicked, this, [this] { removeSelectedJob(); });
    connect(resume, &QPushButton::clicked, this, [this] { paused = false; startNext(); updateQueueActions(); });
    connect(queue, &QTableWidget::itemSelectionChanged, this, [this] { updateQueueActions(); });
    queueControls->addWidget(retryButton);
    queueControls->addWidget(removeButton);
    queueControls->addWidget(resume);
    queueControls->addStretch();
    queueLayout->addLayout(queueControls);
    queueDock = dock("Queue", "queueDock", queueBody, Qt::RightDockWidgetArea);
    trackDock = dock("Track settings", "trackDock", parameterPage("track"), Qt::RightDockWidgetArea);
    auto *tabs = advancedTabs = new QTabWidget;
    tabs->addTab(parameterPage("dit"), "DiT");
    tabs->addTab(parameterPage("lm"), "5Hz LM");
    tabs->addTab(parameterPage("source"), QString{});
    bind("Source", [tabs](const QString &s) { tabs->setTabText(2, s); });
    advancedDock = dock("Advanced settings", "advancedDock", tabs, Qt::RightDockWidgetArea);
    auto *log = engineLog = new QPlainTextEdit;
    log->setMaximumBlockCount(5000);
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
    for (const auto &model : scanModels(checkpoints.absolutePath()))
        if (model.family=="DiT" && model.complete) add(model.id, model.id);
    // Preserve a project model identifier even if its checkpoint is absent.
    // The inference backend will validate availability before executing a job.
    if (!selected.isEmpty() && combo->findData(selected) < 0) add(selected, selected);
    combo->setCurrentIndex(qMax(0, combo->findData(selected)));
    updateSummary();
}

void Workspace::updateModelTooltip()
{
    auto *combo=qobject_cast<QComboBox *>(fields.value("model"));
    if(!combo)return;
    const auto id=combo->currentData().toString();
    const auto m=modelDefaults(id.isEmpty()?engineSettings().value("config").toString():id);
    combo->setToolTip(m.known?QString("%1 · %2 · %3: %4 · CFG: %5 · Shift: %6")
        .arg(m.id,m.nominal,trKey("Steps")).arg(m.steps).arg(m.cfg).arg(m.shift):m.id);
    for(const auto *key:{"guidance_scale","use_adg","cfg_interval_start","cfg_interval_end"})
        if(auto *field=fields.value(key)){
            field->setEnabled(!m.turbo);
            field->setToolTip(m.turbo?trKey("Turbo uses distilled guidance; this setting is inactive."):QString{});
        }
}
void Workspace::applyModelDefaults()
{
    auto *combo=qobject_cast<QComboBox *>(fields.value("model"));
    if(!combo)return;
    const auto id=combo->currentData().toString();
    const auto m=modelDefaults(id.isEmpty()?engineSettings().value("config").toString():id);
    if(!m.known||m.family!="DiT")return;
    auto snapshot=project();
    snapshot.insert("inference_steps",m.steps);snapshot.insert("guidance_scale",m.cfg);
    snapshot.insert("shift",m.shift);snapshot.insert("use_adg",false);
    snapshot.insert("cfg_interval_start",0);snapshot.insert("cfg_interval_end",1);
    snapshot.insert("timesteps","");
    snapshot.insert("infer_method","ode");
    applyProject(snapshot);updateModelTooltip();
}
void Workspace::showModelManager()
{
    const auto models=scanModels(QDir(engineSettings().value("repo").toString()).filePath("checkpoints"));
    QDialog dialog(this);dialog.setWindowTitle(trKey("Model manager"));dialog.resize(960,580);
    auto *layout=new QVBoxLayout(&dialog);
    auto *search=new QLineEdit;search->setPlaceholderText(trKey("Search models"));layout->addWidget(search);
    auto *table=makeTable(6);table->setSelectionMode(QAbstractItemView::SingleSelection);
    table->setHorizontalHeaderLabels({trKey("Model"),trKey("Type"),trKey("Parameters"),trKey("Status"),trKey("Weights"),trKey("Steps")});
    for(int i=1;i<6;++i)table->horizontalHeader()->setSectionResizeMode(i,QHeaderView::ResizeToContents);
    layout->addWidget(table,2);
    auto *details=new QPlainTextEdit;details->setReadOnly(true);layout->addWidget(details,1);
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close);
    buttons->button(QDialogButtonBox::Close)->setText(trKey("Close"));
    auto *select=buttons->addButton(trKey("Use selected model"),QDialogButtonBox::ActionRole);
    select->setEnabled(false);layout->addWidget(buttons);
    const auto selected=[&]()->int{auto *item=table->item(table->currentRow(),0);return item?item->data(Qt::UserRole).toInt():-1;};
    const auto fill=[&]{
        table->setRowCount(0);
        for(int i=0;i<models.size();++i){
            const auto &m=models[i];if(!m.id.contains(search->text(),Qt::CaseInsensitive))continue;
            const int row=table->rowCount();table->insertRow(row);
            auto *item=new QTableWidgetItem(m.id);item->setData(Qt::UserRole,i);table->setItem(row,0,item);
            const QStringList cells{m.family,m.nominal.isEmpty()?QString("—"):m.nominal,
                trKey(m.complete?"Structurally valid":m.installed?"Incomplete checkpoint":"Not installed"),
                m.complete?QString::number(m.bytes/1073741824.0,'f',2)+" GiB":QString("—"),
                m.steps?QString::number(m.steps):QString("—")};
            for(int j=0;j<cells.size();++j)table->setItem(row,j+1,new QTableWidgetItem(cells[j]));
        }
        if(table->rowCount())table->selectRow(0);else{details->clear();select->setEnabled(false);}
    };
    connect(table,&QTableWidget::itemSelectionChanged,&dialog,[&]{
        int i=selected();if(i<0||i>=models.size()){details->clear();select->setEnabled(false);return;}
        const auto &m=models[i];select->setEnabled(m.complete);
        QStringList lines{m.id,trKey("Parameters")+": "+(m.nominal.isEmpty()?QString("—"):m.nominal)};
        if(m.complete)lines<<trKey("Stored tensor elements")+": "+QString::number(m.elements)
            <<trKey("Tensor count")+": "+QString::number(m.tensors)<<trKey("Weight dtype")+": "+m.dtypes.join(", ");
        if(m.known&&m.family=="DiT"){
            lines<<trKey("Recommended starting settings")+QString(": %1=%2, CFG=%3, Shift=%4, ODE").arg(trKey("Steps")).arg(m.steps).arg(m.cfg).arg(m.shift);
            lines<<trKey("Supported tasks")+": text2music, cover, repaint"+(m.base?QString(", extract, lego, complete"):QString{});
        }else if(m.family=="LM")lines<<trKey("Recommended starting settings")+": Temperature 0.85, LM CFG 2.5, Top K 0, Top P 0.9";
        for(const auto *key:{"model_type","hidden_size","num_hidden_layers","num_attention_heads","intermediate_size"})
            if(m.config.contains(key))lines<<QString(key)+": "+m.config.value(key).toVariant().toString();
        lines<<trKey("Structural validation is not a checksum or a GPU compatibility test.");
        details->setPlainText(lines.join('\n'));
    });
    connect(search,&QLineEdit::textChanged,&dialog,fill);
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    connect(select,&QPushButton::clicked,&dialog,[&]{
        const int i=selected();if(i<0||!models[i].complete)return;
        const auto &m=models[i];
        if(m.family=="LM")settings.setValue("ace-lm",m.id);
        else{auto snapshot=project();snapshot.insert("model",m.id);applyProject(snapshot);
            if(settings.value("auto-model-defaults",true).toBool())applyModelDefaults();}
        updateSummary();updateModelTooltip();dialog.accept();
    });
    fill();dialog.exec();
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
    file->addAction(action("Import legacy history", [this] { importHistory(); }));
    auto *preferences=action("Application settings", [this] { showGeneralSettings(); });
    preferences->setShortcut(QKeySequence::Preferences);
    file->addAction(preferences);
    file->addSeparator();
    file->addAction(action("Quit", [this] { close(); }));
    auto *generation = menu("Generation");
    auto *generate = action("Generate", [this] { enqueue(); });
    generation->addAction(generate);
    cancelAction = action("Cancel", [this] { cancelJob(); });
    resumeAction = action("Resume", [this] { paused = false; startNext(); updateQueueActions(); });
    generation->addAction(cancelAction);
    generation->addAction(resumeAction);
    generation->addAction(action("Direct DiT (LM off)", [this] {
        for (const auto *key : {"thinking", "use_format", "use_cot_metas", "use_cot_caption", "use_cot_language"})
            if (auto *check = qobject_cast<QCheckBox *>(fields.value(key))) check->setChecked(false);
    }));
    auto *engine = menu("Engine");
    engine->addAction(action("ACE-Step repository", [this] { chooseRepository(); }));
    engine->addAction(action("Refresh models", [this] { refreshModels(); }));
    engine->addAction(action("Model manager", [this] { showModelManager(); }));
    engine->addAction(action("Apply model defaults", [this] { applyModelDefaults(); }));
    engine->addAction(action("Engine settings", [this] { chooseEngineSettings(); }));
    engine->addAction(action("Unload model", [this] {
        if (!active.isEmpty()) {
            statusBar()->showMessage(trKey("Engine busy"), 4000);
            return;
        }
        stopWorker();
    }));
    auto *view = menu("View");
    auto *bar = addToolBar("Workspace");
    bar->setObjectName("workspaceToolbar");
    bind("Workspace", [bar](const QString &s) { bar->setWindowTitle(s); });
    fresh->setIcon(style()->standardIcon(QStyle::SP_FileIcon));
    open->setIcon(style()->standardIcon(QStyle::SP_DialogOpenButton));
    save->setIcon(style()->standardIcon(QStyle::SP_DialogSaveButton));
    bar->setToolButtonStyle(Qt::ToolButtonTextBesideIcon);
    bar->setIconSize(QSize(18, 18));
    bar->addActions({fresh, open, save});
    bar->addSeparator();
    auto *profiles = new QMenu(bar);
    for (const auto &entry : {std::pair<QString,QString>{"Balanced", "balanced"}, {"Low memory", "low"}, {"Base / detailed", "base"}})
        profiles->addAction(action(entry.first, [this, id=entry.second] { applyProfile(id); }));
    auto *profileButton = new QToolButton(bar);
    bind("Profile", [profileButton](const QString &s) { profileButton->setText(s); });
    profileButton->setMenu(profiles);
    profileButton->setPopupMode(QToolButton::InstantPopup);
    bar->addWidget(profileButton);
    auto *inputs = new QMenu(bar);
    inputs->addAction(action("Direct DiT (LM off)", [this] {
        for (const auto *key : {"thinking", "use_format", "use_cot_metas", "use_cot_caption", "use_cot_language"})
            if (auto *check = qobject_cast<QCheckBox *>(fields.value(key))) check->setChecked(false);
    }));
    inputs->addAction(action("Source", [this] { showSource(); }));
    auto *inputButton = new QToolButton(bar);
    bind("Input tools", [inputButton](const QString &s) { inputButton->setText(s); });
    inputButton->setMenu(inputs);
    inputButton->setPopupMode(QToolButton::InstantPopup);
    bar->addWidget(inputButton);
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
    bar->addAction(cancelAction);
    auto *generateButton = new QPushButton;
    generateButton->setObjectName("generateButton");
    bind("Generate", [generateButton](const QString &s) { generateButton->setText(s); });
    connect(generateButton, &QPushButton::clicked, generate, &QAction::trigger);
    bar->addWidget(generateButton);
    view->addSeparator();
    view->addAction(action("Reset layout", [this] { resetLayout(); }));
    auto *languages = view->addMenu(QString{});
    bind("Language", [languages](const QString &s) { languages->setTitle(s); });
    auto *languageGroup = new QActionGroup(this);
    for (const auto &[name, code] : {std::pair{"English", "en"}, {"Türkçe", "tr"}, {"Azərbaycan dili", "az"}}) {
        auto *item = action(QString::fromUtf8(name), [this, code] { setLanguage(QString::fromLatin1(code)); });
        item->setCheckable(true);
        item->setProperty("languageCode",QString::fromLatin1(code));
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
        item->setProperty("themeMode",QString::fromLatin1(mode));
        item->setChecked(settings.value("theme", "dark").toString() == QString::fromLatin1(mode));
        themeGroup->addAction(item);
        themes->addAction(item);
    }
    auto *help = menu("Help");
    help->addAction(action("About", [this] {
        QMessageBox::about(this, windowTitle(), windowTitle() + "\n" + qApp->applicationVersion() + " (dev)");
    }));
    progress = new QProgressBar;
    progress->setRange(0, 100);
    progress->setMaximumWidth(160);
    progress->setVisible(false);
    statusBar()->addPermanentWidget(progress);
    hardwareLabel = new QLabel;
    hardwareLabel->setObjectName("hardwareLabel");
    statusBar()->addPermanentWidget(hardwareLabel);
    statusBar()->showMessage(trKey("Ready"));
    updateQueueActions();
    for (auto *widget : std::as_const(fields)) {
        if (auto *combo = qobject_cast<QComboBox *>(widget))
            connect(combo, qOverload<int>(&QComboBox::currentIndexChanged), this, [this] { updateSummary(); });
        else if (auto *spin = qobject_cast<QSpinBox *>(widget))
            connect(spin, qOverload<int>(&QSpinBox::valueChanged), this, [this] { updateSummary(); });
    }
}

QJsonObject Workspace::project() const
{
    QJsonObject result{{"title", title->text()}, {"caption", caption->toPlainText()},
                       {"lyrics", lyrics->toPlainText()}, {"instrumental", instrumental->isChecked()}};
    result.insert("input_mode", inputMode->currentData().toString());
    result.insert("source", sourceAudio->text());
    result.insert("reference", referenceAudio->text());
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
    inputMode->setCurrentIndex(qMax(0, inputMode->findData(value.value("input_mode").toString())));
    sourceAudio->setText(value.value("source").toString());
    referenceAudio->setText(value.value("reference").toString());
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
    updateModelTooltip();
    updateSummary();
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
    if ((!active.isEmpty() || !pending.isEmpty()) &&
        QMessageBox::question(this, windowTitle(), trKey(!active.isEmpty() ? "Cancel active inference?" : "Discard waiting jobs?")) != QMessageBox::Yes) {
        event->ignore();
        return;
    }
    closing = true;
    if (worker->state() != QProcess::NotRunning) {
        worker->kill();
        worker->waitForFinished(2000);
    }
    if(settings.value("restore-draft",true).toBool())
        settings.setValue("draft", QJsonDocument(project()).toJson(QJsonDocument::Compact));
    else settings.remove("draft");
    if(settings.value("restore-layout",true).toBool()) {
        settings.setValue("geometry", saveGeometry());
        settings.setValue("workspace-v1", saveState(1));
    } else { settings.remove("geometry");settings.remove("workspace-v1"); }
    QMainWindow::closeEvent(event);
}


QJsonObject Workspace::engineSettings() const
{
    return {
        {"repo", settings.value("ace-repository", QDir::homePath()+"/AI/music/ACE-Step-1.5").toString()},
        {"env", settings.value("ace-env", QDir::homePath()+"/AI/.envs/ace").toString()},
        {"config", settings.value("ace-dit", "acestep-v15-turbo").toString()},
        {"lm", settings.value("ace-lm", "acestep-5Hz-lm-0.6B").toString()},
        {"device", settings.value("ace-device", "auto").toString()},
        {"backend", "pt"},
        {"memory_mode", settings.value("ace-memory", "adaptive").toString()},
        {"placement_policy", settings.value("ace-placement-policy", "auto").toString()},
        {"lifecycle_policy", settings.value("ace-lifecycle-policy", "auto").toString()},
        {"desktop_ram_reserve_mib", settings.value("desktop-ram-reserve", 0).toInt()},
        {"desktop_vram_reserve_mib", settings.value("desktop-vram-reserve", 0).toInt()},
        {"stream_max_blocks", settings.value("ace-stream-blocks", 4).toInt()},
        {"stream_reserve_mib", settings.value("ace-stream-reserve", 1536).toInt()},
        {"stream_budget_mib", settings.value("ace-stream-budget", 0).toInt()},
        {"stream_checkpoint_backing", settings.value("ace-stream-backing", false).toBool()},
        {"quantization", settings.value("ace-quant", "auto").toString()},
        {"init_llm", settings.value("ace-init-lm", true).toBool()},
        {"lm_loader_policy", settings.value("ace-lm-loader-policy", settings.contains("ace-low-memory-lm") && settings.value("ace-low-memory-lm").toBool() ? QString("bf16_host") : QString("auto")).toString()},
        {"offload", true}, {"offload_dit", true}, {"flash", false}, {"oom_retry", true}
    };
}

QString Workspace::outputDirectory() const
{
    const auto music=QStandardPaths::writableLocation(QStandardPaths::MusicLocation);
    const auto fallback=QDir(music.isEmpty()?QDir::homePath():music).filePath("YoungLion Resonance Studio");
    const auto stored=settings.value("output-directory",fallback).toString().trimmed();
    return stored.isEmpty()?fallback:stored;
}
void Workspace::applyGeneralSettings()
{
    static const QFont nativeFont=qApp->font();
    QFont font=nativeFont;
    const auto points=settings.value("font-size",0).toInt();
    if(points>=8&&points<=22)font.setPointSize(points);
    qApp->setFont(font);
    if(engineLog)engineLog->setMaximumBlockCount(qBound(500,settings.value("log-lines",5000).toInt(),50000));
    if(hardwareLabel)hardwareLabel->setVisible(settings.value("show-hardware",true).toBool());
}
void Workspace::showGeneralSettings()
{
    QDialog dialog(this);dialog.setWindowTitle(trKey("Application settings"));dialog.resize(620,440);
    auto *layout=new QVBoxLayout(&dialog);
    auto *tabs=new QTabWidget;layout->addWidget(tabs);
    auto page=[&](const QString &label){
        auto *body=new QWidget;auto *form=new QFormLayout(body);
        form->setRowWrapPolicy(QFormLayout::WrapLongRows);
        form->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
        tabs->addTab(body,trKey(label));return form;
    };
    auto *appearance=page("Appearance");
    auto *lang=new QComboBox;
    lang->addItem("English","en");lang->addItem("Türkçe","tr");lang->addItem("Azərbaycan dili","az");
    lang->setCurrentIndex(qMax(0,lang->findData(languageCode)));appearance->addRow(trKey("Language"),lang);
    auto *theme=new QComboBox;
    theme->addItem(trKey("Dark Gold"),"dark");theme->addItem(trKey("Light"),"light");theme->addItem(trKey("System"),"system");
    theme->setCurrentIndex(qMax(0,theme->findData(settings.value("theme","dark"))));appearance->addRow(trKey("Theme"),theme);
    auto *font=new QSpinBox;font->setRange(0,22);font->setSpecialValueText(trKey("System"));
    font->setValue(settings.value("font-size",0).toInt());appearance->addRow(trKey("Interface font size (pt)"),font);
    auto *workspace=page("Workspace");
    auto checkbox=[&](QFormLayout *form,const QString &label,const QString &key,bool fallback){
        auto *check=new QCheckBox;check->setChecked(settings.value(key,fallback).toBool());form->addRow(trKey(label),check);return check;
    };
    auto *draft=checkbox(workspace,"Restore last draft","restore-draft",true);
    auto *restore=checkbox(workspace,"Restore window layout","restore-layout",true);
    auto *queue=checkbox(workspace,"Open queue on generation","show-queue-on-generate",true);
    auto *defaults=checkbox(workspace,"Apply recommended model settings automatically","auto-model-defaults",true);
    auto *storage=page("Storage");
    auto *output=new QLineEdit(outputDirectory());
    auto *pathRow=new QWidget;auto *pathLayout=new QHBoxLayout(pathRow);pathLayout->setContentsMargins(0,0,0,0);
    pathLayout->addWidget(output,1);auto *browse=new QPushButton(trKey("Browse…"));pathLayout->addWidget(browse);
    storage->addRow(trKey("Output directory"),pathRow);
    connect(browse,&QPushButton::clicked,&dialog,[&]{
        const auto dir=QFileDialog::getExistingDirectory(&dialog,trKey("Output directory"),output->text());
        if(!dir.isEmpty())output->setText(dir);
    });
    auto *diagnostics=page("Diagnostics");
    auto *hardware=checkbox(diagnostics,"Show hardware status","show-hardware",true);
    auto *lines=new QSpinBox;lines->setRange(500,50000);lines->setSingleStep(500);
    lines->setValue(settings.value("log-lines",5000).toInt());diagnostics->addRow(trKey("Engine log line limit"),lines);
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Ok|QDialogButtonBox::Cancel);
    buttons->button(QDialogButtonBox::Ok)->setText(trKey("OK"));buttons->button(QDialogButtonBox::Cancel)->setText(trKey("Cancel"));
    layout->addWidget(buttons);
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    connect(buttons,&QDialogButtonBox::accepted,&dialog,[&]{
        if(!QDir::isAbsolutePath(output->text().trimmed()) || !QDir().mkpath(output->text().trimmed()) ||
           !QFileInfo(output->text().trimmed()).isWritable()){
            QMessageBox::warning(&dialog,dialog.windowTitle(),trKey("Choose a writable absolute output directory."));return;
        }
        if(font->value()>0&&font->value()<8)font->setValue(8);
        dialog.accept();
    });
    if(dialog.exec()!=QDialog::Accepted)return;
    settings.setValue("font-size",font->value());
    settings.setValue("restore-draft",draft->isChecked());settings.setValue("restore-layout",restore->isChecked());
    settings.setValue("show-queue-on-generate",queue->isChecked());settings.setValue("auto-model-defaults",defaults->isChecked());
    settings.setValue("output-directory",QDir::cleanPath(output->text().trimmed()));
    settings.setValue("show-hardware",hardware->isChecked());settings.setValue("log-lines",lines->value());
    if(!draft->isChecked())settings.remove("draft");
    if(!restore->isChecked()){settings.remove("geometry");settings.remove("workspace-v1");}
    setLanguage(lang->currentData().toString());setTheme(theme->currentData().toString());applyGeneralSettings();
    settings.sync();
}

void Workspace::chooseEngineSettings()
{
    const auto engine = engineSettings();
    QDialog dialog(this);
    dialog.setWindowTitle(trKey("Engine settings"));
    dialog.resize(620,680);
    auto *layout=new QVBoxLayout(&dialog);
    auto *scroll=new QScrollArea(&dialog);
    scroll->setWidgetResizable(true);
    auto *body=new QWidget;
    QFormLayout form(body);
    form.setRowWrapPolicy(QFormLayout::WrapLongRows);
    scroll->setWidget(body);
    layout->addWidget(scroll,1);
    auto *environment = new QLineEdit(engine.value("env").toString(), &dialog);
    form.addRow(trKey("Python environment"), environment);
    auto *dit = new QComboBox(&dialog);
    dit->setEditable(true);
    auto *models = qobject_cast<QComboBox *>(fields.value("model"));
    for (int i = 0; i < models->count(); ++i)
        if (!models->itemData(i).toString().isEmpty()) dit->addItem(models->itemData(i).toString());
    dit->setCurrentText(engine.value("config").toString());
    form.addRow(trKey("Default DiT"), dit);
    auto *lm = new QComboBox(&dialog);
    lm->setEditable(true);
    const QDir checkpoints(QDir(engine.value("repo").toString()).filePath("checkpoints"));
    lm->addItems(checkpoints.entryList({"acestep-5Hz-lm-*"}, QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name));
    lm->setCurrentText(engine.value("lm").toString());
    form.addRow(trKey("LM model"), lm);
    auto *device = new QComboBox(&dialog);
    device->addItems({"cuda", "cpu", "auto"});
    device->setCurrentText(engine.value("device").toString());
    form.addRow(trKey("Device"), device);
    auto *mode = new QComboBox(&dialog);
    mode->addItem(trKey("Automatic (adaptive desktop)"), "adaptive");
    mode->addItem(trKey("Legacy automatic"), "auto");
    mode->addItem(trKey("GPU preferred"), "gpu");
    mode->addItem(trKey("GPU priority (stage-wise)"), "gpu_stage");
    mode->addItem(trKey("Safe"), "safe");
    mode->addItem(trKey("Experimental layer streaming"), "stream");
    mode->setCurrentIndex(qMax(0, mode->findData(engine.value("memory_mode").toString())));
    form.addRow(trKey("Memory profile"), mode);
    auto *placement=new QComboBox(&dialog);
    placement->addItem(trKey("Automatic placement"),"auto");
    placement->addItem(trKey("Resident GPU"),"resident");
    placement->addItem(trKey("Stage-wise GPU"),"staged");
    placement->addItem(trKey("GPU block streaming"),"stream");
    placement->addItem(trKey("Hybrid RAM + GPU"),"hybrid");
    placement->addItem(trKey("Sequential LM then DiT (experimental)"),"sequential");
    placement->setCurrentIndex(qMax(0,placement->findData(engine.value("placement_policy").toString())));
    placement->setToolTip(trKey("Hybrid keeps LM and VAE on CPU and runs DiT on GPU. Automatic selects a feasible placement from current memory."));
    form.addRow(trKey("Resource placement"),placement);
    auto *lifecycle=new QComboBox(&dialog);
    lifecycle->addItem(trKey("Automatic lifecycle"),"auto");
    lifecycle->addItem(trKey("Offloading"),"offloading");
    lifecycle->addItem(trKey("Unloading"),"unloading");
    lifecycle->addItem(trKey("Lazy"),"lazy");
    lifecycle->addItem(trKey("Unloading + Lazy"),"unloading_lazy");
    lifecycle->setCurrentIndex(qMax(0,lifecycle->findData(engine.value("lifecycle_policy").toString())));
    lifecycle->setToolTip(trKey("Offloading retains weights, unloading releases them, lazy loads on demand. Experimental independent component modes require compatible CUDA text2music."));
    form.addRow(trKey("Model lifecycle"),lifecycle);
    auto *ramReserve=new QSpinBox(&dialog);
    ramReserve->setRange(0,65536);ramReserve->setSingleStep(256);ramReserve->setSpecialValueText(trKey("Auto"));ramReserve->setSuffix(" MiB");
    ramReserve->setValue(engine.value("desktop_ram_reserve_mib").toInt());
    form.addRow(trKey("Desktop RAM reserve"),ramReserve);
    auto *vramReserve=new QSpinBox(&dialog);
    vramReserve->setRange(0,65536);vramReserve->setSingleStep(256);vramReserve->setSpecialValueText(trKey("Auto"));vramReserve->setSuffix(" MiB");
    vramReserve->setValue(engine.value("desktop_vram_reserve_mib").toInt());
    form.addRow(trKey("Desktop VRAM reserve"),vramReserve);
    auto *idleTimeout=new QSpinBox(&dialog);
    idleTimeout->setRange(0,3600);idleTimeout->setSingleStep(30);idleTimeout->setSpecialValueText(trKey("Off"));idleTimeout->setSuffix(" s");
    idleTimeout->setValue(settings.value("desktop-idle-seconds",120).toInt());
    form.addRow(trKey("Release idle cache after"),idleTimeout);
    auto *streamBlocks = new QSpinBox(&dialog);
    streamBlocks->setRange(1, 64);
    streamBlocks->setValue(engine.value("stream_max_blocks").toInt(4));
    form.addRow(trKey("Maximum streamed blocks"), streamBlocks);
    auto *streamReserve = new QSpinBox(&dialog);
    streamReserve->setRange(256, 16384);
    streamReserve->setSingleStep(256);
    streamReserve->setSuffix(" MiB");
    streamReserve->setValue(engine.value("stream_reserve_mib").toInt(1536));
    form.addRow(trKey("Activation memory reserve"), streamReserve);
    auto *streamBudget = new QSpinBox(&dialog);
    streamBudget->setRange(0, 65536);
    streamBudget->setSingleStep(256);
    streamBudget->setSpecialValueText(trKey("Auto"));
    streamBudget->setSuffix(" MiB");
    streamBudget->setValue(engine.value("stream_budget_mib").toInt(0));
    form.addRow(trKey("Streamed weight budget"), streamBudget);
    auto *backing = new QCheckBox(&dialog);
    backing->setChecked(engine.value("stream_checkpoint_backing").toBool());
    backing->setToolTip(trKey("Experimental: reuse exact checkpoint weights and check RAM before loading the LM."));
    form.addRow(trKey("Checkpoint-backed streaming"), backing);
    auto *streamNotice = new QLabel(trKey("Experimental streaming uses unquantized eager DiT, CPU VAE, adaptive LM placement and synchronous transfers."), &dialog);
    streamNotice->setWordWrap(true);
    form.addRow(streamNotice);
    auto *quant = new QComboBox(&dialog);
    quant->addItem(trKey("Auto"), "auto");
    quant->addItem("INT8", "int8");
    quant->addItem(trKey("Off"), "off");
    quant->setCurrentIndex(qMax(0, quant->findData(engine.value("quantization").toString())));
    form.addRow(trKey("Quantization"), quant);
    auto updateStreamControls = [=] {
        const bool adaptive=mode->currentData().toString()=="adaptive";
        const bool gpuStage = mode->currentData().toString() == "gpu_stage";
        const bool streaming = mode->currentData().toString() == "stream" || gpuStage || adaptive;
        placement->setEnabled(adaptive);
        lifecycle->setEnabled(adaptive);
        ramReserve->setEnabled(adaptive);vramReserve->setEnabled(adaptive);idleTimeout->setEnabled(adaptive);
        streamBlocks->setEnabled(streaming);
        streamReserve->setEnabled(streaming);
        streamBudget->setEnabled(streaming);
        backing->setEnabled(streaming);
        streamNotice->setVisible(streaming);
        streamNotice->setText(trKey(adaptive ? "Automatic placement prefers GPU, uses hybrid execution when RAM permits, and preserves desktop memory reserves." : gpuStage ? "GPU priority uses whole-component CUDA execution when possible, with block streaming fallback and GPU VAE." : "Experimental streaming uses unquantized eager DiT, CPU VAE, adaptive LM placement and synchronous transfers."));
        quant->setEnabled(!streaming);
    };
    connect(mode, qOverload<int>(&QComboBox::currentIndexChanged), &dialog, updateStreamControls);
    updateStreamControls();
    auto *enableLm = new QCheckBox(&dialog);
    enableLm->setChecked(engine.value("init_llm").toBool());
    form.addRow(trKey("Enable LM"), enableLm);
    auto *lmLoader=new QComboBox(&dialog);
    lmLoader->addItem(trKey("Automatic loader"),"auto");
    lmLoader->addItem(trKey("Native ACE loader"),"standard");
    lmLoader->addItem(trKey("Low-memory BF16 host loader"),"bf16_host");
    lmLoader->addItem(trKey("Direct GPU BF16 (experimental)"),"direct_gpu");
    lmLoader->setCurrentIndex(qMax(0,lmLoader->findData(engine.value("lm_loader_policy").toString())));
    lmLoader->setToolTip(trKey("Direct GPU requires resident placement and compatible Transformers. Automatic uses the validated BF16 host loader when suitable."));
    form.addRow(trKey("LM loading method"),lmLoader);
    auto updateLmControls=[=]{
        lmLoader->setEnabled(enableLm->isChecked() && device->currentText()!="cpu");
    };
    connect(enableLm,&QCheckBox::toggled,&dialog,updateLmControls);
    connect(device,&QComboBox::currentTextChanged,&dialog,updateLmControls);
    updateLmControls();
    auto *buttons = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel, &dialog);
    buttons->button(QDialogButtonBox::Ok)->setText(trKey("OK"));
    buttons->button(QDialogButtonBox::Cancel)->setText(trKey("Cancel"));
    connect(buttons, &QDialogButtonBox::accepted, &dialog, &QDialog::accept);
    connect(buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
    layout->addWidget(buttons);
    if (dialog.exec() != QDialog::Accepted) return;
    settings.setValue("desktop-ram-reserve",ramReserve->value());
    settings.setValue("desktop-vram-reserve",vramReserve->value());
    settings.setValue("desktop-idle-seconds",idleTimeout->value());
    settings.setValue("ace-env", environment->text());
    settings.setValue("ace-dit", dit->currentText());
    settings.setValue("ace-lm", lm->currentText());
    settings.setValue("ace-device", device->currentText());
    settings.setValue("ace-memory", mode->currentData().toString());
    settings.setValue("ace-placement-policy", placement->currentData().toString());
    settings.setValue("ace-lifecycle-policy", lifecycle->currentData().toString());
    settings.setValue("ace-stream-blocks", streamBlocks->value());
    settings.setValue("ace-stream-reserve", streamReserve->value());
    settings.setValue("ace-stream-budget", streamBudget->value());
    settings.setValue("ace-stream-backing", backing->isChecked());
    settings.setValue("ace-quant", quant->currentData().toString());
    settings.setValue("ace-init-lm", enableLm->isChecked());
    settings.setValue("ace-lm-loader-policy", lmLoader->isEnabled() ? lmLoader->currentData().toString() : QString("auto"));
    updateSummary();updateModelTooltip();
}

void Workspace::setupWorker()
{
    worker = new QProcess(this);
    worker->setProcessChannelMode(QProcess::SeparateChannels);
    connect(worker, &QProcess::readyReadStandardOutput, this, [this] { readWorker(); });
    connect(worker, &QProcess::readyReadStandardError, this, [this] {
        writeLog(QString::fromUtf8(worker->readAllStandardError()).trimmed());
    });
    connect(worker, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) {
            workerReady = false;
            workerStopping = false;
            paused = true;
            finishJob("Failed", worker->errorString());
        }
    });
    connect(worker, qOverload<int, QProcess::ExitStatus>(&QProcess::finished), this,
            [this](int, QProcess::ExitStatus) {
        readWorker();
        workerReady = false;
        workerStopping = false;
        workerBuffer.clear();
        if (!active.isEmpty()) {
            paused = true;
            finishJob("Failed", trKey("Worker exited unexpectedly."));
        }
        if (!closing) QTimer::singleShot(0, this, [this] { startNext(); });
    });
}

void Workspace::writeLog(const QString &message)
{
    if (!message.isEmpty()) engineLog->appendPlainText(message);
}

void Workspace::updateQueueActions()
{
    if (cancelAction) cancelAction->setEnabled(!active.isEmpty());
    if (resumeAction) resumeAction->setEnabled(paused && !pending.isEmpty());
    if (!queueTable || !retryButton || !removeButton) return;
    const auto *state = queueTable->item(queueTable->currentRow(), 1);
    const auto key = state ? state->data(Qt::UserRole).toString() : QString{};
    retryButton->setEnabled(key == "Failed" || key == "Cancelled");
    removeButton->setEnabled(key == "Waiting");
}

void Workspace::enqueue()
{
    const auto snapshot = project();
    const auto task = snapshot.value("task_type").toString();
    const bool idea = snapshot.value("input_mode").toString() == "idea";
    const auto source = snapshot.value("source").toString();
    const auto reference = snapshot.value("reference").toString();
    const auto fail = [this](const QString &message) { QMessageBox::warning(this, windowTitle(), trKey(message)); };
    if (idea && (task != "text2music" || snapshot.value("instrumental").toBool() ||
                 snapshot.value("caption").toString().trimmed().isEmpty())) {
        fail("Song idea mode requires a description, vocal generation and New music.");
        return;
    }
    if (task == "text2music" && snapshot.value("caption").toString().trimmed().isEmpty() &&
        (snapshot.value("instrumental").toBool() || snapshot.value("lyrics").toString().trimmed().isEmpty())) {
        fail("Enter a description or lyrics.");
        return;
    }
    if ((task != "text2music" || !source.isEmpty()) && !QFileInfo(source).isFile()) {
        fail("Choose a valid source audio file.");
        return;
    }
    if (!reference.isEmpty() && !QFileInfo(reference).isFile()) {
        fail("Choose a valid reference audio file.");
        return;
    }
    QJsonObject params;
    for (const auto &entry : schema) {
        const auto key = entry.toObject().value("key").toString();
        params.insert(key, snapshot.value(key));
    }
    const auto chosen=params.value("model").toString();
    const auto modelInfo=modelDefaults(chosen.isEmpty()?engineSettings().value("config").toString():chosen);
    if(modelInfo.known && !modelInfo.base && (task=="extract"||task=="lego"||task=="complete")){
        fail("This task requires a Base model.");return;
    }
    if(modelInfo.turbo){
        // Keep the saved project unchanged; normalize unsupported effective inputs.
        params.insert("guidance_scale",1.0);params.insert("use_adg",false);
        params.insert("cfg_interval_start",0);params.insert("cfg_interval_end",1);
    }
    if (params.value("cfg_interval_start").toDouble() > params.value("cfg_interval_end").toDouble() ||
        (!params.value("use_random_seed").toBool() && params.value("seed").toInt() < 0) ||
        (task == "repaint" && params.value("repainting_end").toDouble() != -1 &&
         params.value("repainting_end").toDouble() <= params.value("repainting_start").toDouble())) {
        fail("Invalid duration, BPM, seed, CFG range or repaint range.");
        return;
    }
    const auto times = params.value("timesteps").toString().trimmed();
    if (!times.isEmpty()) {
        double previous = 2;
        const auto entries = times.split(',');
        if (entries.size() < 2) { fail("Timesteps must descend between 0 and 1."); return; }
        for (const auto &entry : entries) {
            bool ok = false;
            const double value = entry.toDouble(&ok);
            if (!ok || !(value >= 0 && value <= 1 && value < previous)) {
                fail("Timesteps must descend between 0 and 1.");
                return;
            }
            previous = value;
        }
    }
    params.insert("sample_mode", idea);
    if (idea) params.insert("sample_query", snapshot.value("caption").toString().trimmed());
    params.insert("prompt", snapshot.value("caption").toString().trimmed());
    params.insert("lyrics", snapshot.value("instrumental").toBool() ? QString("[inst]") : snapshot.value("lyrics").toString().trimmed());
    for (const auto *key : {"audio_duration", "bpm"})
        if (params.value(key).toInt() == 0) params.remove(key);
    for (const auto *key : {"model", "key_scale", "time_signature", "timesteps", "instruction", "audio_code_string"})
        if (params.value(key).toString().isEmpty()) params.remove(key);
    if (task == "cover" || task == "repaint" || task == "extract") params.insert("thinking", false);
    const auto engine = engineSettings();
    if (idea && !engine.value("init_llm").toBool()) {
        fail("Enable LM");
        return;
    }
    const auto output = outputDirectory();
    if (!QDir().mkpath(output)) { fail("Could not save file."); return; }
    const auto id = QUuid::createUuid().toString(QUuid::WithoutBraces);
    const auto row = queueTable->rowCount();
    queueTable->insertRow(row);
    auto *name = new QTableWidgetItem(snapshot.value("title").toString().isEmpty() ? trKey("Untitled") : snapshot.value("title").toString());
    queueTable->setItem(row, 0, name);
    auto *state = new QTableWidgetItem(trKey("Waiting"));
    state->setData(Qt::UserRole, "Waiting");
    queueTable->setItem(row, 1, state);
    const QJsonObject job{{"op", "generate"}, {"id", id}, {"output", output},
                          {"params", params}, {"project", snapshot}, {"engine", engine}, {"row", row}};
    name->setData(Qt::UserRole, job.toVariantMap());
    pending.enqueue(job);
    if(settings.value("show-queue-on-generate",true).toBool()){
        queueDock->show();queueDock->raise();
    }
    startNext();
    updateQueueActions();
}

void Workspace::startNext()
{
    if (closing || paused || workerStopping || !active.isEmpty() || pending.isEmpty()) return;
    const auto engine = pending.head().value("engine").toObject();
    const auto repo = engine.value("repo").toString();
#ifdef Q_OS_WIN
    const auto python = QDir(engine.value("env").toString()).filePath("Scripts/python.exe");
#else
    const auto python = QDir(engine.value("env").toString()).filePath("bin/python");
#endif
    if (worker->state() != QProcess::NotRunning && (repo != workerRepo || python != workerPython)) {
        stopWorker();
        return;
    }
    active = pending.dequeue();
    idleAdaptive=engine.value("memory_mode").toString()=="adaptive";
    idleSinceMs=0;idlePressureSamples=0;
    activeTelemetry = QJsonArray{};
    auto *state = queueTable->item(active.value("row").toInt(), 1);
    state->setData(Qt::UserRole, "Running");
    state->setText(trKey("Running"));
    progress->setValue(0);
    progress->show();
    updateQueueActions();
    if (worker->state() == QProcess::NotRunning) {
        const auto script = QDir(QString::fromUtf8(RESONANCE_BACKEND_DIR)).filePath("local_worker.py");
        if (!QFileInfo(script).isFile() || !QFileInfo(python).isFile() ||
            !QFileInfo(QDir(repo).filePath("acestep")).isDir()) {
            paused = true;
            finishJob("Failed", trKey("Backend or Python environment not found."));
            return;
        }
        workerRepo = repo;
        workerPython = python;
        workerReady = false;
        workerBuffer.clear();
        auto env = QProcessEnvironment::systemEnvironment();
        env.insert("PYTHONUTF8", "1");
        env.insert("HF_HUB_OFFLINE", "1");
        env.insert("TRANSFORMERS_OFFLINE", "1");
        worker->setProcessEnvironment(env);
        worker->setWorkingDirectory(repo);
        worker->setProgram(python);
        worker->setArguments({"-u", script});
        const auto epoch = ++workerEpoch;
        worker->start();
        QTimer::singleShot(20000, this, [this, epoch] {
            if (closing || epoch != workerEpoch || workerReady || active.isEmpty()) return;
            paused = true;
            finishJob("Failed", trKey("Worker exited unexpectedly."));
            stopWorker();
        });
    } else if (workerReady) {
        if (worker->write(QJsonDocument(active).toJson(QJsonDocument::Compact) + '\n') < 0) {
            paused = true;
            finishJob("Failed", worker->errorString());
            stopWorker();
        }
    }
}

void Workspace::readWorker()
{
    workerBuffer += worker->readAllStandardOutput();
    while (true) {
        const auto newline = workerBuffer.indexOf('\n');
        if (newline < 0) break;
        const auto line = workerBuffer.left(newline);
        workerBuffer.remove(0, newline+1);
        QJsonParseError error;
        const auto doc = QJsonDocument::fromJson(line, &error);
        if (error.error != QJsonParseError::NoError || !doc.isObject()) {
            writeLog(QString::fromUtf8(line));
            continue;
        }
        workerEvent(doc.object());
    }
    if (workerBuffer.size() > 8*1024*1024) {
        workerBuffer.clear();
        paused = true;
        finishJob("Failed", trKey("Worker exited unexpectedly."));
        stopWorker();
    }
}

void Workspace::workerEvent(const QJsonObject &event)
{
    if (closing || workerStopping) return;
    const auto kind = event.value("event").toString();
    const auto message = event.value("message").toString();
    if (kind == "ready") {
        if (workerReady) return;
        workerReady = true;
        if (!active.isEmpty() && worker->write(QJsonDocument(active).toJson(QJsonDocument::Compact)+'\n') < 0) {
            paused = true;
            finishJob("Failed", worker->errorString());
            stopWorker();
        }
    } else if (kind == "streaming" || kind == "metrics" || kind == "memory_plan" || kind == "stage_metrics" || kind == "vae_cuda_audit" || kind == "model_cache" || kind == "lm_loader" || kind == "component_lifecycle") {
        if(!active.isEmpty() && activeTelemetry.size()<8192)activeTelemetry.append(event);
        writeLog(QString::fromUtf8(QJsonDocument(event).toJson(QJsonDocument::Compact)));
    } else if (kind == "log" || kind == "status") {
        writeLog(message);
        if (kind == "status") statusBar()->showMessage(message);
    } else if (kind == "progress" && !active.isEmpty()) {
        progress->setValue(qBound(0, qRound(event.value("value").toDouble()*100), 100));
        statusBar()->showMessage(message);
    } else if (kind == "error" && !active.isEmpty()) {
        paused = true;
        finishJob("Failed", message);
    } else if (kind == "result" && !active.isEmpty()) {
        bool any = false;
        for (const auto &entry : event.value("data").toArray()) {
            const auto audio = entry.toObject();
            if (!QFileInfo(audio.value("path").toString()).isFile()) continue;
            appendAudio(audio);
            any = true;
        }
        if (!any) paused = true;
        finishJob(any ? "Completed" : "Failed", any ? QString{} : trKey("No valid audio returned."));
    }
}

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

void Workspace::saveJobDiagnostics(const QString &state)
{
    if(active.isEmpty()||activeTelemetry.isEmpty())return;
    const auto id=active.value("id").toString();
    if(id.isEmpty()||QFileInfo(id).fileName()!=id)return;
    const auto directory=QDir(active.value("output").toString()).filePath(id);
    if(!QDir().mkpath(directory))return;
    const auto params=active.value("params").toObject(),engine=active.value("engine").toObject();
    const QJsonObject document{{"schema_version",1},{"job_id",id},{"status",state},
        {"recorded_at",QDateTime::currentDateTimeUtc().toString(Qt::ISODate)},
        {"model",params.value("model").toString(engine.value("config").toString())},
        {"lm",engine.value("lm")},{"lm_enabled",engine.value("init_llm")},
        {"duration",params.value("audio_duration")},{"steps",params.value("inference_steps")},
        {"profile",engine.value("memory_mode")},{"device",engine.value("device")},
        {"events",activeTelemetry},{"event_limit_reached",activeTelemetry.size()>=8192}};
    QSaveFile file(QDir(directory).filePath("diagnostics.json"));
    const auto bytes=QJsonDocument(document).toJson(QJsonDocument::Indented);
    if(!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit())
        writeLog(trKey("Could not save file.")+": "+file.fileName());
}

void Workspace::finishJob(const QString &state, const QString &message)
{
    if (active.isEmpty()) return;
    auto *item = queueTable->item(active.value("row").toInt(), 1);
    item->setData(Qt::UserRole, state);
    item->setText(trKey(state));
    item->setToolTip(message);
    writeLog(message);
    statusBar()->showMessage(message.isEmpty() ? trKey(state) : message, 6000);
    saveJobDiagnostics(state);
    activeTelemetry=QJsonArray{};
    active = {};
    idleSinceMs=QDateTime::currentMSecsSinceEpoch();
    progress->hide();
    updateQueueActions();
    if (!closing && !paused) QTimer::singleShot(0, this, [this] { startNext(); });
}

void Workspace::showSource()
{
    advancedDock->show();
    advancedDock->raise();
    advancedTabs->setCurrentIndex(2);
}

void Workspace::retrySelectedJob()
{
    const auto row = queueTable->currentRow();
    auto *status = queueTable->item(row, 1);
    auto *name = queueTable->item(row, 0);
    if (!status || !name) return;
    const auto state = status->data(Qt::UserRole).toString();
    if (state != "Failed" && state != "Cancelled") return;
    auto job = QJsonObject::fromVariantMap(name->data(Qt::UserRole).toMap());
    if (job.isEmpty()) return;
    job.insert("id", QUuid::createUuid().toString(QUuid::WithoutBraces));
    job.insert("row", row);
    name->setData(Qt::UserRole, job.toVariantMap());
    status->setData(Qt::UserRole, "Waiting");
    status->setText(trKey("Waiting"));
    status->setToolTip({});
    pending.enqueue(job);
    paused = false;
    startNext();
    updateQueueActions();
}

void Workspace::removeSelectedJob()
{
    const auto row = queueTable->currentRow();
    auto *status = queueTable->item(row, 1);
    if (!status || status->data(Qt::UserRole).toString() != "Waiting") return;
    for (qsizetype i = 0; i < pending.size(); ++i) {
        if (pending.at(i).value("row").toInt() != row) continue;
        pending.removeAt(i);
        // Preserve row indices used by other queued and active jobs.
        status->setData(Qt::UserRole, "Cancelled");
        status->setText(trKey("Cancelled"));
        break;
    }
    updateQueueActions();
}

void Workspace::cancelJob()
{
    if (active.isEmpty()) return;
    if (QMessageBox::question(this, windowTitle(), trKey("Cancel active inference?")) != QMessageBox::Yes) return;
    paused = true;
    stopWorker();
    finishJob("Cancelled");
}

void Workspace::stopWorker()
{
    if (worker->state() == QProcess::NotRunning) return;
    workerStopping = true;
    workerReady = false;
    worker->kill();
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
    if (qApp->styleSheet().isEmpty() || qApp->palette().color(QPalette::Base)!=QColor("#ffffff")) return false;
    if (grab().isNull()) return false;
    setTheme("dark");
    if (qApp->styleSheet().isEmpty() || qApp->palette().color(QPalette::Base)!=QColor("#17191c")) return false;
    if (grab().isNull()) return false;
    const auto saved=project();
    applyModelDefaults();
    if(project().value("inference_steps").toInt()!=50 || project().value("shift").toDouble()!=1.0) return false;
    applyProject(saved);
    if(project()!=saved)return false;
    setTheme("system");
    return qApp->styleSheet().isEmpty();
}
