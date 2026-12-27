#include "workspace.h"
#include "combo_popup.h"
#include "runtime_paths.h"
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

namespace {
QScrollArea *scrollable(QWidget *body)
{
    auto *area=new QScrollArea;
    area->setFrameShape(QFrame::NoFrame);
    area->setWidgetResizable(true);
    area->setWidget(body);
    return area;
}

QByteArray readFile(const QString &path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray{};
}

void displayResources(QTableWidget *table,const HardwareSample &sample)
{
    const auto memory=[](qint64 mib) {
        return mib<0?QString("—"):QLocale().toString(mib)+" MiB";
    };
    const auto available=sample.vramUsedMiB>=0 && sample.vramTotalMiB>=sample.vramUsedMiB ?
        sample.vramTotalMiB-sample.vramUsedMiB : -1;
    const QStringList values{memory(sample.ramAvailableMiB),memory(sample.swapAvailableMiB),
        memory(available),sample.gpuUtilization<0?QString("—"):QLocale().toString(sample.gpuUtilization)+"%",
        sample.gpuName,sample.driverVersion};
    for (int row=0;row<values.size();++row) {
        auto *cell=table->item(row,1);
        const auto text=values[row].isEmpty()?QString("—"):values[row];
        if (cell->text()!=text) cell->setText(text);
    }
}

QTableWidget *makeTable(int columns)
{
    auto *table = new QTableWidget(0, columns);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setAlternatingRowColors(true);
    table->setMouseTracking(true);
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
    connectGeneration();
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
        updateQueueActions();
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
    auto *readings=findChild<QTableWidget*>("resourceReadings");
    hardwareMonitor = new HardwareMonitor(this, [this,readings](const HardwareSample &s) {
        displayResources(readings,s);
        latestHardware=s;
        const int freeVram=s.vramUsedMiB>=0 && s.vramTotalMiB>=s.vramUsedMiB ?
            s.vramTotalMiB-s.vramUsedMiB : -1;
        controller.updateMemory(s.ramTotalMiB,s.ramAvailableMiB,freeVram,s.vramTotalMiB);
        latestHardwareAt=QDateTime::currentDateTimeUtc();
        QStringList fields;
        if (s.gpuUtilization >= 0)
            fields << QString("GPU 0: %1% · VRAM %2/%3 MiB").arg(s.gpuUtilization).arg(s.vramUsedMiB).arg(s.vramTotalMiB);
        if (s.ramTotalMiB > 0 && s.ramAvailableMiB >= 0)
            fields << QString("RAM %1/%2 MiB").arg(s.ramTotalMiB-s.ramAvailableMiB).arg(s.ramTotalMiB);
        hardwareLabel->setText(fields.join("  |  "));
        hardwareLabel->setToolTip(s.gpuName);
        const auto engine=controller.currentRequest().value("engine").toObject();
        const bool adaptive=engine.value("memory_mode").toString()=="adaptive";
        const auto configured=adaptive?engine.value("desktop_ram_reserve_mib").toInt():settings.value("desktop-ram-reserve",0).toInt();
        const auto reserve=configured>0?qMax(qint64(1024),qint64(configured)):qBound(qint64(2048),qint64(s.ramTotalMiB*15/100),qint64(8192));
        const auto emergency=qBound(qint64(768),qint64(reserve/2),qint64(2048));
        const bool critical = s.ramAvailableMiB >= 0 && (adaptive ?
            s.ramAvailableMiB < emergency :
            (s.ramAvailableMiB < 768 && s.swapAvailableMiB >= 0 && s.swapAvailableMiB < 1024));
        const bool idle=controller.currentRequest().isEmpty() && idleAdaptive && controller.isReady();
        idlePressureSamples=idle && s.ramAvailableMiB>=0 && s.ramAvailableMiB<reserve ? idlePressureSamples+1:0;
        const auto timeout=settings.value("desktop-idle-seconds",120).toInt();
        if(idle && (idlePressureSamples>=3 || (timeout>0 && idleSinceMs>0 &&
                   QDateTime::currentMSecsSinceEpoch()-idleSinceMs>=qint64(timeout)*1000))){
            idlePressureSamples=0;idleSinceMs=0;
            writeLog(trKey("Idle model cache released to protect desktop resources."));
            controller.releaseIdleWorker();
        }
        pressureSamples = critical && !controller.currentRequest().isEmpty() ? pressureSamples + 1 : 0;
        if (pressureSamples >= 3) {
            pressureSamples = 0;
            controller.abortActive(trKey("Critical system memory pressure. Inference stopped."));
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
    inputMode = new StudioComboBox;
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
    setCentralWidget(scrollable(editor));
}

QWidget *Workspace::parameterPage(const QString &group)
{
    auto *body = new QWidget;
    auto *form = new QFormLayout(body);
    form->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
    form->setRowWrapPolicy(QFormLayout::WrapLongRows);
    form->setLabelAlignment(Qt::AlignLeft | Qt::AlignVCenter);
    if (group == "dit") {
        auto *hint = new QLabel(body);
        hint->setObjectName("ditGuidanceHint");
        hint->setWordWrap(true);
        hint->setVisible(false);
        form->addRow(hint);
    }
    for (const auto &entry : schema) {
        const auto spec = entry.toObject();
        if (spec.value("group").toString() != group) continue;
        const auto key = spec.value("key").toString();
        const auto kind = spec.value("kind").toString();
        const auto options = spec.value("options").toArray();
        QWidget *widget = nullptr;
        if (kind == "combo") {
            auto *combo = new StudioComboBox;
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
    return scrollable(body);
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
    auto *pages=new QHBoxLayout;
    historyBack=new QPushButton;
    historyBack->setObjectName("historyBack");
    historyForward=new QPushButton;
    historyForward->setObjectName("historyForward");
    historyPosition=new QLabel;
    historyPosition->setAlignment(Qt::AlignCenter);
    bind("Previous page",[this](const QString &s){ historyBack->setText(s); });
    bind("Next page",[this](const QString &s){ historyForward->setText(s); });
    bind("History page",[this](const QString &s){ historyPosition->setAccessibleName(s); });
    connect(historyBack,&QPushButton::clicked,this,[this]{ refreshLibrary(historyPage-1); });
    connect(historyForward,&QPushButton::clicked,this,[this]{ refreshLibrary(historyPage+1); });
    pages->addWidget(historyBack);
    pages->addWidget(historyPosition,1);
    pages->addWidget(historyForward);
    libraryLayout->addLayout(pages);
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
    connect(search, &QLineEdit::textChanged, this, [this] { filterLibrary(); });
    search->setClearButtonEnabled(true);
    connect(list, &QTableWidget::itemDoubleClicked, this, [this] { playSelected(); });
    libraryDock = dock("Library", "libraryDock", scrollable(library), Qt::RightDockWidgetArea);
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
    pauseButton = new QPushButton;
    bind("Retry", [this](const QString &s) { retryButton->setText(s); });
    bind("Remove", [this](const QString &s) { removeButton->setText(s); });
    bind("Pause queue",[this](const QString &s){ pauseButton->setText(s); });
    connect(retryButton, &QPushButton::clicked, this, [this] { retrySelectedJob(); });
    connect(removeButton, &QPushButton::clicked, this, [this] { removeSelectedJob(); });
    connect(pauseButton,&QPushButton::clicked,this,[this] {
        controller.setQueuePaused(!controller.isPaused());
    });
    connect(queue, &QTableWidget::itemSelectionChanged, this, [this] { updateQueueActions(); });
    jobPriority=new QComboBox;
    bind("Job priority",[this](const QString &s){ jobPriority->setAccessibleName(s); });
    for (const QString &label : QStringList{"Low priority","Normal priority","High priority"}) {
        const int index=jobPriority->count();
        jobPriority->addItem(QString{});
        bind(label,[this,index](const QString &s){ jobPriority->setItemText(index,s); });
    }
    connect(jobPriority,&QComboBox::activated,this,[this](int index) {
        const auto *name=queueTable->item(queueTable->currentRow(),0);
        if (name) controller.setPriority(name->data(Qt::UserRole).toString(),index-1);
    });
    jobDependency=new QComboBox;
    jobDependency->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon);
    bind("Wait for job",[this](const QString &label) {
        jobDependency->setAccessibleName(label);
        jobDependency->setToolTip(label);
    });
    connect(jobDependency,&QComboBox::activated,this,[this](int index) {
        const auto *name=queueTable->item(queueTable->currentRow(),0);
        if (name && index>=0 && index<jobDependency->count())
            controller.setDependency(name->data(Qt::UserRole).toString(),jobDependency->itemData(index).toString());
    });
    queueLayout->addWidget(jobDependency);
    queueLayout->addWidget(jobPriority);
    queueControls->addWidget(retryButton);
    queueControls->addWidget(removeButton);
    queueControls->addWidget(pauseButton);
    queueControls->addStretch();
    queueLayout->addLayout(queueControls);
    queueDock = dock("Queue", "queueDock", scrollable(queueBody), Qt::RightDockWidgetArea);
    trackDock = dock("Track settings", "trackDock", parameterPage("track"), Qt::RightDockWidgetArea);
    auto *tabs = advancedTabs = new QTabWidget;
    tabs->addTab(parameterPage("dit"), "DiT");
    tabs->addTab(parameterPage("lm"), "5Hz LM");
    tabs->addTab(parameterPage("source"), QString{});
    bind("Source", [tabs](const QString &s) { tabs->setTabText(2, s); });
    advancedDock = dock("Advanced settings", "advancedDock", tabs, Qt::RightDockWidgetArea);
    auto *readings=makeTable(2);
    readings->setObjectName("resourceReadings");
    readings->horizontalHeader()->hide();
    readings->horizontalHeader()->setSectionResizeMode(1,QHeaderView::Stretch);
    readings->verticalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    for (const auto *key : {"Available RAM","Available swap","Available VRAM","GPU usage","GPU model","GPU driver"}) {
        const int row=readings->rowCount();
        readings->insertRow(row);
        auto *label=new QTableWidgetItem;
        readings->setItem(row,0,label);
        readings->setItem(row,1,new QTableWidgetItem);
        bind(key,[label](const QString &s){ label->setText(s); });
    }
    displayResources(readings,{});
    bind("Resource monitor",[readings](const QString &s){ readings->setAccessibleName(s); });
    auto *resources=dock("Resource monitor","resourceDock",readings,Qt::RightDockWidgetArea);
    resources->hide();
    auto *log = engineLog = new QPlainTextEdit;
    log->setMaximumBlockCount(5000);
    log->setReadOnly(true);
    logDock = dock("Engine log", "logDock", log, Qt::BottomDockWidgetArea);
}

void Workspace::chooseRepository()
{
    const auto current = settings.value("ace-repository", defaultAceRepository()).toString();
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
    const auto root = settings.value("ace-repository", defaultAceRepository()).toString();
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
    updateModelTooltip();
}

void Workspace::updateModelTooltip()
{
    auto *combo=qobject_cast<QComboBox *>(fields.value("model"));
    if(!combo)return;
    const auto id=combo->currentData().toString();
    const auto m=modelDefaults(id.isEmpty()?engineSettings().value("config").toString():id);
    combo->setToolTip(m.known?QString("%1 · %2 · %3: %4 · CFG: %5 · Shift: %6")
        .arg(m.id,m.nominal,trKey("Steps")).arg(m.steps).arg(m.cfg).arg(m.shift):m.id);
    const auto guidanceHint = trKey("DiT guidance is distilled in Turbo. Select Base or SFT for editable DiT CFG. LM CFG is separate.");
    if (auto *hint = findChild<QLabel *>("ditGuidanceHint")) {
        hint->setText(guidanceHint);
        hint->setVisible(m.turbo);
    }
    for(const auto *key:{"guidance_scale","use_adg","cfg_interval_start","cfg_interval_end"})
        if(auto *field=fields.value(key)){
            field->setEnabled(!m.turbo);
            if (auto *form = qobject_cast<QFormLayout *>(field->parentWidget()->layout()))
                form->setRowVisible(field, !m.turbo);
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
QStringList Workspace::analysisModels()
{
    return {"hdemucs_high_trained","whisper-large-v3-turbo","Qwen3-ASR-1.7B","DeepFilterNet3",
            "stable-audio-open-1.0","Qwen3-TTS-12Hz-1.7B-CustomVoice","VoxCPM2","RVC"};
}

void Workspace::showModelManager()
{
    const auto engine=engineSettings();
    const auto repo=engine.value("repo").toString();
    const auto checkpointRoot=QDir(repo).filePath("checkpoints");
    auto models=scanModels(checkpointRoot);
    QDialog dialog(this);dialog.setWindowTitle(trKey("Model manager"));dialog.resize(960,580);
    auto *layout=new QVBoxLayout(&dialog);
    auto *filterRow=new QHBoxLayout;
    auto *search=new QLineEdit;search->setPlaceholderText(trKey("Search models"));
    auto *statusFilter=new StudioComboBox;
    statusFilter->addItem(trKey("All models"),"all");
    statusFilter->addItem(trKey("Installed"),"installed");
    statusFilter->addItem(trKey("Not installed"),"missing");
    filterRow->addWidget(search,2);filterRow->addWidget(statusFilter,1);
    auto *adapters=new QPushButton(trKey("Local adapters"));
    auto *tools=new QMenu(adapters);
    adapters->setMenu(tools);
    filterRow->addWidget(adapters);
    auto *verify=tools->addAction(trKey("Check local files"));
    auto *speech=tools->addAction(trKey("Speech models"));
    auto *environments=tools->addAction(trKey("Adapter environments"));
    connect(verify,&QAction::triggered,&dialog,[&] {
        QStringList choices;
        const auto ids=analysisModels();
        for (const auto &id : ids) {
            const auto path=settings.value("adapter-folder/"+id,QDir(repo).filePath("analysis-models/"+id)).toString();
            choices << id+" — "+(QFileInfo(path).isDir()?trKey("Present, not verified"):trKey("Not installed"));
        }
        const auto choice=QInputDialog::getItem(&dialog,trKey("Check local files"),trKey("Model"),choices,0,false);
        const int row=choices.indexOf(choice);
        if (row<0) return;
        const auto id=ids[row];
        const auto key="adapter-folder/"+id;
        const auto suggested=settings.value(key,QDir(repo).filePath("analysis-models/"+id)).toString();
        const auto path=QFileDialog::getExistingDirectory(&dialog,trKey("Local checkpoint"),suggested);
        if (path.isEmpty()) return;
        const auto envKey="adapter-env/"+id;
        const auto python=settings.contains(envKey)?isolatedPython(settings.value(envKey).toString()):
            pythonInterpreter(engine.value("env").toString());
        const auto worker=workerScript(QCoreApplication::applicationDirPath(),qEnvironmentVariable("RESONANCE_WORKER_DIR"));
        const auto script=QFileInfo(worker).dir().filePath("model_download.py");
        if (python.isEmpty() || worker.isEmpty() || !QFileInfo(script).isFile()) {
            QMessageBox::warning(&dialog,id,trKey("Backend or Python environment not found."));
            return;
        }
        QStringList args{"-E","-s","-B",script,"--repo",repo,"--model",id,"--verify-local",path};
        if (id=="RVC") {
            if (QMessageBox::question(&dialog,id,trKey("Do you have permission to use this voice model?"),
                    QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
            args << "--authorized-voice";
        }
        if (id=="RVC" || id=="hdemucs_high_trained") {
            const auto hash=QInputDialog::getText(&dialog,id,id=="RVC"?"rvc.json SHA-256":"SHA-256").trimmed().toLower();
            if (!QRegularExpression("^[0-9a-f]{64}$").match(hash).hasMatch()) return;
            args << "--sha256" << hash;
        }
        QProgressDialog progress(trKey("Check local files"),trKey("Cancel"),0,0,&dialog);
        progress.setWindowTitle(id);
        progress.setMinimumDuration(0);
        QProcess process;
        process.setStandardErrorFile(QProcess::nullDevice());
        connect(&process,&QProcess::finished,&progress,&QDialog::accept);
        connect(&process,&QProcess::errorOccurred,&progress,&QDialog::reject);
        QTimer::singleShot(0,&progress,[&]{ process.start(python,args); });
        progress.exec();
        if (process.state()!=QProcess::NotRunning) {
            process.kill();
            process.waitForFinished(3000);
        }
        if (progress.wasCanceled()) return;
        const auto report=QJsonDocument::fromJson(process.read(4097)).object();
        if (process.exitStatus()!=QProcess::NormalExit || process.exitCode()!=0 ||
            report["model"]!=id || report["files"].toInt()<=0 || report["bytes"].toInteger()<=0 ||
            report["ram_gib"].toInt()<=0 || report["device"]!="cpu") {
            QMessageBox::warning(&dialog,id,trKey("Check the model files and trusted digest."));
            return;
        }
        const auto summary=trKey("Verified files: %1 · %2 · CPU · RAM ≥ %3 GiB")
            .arg(report["files"].toInt()).arg(QLocale().formattedDataSize(report["bytes"].toInteger()))
            .arg(report["ram_gib"].toInt());
        if (QMessageBox::question(&dialog,id,summary+"\n"+trKey("Remember this folder for local analysis?"),
                    QMessageBox::Yes|QMessageBox::No,QMessageBox::No)==QMessageBox::Yes)
            settings.setValue(key,path);
    });
    connect(environments,&QAction::triggered,&dialog,[&] {
        auto routes=analysisModels();
        routes << "hdemucs_high_trained + whisper-large-v3-turbo" << "hdemucs_high_trained + Qwen3-ASR-1.7B";
        const auto route=QInputDialog::getItem(&dialog,trKey("Adapter environments"),trKey("Model"),routes,0,false);
        if (route.isEmpty()) return;
        const auto key="adapter-env/"+route;
        const auto current=settings.value(key).toString();
        QMessageBox choice(QMessageBox::Question,route,trKey("Python environment"),QMessageBox::Cancel,&dialog);
        choice.setTextFormat(Qt::PlainText);
        choice.setInformativeText(current.isEmpty()?engine.value("env").toString():current);
        auto *browse=choice.addButton(trKey("Browse…"),QMessageBox::ActionRole);
        auto *clear=choice.addButton(trKey("Use ACE-Step environment"),QMessageBox::ResetRole);
        clear->setEnabled(!current.isEmpty());
        choice.exec();
        if (choice.clickedButton()==clear) settings.remove(key);
        if (choice.clickedButton()!=browse) return;
        const auto path=QFileDialog::getExistingDirectory(&dialog,trKey("Python environment"),current);
        if (path.isEmpty()) return;
        if (isolatedPython(path).isEmpty()) {
            QMessageBox::warning(&dialog,route,trKey("Choose a virtual environment without system packages."));
            return;
        }
        settings.setValue(key,path);
    });
    layout->addLayout(filterRow);
    auto *table=makeTable(6);table->setSelectionMode(QAbstractItemView::SingleSelection);
    table->setHorizontalHeaderLabels({trKey("Model"),trKey("Type"),trKey("Parameters"),trKey("Status"),trKey("Weights"),trKey("Steps")});
    for(int i=1;i<6;++i)table->horizontalHeader()->setSectionResizeMode(i,QHeaderView::ResizeToContents);
    layout->addWidget(table,2);
    auto *details=new QPlainTextEdit;details->setReadOnly(true);layout->addWidget(details,1);
    auto *buttons=new QDialogButtonBox(QDialogButtonBox::Close);
    buttons->button(QDialogButtonBox::Close)->setText(trKey("Close"));
    auto *select=buttons->addButton(trKey("Use selected model"),QDialogButtonBox::ActionRole);
    select->setEnabled(false);
    auto *download=buttons->addButton(trKey("Download selected model"),QDialogButtonBox::ActionRole);
    auto *core=buttons->addButton(trKey("Download core models"),QDialogButtonBox::ActionRole);
    auto *prepare=buttons->addButton(trKey("Prepare bundled ACE runtime"),QDialogButtonBox::ActionRole);
    download->setEnabled(false);
    const auto readRev=[](const QString &dir){
        QFile file(QDir(dir).filePath(".resonance-ace-revision"));
        return file.open(QIODevice::ReadOnly)?QString::fromUtf8(file.readAll()).trimmed():QString{};
    };
    const auto seed=bundledRuntimePath(QCoreApplication::applicationDirPath(),"ace-source");
    const auto prepared=[&]{return QFileInfo(QDir(repo).filePath("acestep")).isDir();};
    const auto canUpdateBundled=[&]{
        if (seed.isEmpty() || !QFileInfo::exists(repo) || QFileInfo::exists(QDir(repo).filePath(".git"))) return false;
        const auto sRev=readRev(seed), uRev=readRev(repo);
        return !sRev.isEmpty() && !uRev.isEmpty() && sRev!=uRev;
    };
    const auto updateDownloadButtons=[&]{
        core->setEnabled(prepared());
        const bool updateReady=canUpdateBundled();
        prepare->setText(trKey(updateReady?"Update bundled ACE runtime":"Prepare bundled ACE runtime"));
        prepare->setEnabled(!seed.isEmpty() && (!QFileInfo::exists(repo) || updateReady));
    };
    updateDownloadButtons();
    layout->addWidget(buttons);
    const auto selected=[&]()->int{auto *item=table->item(table->currentRow(),0);return item?item->data(Qt::UserRole).toInt():-1;};
    const auto fill=[&]{
        table->setRowCount(0);
        const auto filterMode=statusFilter->currentData().toString();
        for(int i=0;i<models.size();++i){
            const auto &m=models[i];if(!m.id.contains(search->text(),Qt::CaseInsensitive))continue;
            if(filterMode=="installed" && !m.installed)continue;
            if(filterMode=="missing" && m.installed)continue;
            const int row=table->rowCount();table->insertRow(row);
            auto *item=new QTableWidgetItem(m.id);item->setData(Qt::UserRole,i);table->setItem(row,0,item);
            const QStringList cells{m.family,m.nominal.isEmpty()?QString("—"):m.nominal,
                trKey(m.complete?"Structurally valid":m.installed?"Incomplete checkpoint":"Not installed"),
                m.complete?QString::number(m.bytes/1073741824.0,'f',2)+" GiB":QString("—"),
                m.steps?QString::number(m.steps):QString("—")};
            for(int j=0;j<cells.size();++j)table->setItem(row,j+1,new QTableWidgetItem(cells[j]));
        }
        if(table->rowCount())table->selectRow(0);else{details->clear();select->setEnabled(false);download->setEnabled(false);}
    };
    connect(table,&QTableWidget::itemSelectionChanged,&dialog,[&]{
        int i=selected();if(i<0||i>=models.size()){details->clear();select->setEnabled(false);download->setEnabled(false);return;}
        const auto &m=models[i];select->setEnabled(m.complete);
        download->setEnabled(m.known && !m.installed && prepared());
        QStringList lines{m.id,trKey("Parameters")+": "+(m.nominal.isEmpty()?QString("—"):m.nominal)};
        if(m.complete)lines<<trKey("Stored tensor elements")+": "+QString::number(m.elements)
            <<trKey("Tensor count")+": "+QString::number(m.tensors)<<trKey("Weight dtype")+": "+m.dtypes.join(", ");
        if(m.known&&m.family=="DiT"){
            lines<<trKey("Recommended starting settings")+QString(": %1=%2, CFG=%3, Shift=%4, ODE").arg(trKey("Steps")).arg(m.steps).arg(m.cfg).arg(m.shift);
            lines<<trKey("Estimated memory requirement")+QString(": %1").arg(m.nominal=="4B"?"~9.5+ GiB VRAM / ~14+ GiB RAM":"~5.5+ GiB VRAM (or streaming) / ~8–10 GiB RAM");
            lines<<trKey("Supported tasks")+": text2music, cover, repaint"+(m.base?QString(", extract, lego, complete"):QString{});
        }else if(m.family=="LM"){
            lines<<trKey("Recommended starting settings")+": Temperature 0.85, LM CFG 2.5, Top K 0, Top P 0.9";
            const QString lmEst=m.nominal=="4B"?"~9.0+ GiB VRAM/RAM":m.nominal=="1.7B"?"~5.0+ GiB VRAM / ~5–7 GiB RAM":"~2.5+ GiB VRAM / ~3–4 GiB RAM";
            lines<<trKey("Estimated memory requirement")+QString(": %1").arg(lmEst);
        }
        for(const auto *key:{"model_type","hidden_size","num_hidden_layers","num_attention_heads","intermediate_size"})
            if(m.config.contains(key))lines<<QString(key)+": "+m.config.value(key).toVariant().toString();
        lines<<trKey("Structural validation is not a checksum or a GPU compatibility test.");
        details->setPlainText(lines.join('\n'));
    });
    connect(search,&QLineEdit::textChanged,&dialog,fill);
    connect(statusFilter,&QComboBox::currentIndexChanged,&dialog,fill);
    connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
    connect(select,&QPushButton::clicked,&dialog,[&]{
        const int i=selected();if(i<0||!models[i].complete)return;
        const auto &m=models[i];
        if(m.family=="LM")settings.setValue("ace-lm",m.id);
        else{auto snapshot=project();snapshot.insert("model",m.id);applyProject(snapshot);
            if(settings.value("auto-model-defaults",true).toBool())applyModelDefaults();}
        updateSummary();updateModelTooltip();dialog.accept();
    });
    const auto runDownload=[&](const QStringList &arguments,QString consent={}){
        // The download helper is separate from the offline inference worker.
        // Never change installed checkpoints or start it while a job is active.
        if (controller.busy()) {
            QMessageBox::warning(&dialog,dialog.windowTitle(),trKey("Finish queued jobs before downloading models."));
            return;
        }
        const auto python=pythonInterpreter(engine.value("env").toString());
        const auto workerPath=workerScript(QCoreApplication::applicationDirPath(),
            qEnvironmentVariable("RESONANCE_WORKER_DIR"));
        const auto script=workerPath.isEmpty()?QString{}:QDir(QFileInfo(workerPath).absolutePath()).filePath("model_download.py");
        if (python.isEmpty() || !QFileInfo(script).isFile()) {
            QMessageBox::warning(&dialog,dialog.windowTitle(),trKey("Backend or Python environment not found."));
            return;
        }
        if (QMessageBox::question(&dialog,dialog.windowTitle(),
            consent.isEmpty()?trKey("Download official ACE-Step files? Models may require several gigabytes of disk space. Existing checkpoints will not be overwritten."):consent,QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
        if (controller.busy() || controller.setupRunning()) {
            QMessageBox::warning(&dialog,dialog.windowTitle(),trKey("Finish queued jobs before downloading models."));
            return;
        }
        QDialog task(&dialog);
        task.setWindowTitle(trKey("Runtime and model setup"));
        task.resize(680,360);
        auto *body=new QVBoxLayout(&task);
        auto *log=new QPlainTextEdit(&task);
        log->setReadOnly(true);
        log->document()->setMaximumBlockCount(1000);
        body->addWidget(log);
        auto *busy=new QProgressBar(&task);
        busy->setRange(0,0);
        body->addWidget(busy);
        auto *closeButton=new QPushButton(trKey("Cancel"),&task);
        body->addWidget(closeButton);
        QProcess process;
        process.setProcessChannelMode(QProcess::MergedChannels);
        auto env=QProcessEnvironment::systemEnvironment();
        env.insert("PYTHONUTF8","1");
        env.insert("PYTHONUNBUFFERED","1");
        env.remove("PYTHONHOME");
        env.remove("PYTHONPATH");
        env.insert("PYTHONNOUSERSITE","1");
        env.insert("PYTHONDONTWRITEBYTECODE","1");
        process.setProcessEnvironment(env);
#ifdef Q_OS_WIN
        process.setProgram(QDir(QCoreApplication::applicationDirPath()).filePath("resonance-setup-supervisor.exe"));
        process.setArguments(QStringList{python,"-u",script,"--repo",repo}+arguments);
#else
        process.setProgram(python);
        process.setArguments(QStringList{"-u",script,"--repo",repo}+arguments);
#endif
        bool success=false;
        bool finished=false;
        const auto finish=[&](bool ok){
            if (finished) return;
            finished=true;success=ok;
            busy->setRange(0,1);busy->setValue(ok?1:0);
            log->appendPlainText(trKey(ok?"Setup completed.":"Setup failed or cancelled."));
            closeButton->setText(trKey("Close"));
        };
        const auto readLog=[&]{
            const auto text=QString::fromUtf8(process.readAll());
            for (const auto &rawLine : text.split('\n',Qt::SkipEmptyParts)) {
                const auto trimmed=rawLine.trimmed();
                if (trimmed.startsWith("PROGRESS ")) {
                    const auto doc=QJsonDocument::fromJson(trimmed.mid(9).toUtf8());
                    if (doc.isObject()) {
                        const auto obj=doc.object();
                        const int pct=qBound(0,qRound(obj.value("percent").toDouble()),100);
                        busy->setRange(0,100);busy->setValue(pct);
                        const double dlMiB=obj.value("downloaded_bytes").toDouble()/(1024.0*1024.0);
                        const double totMiB=obj.value("total_bytes").toDouble()/(1024.0*1024.0);
                        const double spd=obj.value("speed_mib_s").toDouble();
                        busy->setFormat(QString("%1% (%2/%3 MiB, %4 MiB/s)").arg(pct).arg(dlMiB,0,'f',1).arg(totMiB,0,'f',1).arg(spd,0,'f',2));
                        continue;
                    }
                }
                if (!trimmed.isEmpty()) log->appendPlainText(trimmed);
            }
        };
        connect(&process,&QProcess::readyRead,&task,readLog);
        connect(&process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),&task,[&](int code,QProcess::ExitStatus status){
            readLog();finish(code==0 && status==QProcess::NormalExit);
        });
        connect(&process,&QProcess::errorOccurred,&task,[&](QProcess::ProcessError error){
            if (error==QProcess::FailedToStart) {log->appendPlainText(process.errorString());finish(false);}
        });
        connect(closeButton,&QPushButton::clicked,&task,&QDialog::reject);
        controller.setSetupRunning(true);
        process.start();
        task.exec();
        if (process.state()!=QProcess::NotRunning) {
            process.kill();
            process.waitForFinished(3000);
        }
        controller.setSetupRunning(false);
        if (success) {
            models=scanModels(checkpointRoot);
            refreshModels();
            updateSummary();
        }
        updateDownloadButtons();
        fill();
        controller.startNext();
    };
    connect(speech,&QAction::triggered,&dialog,[&] {
        struct Speech { QString id, repo, revision, license; qint64 bytes; };
        const QList<Speech> pins{
            {"whisper-large-v3-turbo","openai/whisper-large-v3-turbo","41f01f3fe87f28c78e2fbf8b568835947dd65ed9","MIT",1622443339LL},
            {"Qwen3-ASR-1.7B","Qwen/Qwen3-ASR-1.7B","7278e1e70fe206f11671096ffdd38061171dd6e5","Apache-2.0",4703055333LL}
        };
        QStringList names;
        for (const auto &pin : pins) names.append(pin.id);
        const auto chosen=QInputDialog::getItem(&dialog,trKey("Speech models"),trKey("Model"),names,0,false);
        if (chosen.isEmpty()) return;
        const auto pin=pins.at(names.indexOf(chosen));
        const auto path=QDir(repo).filePath("analysis-models/"+pin.id);
        const auto source="https://huggingface.co/"+pin.repo+"/tree/"+pin.revision;
        if (QFileInfo::exists(path)) {
            QMessageBox::information(&dialog,pin.id,trKey("Present, not verified")+"\n"+path);
            return;
        }
        const auto free=QStorageInfo(repo).bytesAvailable();
        if (free<pin.bytes) {
            QMessageBox::warning(&dialog,pin.id,trKey("Check free space and model folder"));
            return;
        }
        runDownload({"--model",pin.id},trKey("Download speech model?")+"\n"+source+"\n"+
            pin.license+"\n"+QLocale().formattedDataSize(pin.bytes)+" / "+
            QLocale().formattedDataSize(free)+" "+trKey("Free space")+"\n"+path);
    });
    connect(download,&QPushButton::clicked,&dialog,[&]{
        const int i=selected();
        if (i>=0 && i<models.size() && models[i].known && !models[i].installed)
            runDownload({"--model",models[i].id});
    });
    connect(core,&QPushButton::clicked,&dialog,[&]{runDownload({"--core"});});
    connect(prepare,&QPushButton::clicked,&dialog,[&]{
        if (!seed.isEmpty() && (!QFileInfo::exists(repo) || canUpdateBundled())) runDownload({"--prepare-source",seed});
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
    auto *resources=findChild<QDockWidget*>("resourceDock");
    resources->setFloating(false);
    tabifyDockWidget(libraryDock,resources);
    resources->hide();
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
    file->addAction(action("Export private generation settings", [this] {
        const auto path=selectedAudio()["path"].toString();
        if (path.isEmpty()) {
            statusBar()->showMessage(trKey("No track selected"),5000);
            return;
        }
        const auto index=selectedLibraryIndex();
        if (QMessageBox::question(this,windowTitle(),
                trKey("Save a private project including prompts, lyrics and audio codes?"),
                QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
        auto dest=QFileDialog::getSaveFileName(this,trKey("Export private generation settings"),
                                                "generation.private.json","JSON (*.json)");
        if (dest.isEmpty()) return;
        if (!dest.endsWith(".json",Qt::CaseInsensitive)) dest+=".json";
        if (selectedAudio()["path"]!=path || !audioLibrary->exportSettings(index,path,schema,dest))
            QMessageBox::warning(this,windowTitle(),trKey("Could not export file."));
        else statusBar()->showMessage(trKey("Saved"),5000);
    }));
    file->addAction(action("Song details", [this] { editSong(); }));
    file->addAction(action("Export for YoungLion Music Player", [this] {
        const auto path=selectedAudio()["path"].toString();
        if (path.isEmpty()) {
            statusBar()->showMessage(trKey("No track selected"),5000);
            return;
        }
        auto dest=QFileDialog::getSaveFileName(this,trKey("Save track title and local path"),
                                               "history.json","JSON (*.json)");
        if (dest.isEmpty()) return;
        if (!dest.endsWith(".json",Qt::CaseInsensitive)) dest+=".json";
        const auto *item=libraryTable->currentItem();
        if (!item || selectedAudio()["path"]!=path ||
            !audioLibrary->exportPlayer(libraryTable->item(item->row(),0)->data(Qt::UserRole).toInt(),path,dest)) {
            QMessageBox::warning(this,windowTitle(),trKey("Could not export file."));
            return;
        }
        statusBar()->showMessage(trKey("Select this history file in YoungLion Music Player."),8000);
    }));
    auto *preferences=action("Application settings", [this] { showGeneralSettings(); });
    preferences->setShortcut(QKeySequence::Preferences);
    file->addAction(preferences);
    file->addSeparator();
    file->addAction(action("Quit", [this] { close(); }));
    auto *generation = menu("Generation");
    auto *generate = action("Generate", [this] { enqueue(); });
    generation->addAction(generate);
    auto *editAudio=action("Edit selection", [this] { editSelection(); });
    editAudio->setObjectName("editSelectionAction");
    editAudio->setShortcut(QKeySequence("Ctrl+Shift+E"));
    generation->addAction(editAudio);
    cancelAction = action("Cancel", [this] { cancelJob(); });
    resumeAction = action("Resume", [this] { controller.setQueuePaused(false); });
    generation->addAction(cancelAction);
    generation->addAction(resumeAction);
    auto *recover=generation->addAction(QString{});
    recover->setCheckable(true);
    bind("Queue recovery",[recover](const QString &s){ recover->setText(s); });
    connect(recover,&QAction::triggered,this,[this,recover](bool enabled) {
        if (!enabled) {
            stopQueueRecovery();
            return;
        }
        const auto directory=QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
        const auto path=QDir(directory).filePath("unfinished-jobs.json");
        if (QMessageBox::question(this,windowTitle(),trKey("Save private new music jobs and restore unfinished jobs paused?"),
                                  QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) {
            recover->setChecked(false);
            return;
        }
        if (directory.isEmpty() || !startQueueRecovery(path)) {
            recover->setChecked(false);
            QMessageBox::warning(this,windowTitle(),trKey("Cannot open queue recovery. Check the file and other sessions."));
        }
    });
    generation->addAction(action("Import waiting jobs",[this] { transferJobs(true); }));
    generation->addAction(action("Export waiting jobs",[this] { transferJobs(false); }));
    generation->addAction(action("Direct DiT (LM off)", [this] {
        for (const auto *key : {"thinking", "use_format", "use_cot_metas", "use_cot_caption", "use_cot_language"})
            if (auto *check = qobject_cast<QCheckBox *>(fields.value(key))) check->setChecked(false);
    }));
    auto *engine = menu("Engine");
    engine->addAction(action("ACE-Step repository", [this] { chooseRepository(); }));
    engine->addAction(action("Refresh models", [this] { refreshModels(); }));
    engine->addAction(action("Runtime setup", [this] { showRuntimeSetup(); }));
    auto *models=action("Model manager", [this] { showModelManager(); });
    models->setObjectName("modelManagerAction");
    models->setShortcut(QKeySequence("Ctrl+Shift+M"));
    engine->addAction(models);
    engine->addAction(action("Apply model defaults", [this] { applyModelDefaults(); }));
    engine->addAction(action("Engine settings", [this] { chooseEngineSettings(); }));
    engine->addAction(action("Unload model", [this] {
        if (!controller.currentRequest().isEmpty()) {
            statusBar()->showMessage(trKey("Engine busy"), 4000);
            return;
        }
        controller.releaseIdleWorker();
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
    inputs->addAction(editAudio);
    auto *inputButton = new QToolButton(bar);
    bind("Input tools", [inputButton](const QString &s) { inputButton->setText(s); });
    inputButton->setMenu(inputs);
    inputButton->setPopupMode(QToolButton::InstantPopup);
    inputButton->setFocusPolicy(Qt::StrongFocus);
    profileButton->setFocusPolicy(Qt::StrongFocus);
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
    auto *resources=findChild<QDockWidget*>("resourceDock");
    auto *toggle=resources->toggleViewAction();
    toggle->setShortcut(QKeySequence("Ctrl+Shift+R"));
    view->addAction(toggle);
    view->addAction(bar->toggleViewAction());
    connect(toggle,&QAction::triggered,resources,[resources](bool on) {
        if (on) {
            resources->raise();
            resources->widget()->setFocus(Qt::ShortcutFocusReason);
        }
    });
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
    if (controller.busy() &&
        QMessageBox::question(this, windowTitle(), trKey(recoveryLock && saveQueueRecovery()
            ? "Stop and close with unfinished jobs saved for restart?"
            : !controller.currentRequest().isEmpty() ? "Cancel active inference?" : "Discard waiting jobs?")) != QMessageBox::Yes) {
        event->ignore();
        return;
    }
    stopQueueRecovery();
    controller.shutdown();
    if(settings.value("restore-draft",true).toBool())
        settings.setValue("draft", QJsonDocument(project()).toJson(QJsonDocument::Compact));
    else settings.remove("draft");
    if(settings.value("restore-layout",true).toBool()) {
        settings.setValue("geometry", saveGeometry());
        settings.setValue("workspace-v1", saveState(1));
    } else { settings.remove("geometry");settings.remove("workspace-v1"); }
    QMainWindow::closeEvent(event);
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
    auto *lang=new StudioComboBox;
    lang->addItem("English","en");lang->addItem("Türkçe","tr");lang->addItem("Azərbaycan dili","az");
    lang->setCurrentIndex(qMax(0,lang->findData(languageCode)));appearance->addRow(trKey("Language"),lang);
    auto *theme=new StudioComboBox;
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

void Workspace::showSource()
{
    advancedDock->show();
    advancedDock->raise();
    advancedTabs->setCurrentIndex(2);
}

bool Workspace::smokeTest()
{
    resetLayout();
    auto *resources=findChild<QDockWidget*>("resourceDock");
    auto *readings=findChild<QTableWidget*>("resourceReadings");
    auto *editAction=findChild<QAction*>("editSelectionAction");
    auto *modelsAction=findChild<QAction*>("modelManagerAction");
    if (!resources || !resources->isHidden() || !readings || readings->rowCount()!=6 ||
        !editAction || editAction->shortcut().isEmpty() || !modelsAction ||
        modelsAction->shortcut().isEmpty() || resources->toggleViewAction()->shortcut().isEmpty()) return false;
    if (readings->item(0,1)->text()!="—") return false;
    HardwareSample sample;
    sample.ramAvailableMiB=300;
    sample.vramTotalMiB=512;
    sample.vramUsedMiB=432;
    displayResources(readings,sample);
    if (readings->item(0,1)->text()!=QLocale().toString(300)+" MiB" ||
        readings->item(2,1)->text()!=QLocale().toString(80)+" MiB" ||
        readings->item(3,1)->text()!="—") return false;
    displayResources(readings,{});
    if (readings->item(2,1)->text()!="—") return false;
    resources->toggleViewAction()->trigger();
    if (resources->isHidden()) return false;
    resetLayout();
    if (!resources->isHidden()) return false;
    if (schema.isEmpty() || fields.size() != schema.size()) return false;
    if (!tabifiedDockWidgets(libraryDock).contains(trackDock) ||
        dockWidgetArea(logDock) != Qt::BottomDockWidgetArea) return false;
    title->setText("I Divini Sette");
    const auto wideSize=size();
    const auto ordinaryFont=font();
    auto largeFont=ordinaryFont;
    largeFont.setPixelSize(QFontMetrics(ordinaryFont).height()*3/2);
    setFont(largeFont);
    setLanguage("tr");
    queueDock->raise();
    resize(760,480);
    QCoreApplication::processEvents();
    const auto fits=[this](QWidget *widget) {
        auto *area=qobject_cast<QScrollArea *>(queueDock->isAncestorOf(widget) ? queueDock->widget() : centralWidget());
        if (!area || !rect().contains(QRect(area->mapTo(this,QPoint{}),area->size()))) return false;
        const auto point=widget->mapTo(area->widget(),widget->rect().center());
        area->ensureVisible(point.x(),point.y());
        const auto center=widget->mapTo(area->viewport(),widget->rect().center());
        return area->viewport()->rect().contains(center) &&
               widget->width()>=widget->minimumSizeHint().width();
    };
    if (width()>760 || height()>480 || !fits(title) || !fits(lyrics) ||
        !fits(jobPriority) || !fits(pauseButton) || !fits(removeButton) || !fits(retryButton)) {
        qWarning() << "Narrow workspace" << size() << minimumSizeHint()
                   << centralWidget()->geometry() << queueDock->geometry()
                   << lyrics->geometry() << pauseButton->geometry();
        return false;
    }
    setFont(ordinaryFont);
    resize(wideSize);
    libraryDock->raise();
    QCoreApplication::processEvents();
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
        if (readings->accessibleName()!=trKey("Resource monitor") ||
            readings->item(0,0)->text()!=trKey("Available RAM") ||
            editAction->text()!=trKey("Edit selection") || modelsAction->text()!=trKey("Model manager")) return false;
    }
    // Exercise the popup with actual mouse-move events, not merely a QSS
    // selector check. Hover must highlight the row without committing it.
    const bool syntheticPopupSupported = !QGuiApplication::platformName().startsWith("wayland",Qt::CaseInsensitive);
    if (!syntheticPopupSupported)
        qInfo("SKIP synthetic popup hover: Wayland requires a compositor-issued input serial; offscreen CTest covers this assertion. Real pointer interaction remains unverified.");
    const auto checkPopup = [this,syntheticPopupSupported] {
        if (!syntheticPopupSupported) return true;
        StudioComboBox combo(this);
        combo.addItems({"First","Second","Third"});
        combo.setCurrentIndex(0);
        combo.resize(240,36);
        combo.move(12,12);
        combo.show();
        combo.showPopup();
        QCoreApplication::processEvents();
        auto *view = combo.view();
        auto *viewport = view->viewport();
        const auto accent = qApp->palette().color(QPalette::Link);
        const auto moveTo = [&](int row) {
            const auto rect = view->visualRect(combo.model()->index(row,0));
            const QPoint pos = rect.center();
            QMouseEvent event(QEvent::MouseMove, QPointF(pos),
                QPointF(viewport->mapToGlobal(pos)), Qt::NoButton, Qt::NoButton, Qt::NoModifier);
            QCoreApplication::sendEvent(viewport,&event);
            QCoreApplication::processEvents();
        };
        const auto hasAccent = [&](int row) {
            const auto rect = view->visualRect(combo.model()->index(row,0));
            const auto pixmap = viewport->grab();
            const auto image = pixmap.toImage();
            const QPoint sample(rect.right()-8, rect.center().y());
            const QPoint physical(qRound(sample.x()*pixmap.devicePixelRatio()),
                                  qRound(sample.y()*pixmap.devicePixelRatio()));
            return rect.isValid() && image.rect().contains(physical) &&
                   image.pixelColor(physical).rgb()==accent.rgb();
        };
        if (!view->isVisible()) { qCritical("Popup hover test: view not visible"); return false; }
        moveTo(1);
        if (!hasAccent(1) || hasAccent(0) || combo.currentIndex()!=0) {
            qCritical("Popup hover test: second row highlight or committed selection mismatch"); return false;
        }
        moveTo(2);
        if (!hasAccent(2) || hasAccent(1) || combo.currentIndex()!=0) {
            qCritical("Popup hover test: third row highlight or committed selection mismatch"); return false;
        }
        combo.hidePopup();
        return combo.currentIndex()==0;
    };
    setTheme("light");
    if (qApp->styleSheet().isEmpty() || qApp->palette().color(QPalette::Base)!=QColor("#ffffff")) return false;
    if (grab().isNull()) return false;
    const auto checkRendering = [] {
        if (QPixmap(":/studio/styles/checkmark.xpm").isNull() ||
            QPixmap(":/studio/styles/checkmixed.xpm").isNull()) return false;
        QCheckBox check;
        check.setTristate(true);
        check.ensurePolished();
        check.resize(check.sizeHint());
        const auto unchecked = check.grab().toImage();
        check.setCheckState(Qt::Checked);
        const auto checked = check.grab().toImage();
        check.setCheckState(Qt::PartiallyChecked);
        const auto mixed = check.grab().toImage();
        check.setEnabled(false);
        const auto disabled = check.grab().toImage();
        return !unchecked.isNull() && !checked.isNull() && !mixed.isNull() &&
               !disabled.isNull() && unchecked!=checked && checked!=mixed && mixed!=disabled;
    };
    if (!checkRendering() || !checkPopup()) return false;
    setTheme("dark");
    if (qApp->styleSheet().isEmpty() || qApp->palette().color(QPalette::Base)!=QColor("#17191c")) return false;
    if (grab().isNull() || !checkRendering() || !checkPopup()) return false;
    const auto saved=project();
    auto turbo = saved;
    turbo.insert("model","acestep-v15-turbo");
    turbo.insert("guidance_scale",6.0);
    applyProject(turbo);
    auto *hint = findChild<QLabel *>("ditGuidanceHint");
    if (!hint || hint->isHidden() || fields.value("guidance_scale")->isEnabled() ||
        fields.value("use_adg")->isEnabled() || !fields.value("lm_cfg_scale")->isEnabled()) return false;
    if (project().value("guidance_scale").toDouble()!=6.0) return false;
    const auto guidanceRowsVisible=[this](bool visible) {
        for (const auto *key:{"guidance_scale","use_adg","cfg_interval_start","cfg_interval_end"}) {
            auto *field=fields.value(key);
            auto *form=qobject_cast<QFormLayout *>(field->parentWidget()->layout());
            if (!form || field->isHidden()==visible || form->labelForField(field)->isHidden()==visible) return false;
        }
        return true;
    };
    if (!guidanceRowsVisible(false)) return false;
    applyProject(saved);
    if (!hint->isHidden() || !fields.value("guidance_scale")->isEnabled()) return false;
    if (!guidanceRowsVisible(true)) return false;
    applyModelDefaults();
    if(project().value("inference_steps").toInt()!=50 || project().value("shift").toDouble()!=1.0) return false;
    applyProject(saved);
    if(project()!=saved)return false;
    // Inactive GPU preferences must not poison a CPU/legacy request, and
    // switching back must retain the user's opt-in configuration.
    settings.setValue("ace-device","cuda");
    settings.setValue("ace-memory","adaptive");
    settings.setValue("ace-placement-policy","stream");
    settings.setValue("ace-lifecycle-policy","unloading_lazy");
    settings.setValue("ace-stream-backing",true);
    settings.setValue("ace-audio-codec","split");
    settings.setValue("ace-layer-cache-mib",1024);
    settings.setValue("ace-init-lm",true);
    settings.setValue("ace-lm-loader-policy","direct_gpu");
    const auto gpu = engineSettings();
    if (gpu.value("audio_codec").toString()!="split" || gpu.value("stream_cache_mib").toInt()!=1024) return false;
    settings.setValue("ace-memory","safe");
    const auto safe = engineSettings();
    if (safe.value("placement_policy").toString()!="auto" ||
        safe.value("lifecycle_policy").toString()!="auto" ||
        safe.value("audio_codec").toString()!="native" || safe.value("stream_cache_mib").toInt()!=0) return false;
    settings.setValue("ace-memory","adaptive");
    settings.setValue("ace-device","cpu");
    const auto cpu = engineSettings();
    if (cpu.value("placement_policy").toString()!="auto" ||
        cpu.value("lifecycle_policy").toString()!="auto" ||
        cpu.value("audio_codec").toString()!="native" || cpu.value("stream_cache_mib").toInt()!=0 ||
        cpu.value("lm_loader_policy").toString()!="auto") return false;
    settings.setValue("ace-device","cuda");
    if (engineSettings()!=gpu || gpu.value("lm_loader_policy").toString()!="direct_gpu") return false;
    settings.setValue("ace-init-lm",false);
    if (engineSettings().value("lm_loader_policy").toString()!="auto") return false;
    settings.setValue("ace-init-lm",true);
    if (engineSettings()!=gpu) return false;
    // Smoke mode uses an isolated history directory; no real user records.
    const auto historyDir = QFileInfo(settings.fileName()).absolutePath();
    if (!QDir().mkpath(historyDir)) return false;
    const auto alphaPath = QDir(historyDir).filePath("alpha.wav");
    const auto betaPath = QDir(historyDir).filePath("beta.wav");
    for (const auto &path : {alphaPath,betaPath}) {
        QFile file(path);
        if (!file.open(QIODevice::WriteOnly) || file.write("test")!=4) return false;
    }
    const QJsonObject privateDraft{{"prompt","private lyrics"},{"seed",42},{"use_random_seed",false},
        {"source","/private/file.wav"},{"engine","private"},{"values",QJsonObject{{"inference_steps",8}}}};
    if (!audioLibrary->add(QJsonObject{{"title","Alpha"},{"path",alphaPath},{"project",privateDraft}}) ||
        !audioLibrary->add(QJsonObject{{"title","Beta"},{"path",betaPath}})) return false;
    refreshLibrary();
    if (libraryTable->rowCount()!=2) return false;
    auto *alpha = libraryTable->item(1,0);
    libraryTable->selectRow(1);
    if (alpha->data(Qt::UserRole).metaType()!=QMetaType::fromType<int>() ||
        selectedAudio(true)["project"].toObject()!=privateDraft) return false;
    librarySearch->setText("alpha");
    if (libraryTable->rowCount()!=2 || !libraryTable->isRowHidden(0) ||
        libraryTable->isRowHidden(1) || libraryTable->item(1,0)!=alpha ||
        selectedAudio().value("path").toString()!=alphaPath) return false;
    librarySearch->setText("beta");
    if (!libraryTable->isRowHidden(1) || !selectedAudio().isEmpty()) return false;
    librarySearch->clear();
    libraryTable->selectRow(1);
    refreshLibrary();
    if (selectedAudio().value("path").toString()!=alphaPath) return false;
    const auto gammaPath=QDir(historyDir).filePath("gamma.wav");
    if (!QFile::copy(alphaPath,gammaPath) ||
        !audioLibrary->add({{"title","Gamma"},{"path",gammaPath}}) ||
        !selectedAudio().isEmpty()) return false;
    refreshLibrary();
    if (libraryTable->currentRow()!=2 || selectedAudio(true)["project"].toObject()!=privateDraft) return false;
    const auto unchanged=project();
    const auto settingsFile=QDir(historyDir).filePath("generation.json");
    if (audioLibrary->exportSettings(2,betaPath,schema,settingsFile) ||
        audioLibrary->exportSettings(1,betaPath,schema,settingsFile) ||
        !audioLibrary->exportSettings(2,alphaPath,schema,settingsFile) ||
        audioLibrary->exportSettings(2,alphaPath,schema,settingsFile) || project()!=unchanged) return false;
    const auto exported=QJsonDocument::fromJson(readFile(settingsFile)).object();
    const QJsonObject expectedSettings{{"caption","private lyrics"},{"seed",42},
        {"use_random_seed",false},{"inference_steps",8}};
    if (exported!=expectedSettings) return false;
    applyProject(exported);
    const auto restoredSettings=project();
    for (auto it=expectedSettings.begin();it!=expectedSettings.end();++it)
        if (restoredSettings[it.key()]!=it.value()) return false;
    applyProject(unchanged);
    // Exercise external dispatch without running inference. Both GUI and
    // automation enqueue through the same production snapshot function.
    const auto draft=project();
    settings.setValue("ace-repository",historyDir);
    settings.setValue("output-directory",QDir(historyDir).filePath("output"));
    settings.setValue("ace-dit","acestep-v15-turbo");
    settings.setValue("ace-audio-codec","native");
    if (!QDir().mkpath(QDir(historyDir).filePath("checkpoints/acestep-v15-turbo"))) return false;
    pauseButton->click();
    if (!controller.isPaused() || pauseButton->text()!=trKey("Resume")) return false;
    pauseButton->click();
    if (controller.isPaused() || pauseButton->text()!=trKey("Pause queue")) return false;
    pauseButton->click();
    const auto before=queueTable->rowCount();
    const QJsonObject request{{"prompt","Local API test"},{"duration",15},{"seed",42}};
    const auto denied=sessionCommand("generate",request,false);
    if (denied.value("error").toObject().value("code").toString()!="permission_denied") return false;
    auto invalid=request;
    invalid.insert("duration",601);
    if (!sessionCommand("generate",invalid,true).contains("error")) return false;
    invalid=request;invalid.insert("output","/invalid");
    if (!sessionCommand("generate",invalid,true).contains("error") || queueTable->rowCount()!=before) return false;
    const auto accepted=sessionCommand("generate",request,true).value("result").toObject();
    const auto jobId=accepted.value("job_id").toString();
    if (jobId.isEmpty() || !accepted.value("accepted").toBool() || queueTable->rowCount()!=before+1 ||
        controller.waitingCount()!=1 || project()!=draft || controller.workerRunning()) return false;
    const auto job=sessionCommand("job.status",QJsonObject{{"job_id",jobId}},false).value("result").toObject();
    if (job.value("status").toString()!="waiting" || job.value("model").toString()!="acestep-v15-turbo") return false;
    if (sessionCommand("queue.list",{},false).value("result").toObject().value("total").toInt()!=before+1) return false;
    const auto savedParams=controller.records().value(jobId).request.value("params").toObject();
    if (savedParams.value("seed").toInt()!=42 || savedParams.value("audio_duration").toInt()!=15 ||
        savedParams.value("use_random_seed").toBool() || savedParams.value("prompt").toString()!="Local API test") return false;
    if (!controller.setPriority(jobId,1)) return false;
    const auto recovery=QDir(historyDir).filePath("queue-recovery.json");
    if (!startQueueRecovery(recovery) || !QFileInfo::exists(recovery)) return false;
    const auto bundle=waitingJobsJson();
    if (readFile(recovery)!=bundle) return false;
    {
        Workspace second;
        if (second.startQueueRecovery(recovery)) return false;
    }
    stopQueueRecovery();
    if (!QFileInfo::exists(recovery)) return false;
    if (bundle.isEmpty() || bundle.contains(historyDir.toUtf8()) || bundle.contains("\"engine\"")) return false;
    if (!controller.cancelById(jobId)) return false;
    controller.setQueuePaused(false);
    auto document=QJsonDocument::fromJson(bundle).object();
    const auto item=document["jobs"].toArray().first().toObject();
    auto unsafe=item;
    auto unsafeProject=item["project"].toObject();
    unsafe["id"]=QUuid::createUuid().toString(QUuid::WithoutBraces);
    unsafeProject["source"]="/private/input.wav";
    unsafe["project"]=unsafeProject;
    document["jobs"]=QJsonArray{item,unsafe};
    if (importJobsJson(QJsonDocument(document).toJson()) || controller.busy()) return false;
    unsafe=item;
    unsafe["engine"]=QJsonObject{{"env","/tmp/untrusted"}};
    document["jobs"]=QJsonArray{unsafe};
    if (importJobsJson(QJsonDocument(document).toJson()) || controller.busy()) return false;
    unsafe=item;
    unsafeProject=item["project"].toObject();
    unsafeProject["batch_size"]=9999999;
    unsafe["project"]=unsafeProject;
    document["jobs"]=QJsonArray{unsafe};
    if (importJobsJson(QJsonDocument(document).toJson()) || controller.busy()) return false;
    if (importJobsJson(QByteArray(1024*1024+1,' '))) return false;
    document["jobs"]=QJsonArray{item,item};
    if (importJobsJson(QJsonDocument(document).toJson()) || controller.busy()) return false;
    document["jobs"]=QJsonArray{item};
    auto child=item;
    child["id"]=QUuid::createUuid().toString(QUuid::WithoutBraces);
    child["depends_on"]=item["id"];
    document["jobs"]=QJsonArray{child,item};
    if (importJobsJson(QJsonDocument(document).toJson()) || controller.busy()) return false;
    document["jobs"]=QJsonArray{item,child};
    if (!importJobsJson(QJsonDocument(document).toJson())) return false;
    const auto firstId=controller.order().at(controller.order().size()-2);
    const auto secondId=controller.order().last();
    queueTable->selectRow(queueTable->rowCount()-1);
    if (jobDependency->isHidden() || jobDependency->currentData()!=firstId ||
        jobDependency->count()!=2 || jobDependency->findData(secondId)>=0) return false;
    jobDependency->activated(0);
    if (!controller.records().value(secondId).dependency.isEmpty()) return false;
    jobDependency->activated(1);
    const QJsonObject link{{"job_id",secondId},{"depends_on",firstId}};
    if (controller.records().value(secondId).dependency!=firstId ||
        !sessionCommand("job.dependency",link,false).contains("error") ||
        sessionCommand("job.dependency",link,false,true)["result"].toObject()["depends_on"]!=firstId ||
        QJsonDocument::fromJson(waitingJobsJson()).object()["jobs"].toArray().last().toObject()["depends_on"]!=firstId ||
        !controller.cancelById(firstId) || controller.busy() ||
        retryButton->isEnabled() || !jobDependency->isHidden()) return false;
    controller.setQueuePaused(false);
    document["jobs"]=QJsonArray{item};
    document["version"]=99;
    if (importJobsJson(QJsonDocument(document).toJson()) || controller.isPaused()) return false;
    if (!startQueueRecovery(recovery) || !controller.isPaused() || controller.workerRunning() ||
        controller.waitingCount()!=1 || project()!=draft) return false;
    const auto restored=controller.order().last();
    const auto restoredJob=controller.records().value(restored);
    if (restored==jobId || restoredJob.priority!=1 || restoredJob.request["params"]!=savedParams) return false;
    auto temporary=restoredJob.request;
    const auto ephemeral=QUuid::createUuid().toString(QUuid::WithoutBraces);
    temporary["id"]=ephemeral;
    temporary["editPreview"]=true;
    if (!controller.enqueue(temporary) || !waitingJobsJson().isEmpty() ||
        !controller.setPriority(restored,-1) || readFile(recovery)!=waitingJobsJson(true) ||
        readFile(recovery).contains(ephemeral.toUtf8())) return false;
    auto dependent=restoredJob.request;
    const auto linkedId=QUuid::createUuid().toString(QUuid::WithoutBraces);
    dependent["id"]=linkedId;
    if (!controller.enqueue(dependent) || !controller.setDependency(linkedId,ephemeral) ||
        readFile(recovery).contains(linkedId.toUtf8()) || !controller.cancelById(restored) ||
        QFileInfo::exists(recovery) || !controller.cancelById(ephemeral) || controller.busy()) return false;
    stopQueueRecovery();
    {
        QFile invalid(recovery);
        if (!invalid.open(QIODevice::WriteOnly) || invalid.write("broken")!=6) return false;
    }
    if (startQueueRecovery(recovery) || readFile(recovery)!="broken" || controller.busy()) return false;
    controller.setQueuePaused(false);
    QJsonArray many;
    for (int i=0;i<205;++i)
        many.append(QJsonObject{{"title",QString("Track %1").arg(i)},{"path",QString("/album/%1.wav").arg(i)},
                                {"project",QJsonObject{{"seed",i}}}});
    QFile catalog(QDir(historyDir).filePath("large.json"));
    if (!catalog.open(QIODevice::WriteOnly) || catalog.write(QJsonDocument(many).toJson())<=0) return false;
    catalog.close();
    audioLibrary=std::make_unique<AudioLibrary>(catalog.fileName());
    if (!audioLibrary->load()) return false;
    refreshLibrary();
    auto *forward=findChild<QPushButton*>("historyForward");
    auto *back=findChild<QPushButton*>("historyBack");
    if (!forward || !back || back->isEnabled() || libraryTable->rowCount()!=100) return false;
    forward->click();
    forward->click();
    if (forward->isEnabled() || libraryTable->rowCount()!=5) return false;
    libraryTable->selectRow(4);
    if (selectedAudio(true)["project"].toObject()["seed"]!=204) return false;
    back->click();
    if (libraryTable->rowCount()!=100 || !selectedAudio().isEmpty()) return false;
    librarySearch->setText("Track 203");
    if (libraryTable->rowCount()!=1 || forward->isEnabled() || back->isEnabled()) return false;
    libraryTable->selectRow(0);
    if (selectedAudio(true)["project"].toObject()["seed"]!=203) return false;
    librarySearch->clear();
    if (libraryTable->rowCount()!=5 || selectedAudio(true)["project"].toObject()["seed"]!=203) return false;
    setTheme("system");
    return qApp->styleSheet().isEmpty();
}
