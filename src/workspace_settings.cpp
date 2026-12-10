#include "workspace.h"
#include "combo_popup.h"
#include "runtime_paths.h"
#include <QtWidgets>
#include <QJsonDocument>
#include <QDir>
#include <QFileInfo>
#include <QStandardPaths>

QJsonObject Workspace::engineSettings() const
{
    QJsonObject engine{
        {"repo", settings.value("ace-repository", defaultAceRepository()).toString()},
        {"env", settings.value("ace-env", defaultPythonEnvironment()).toString()},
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
        {"stream_cache_mib", settings.value("ace-layer-cache-mib", 0).toInt()},
        {"audio_codec", settings.value("ace-audio-codec", "native").toString()},
        {"cpu_threads", settings.value("ace-cpu-threads", 0).toInt()},
        {"quantization", settings.value("ace-quant", "off").toString()},
        {"init_llm", settings.value("ace-init-lm", true).toBool()},
        {"lm_loader_policy", settings.value("ace-lm-loader-policy", settings.contains("ace-low-memory-lm") && settings.value("ace-low-memory-lm").toBool() ? QString("bf16_host") : QString("auto")).toString()},
        {"offload", true}, {"offload_dit", true}, {"flash", false}, {"oom_retry", true}
    };
    // Saved preferences are independent of the effective job configuration.
    // Disabled GPU-only controls must never leak into a CPU/legacy job.
    const bool adaptiveGpu = engine.value("memory_mode").toString()=="adaptive" &&
                             engine.value("device").toString()!="cpu";
    if (!adaptiveGpu) {
        engine.insert("placement_policy","auto");
        engine.insert("lifecycle_policy","auto");
    }
    if (engine.value("device").toString()=="cpu" || !engine.value("init_llm").toBool())
        engine.insert("lm_loader_policy","auto");
    const auto placement = engine.value("placement_policy").toString();
    const bool codecCompatible = adaptiveGpu && engine.value("lifecycle_policy").toString()=="unloading_lazy" &&
        (placement=="auto" || placement=="stream" || placement=="staged" || placement=="sequential");
    if (!codecCompatible) engine.insert("audio_codec","native");
    if (!codecCompatible || engine.value("audio_codec").toString()!="split" ||
        placement!="stream" || !engine.value("stream_checkpoint_backing").toBool())
        engine.insert("stream_cache_mib",0);
    return engine;
}

QString Workspace::outputDirectory() const
{
    const auto music=QStandardPaths::writableLocation(QStandardPaths::MusicLocation);
    const auto fallback=QDir(music.isEmpty()?QDir::homePath():music).filePath("YoungLion Resonance Studio");
    const auto stored=settings.value("output-directory",fallback).toString().trimmed();
    return stored.isEmpty()?fallback:stored;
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
    form.setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
    form.setContentsMargins(12,8,12,12);
    form.setHorizontalSpacing(16);
    form.setVerticalSpacing(8);
    const auto section = [&](const QString &key) {
        auto *label = new QLabel(trKey(key),body);
        label->setObjectName("engineSection");
        auto font = label->font();
        font.setBold(true);
        label->setFont(font);
        form.addRow(label);
    };
    scroll->setWidget(body);
    layout->addWidget(scroll,1);
    section("Runtime and models");
    auto *environment = new QLineEdit(engine.value("env").toString(), &dialog);
    form.addRow(trKey("Python environment"), environment);
    auto *dit = new StudioComboBox(&dialog);
    dit->setEditable(true);
    auto *models = qobject_cast<QComboBox *>(fields.value("model"));
    for (int i = 0; i < models->count(); ++i)
        if (!models->itemData(i).toString().isEmpty()) dit->addItem(models->itemData(i).toString());
    dit->setCurrentText(engine.value("config").toString());
    form.addRow(trKey("Default DiT"), dit);
    auto *lm = new StudioComboBox(&dialog);
    lm->setEditable(true);
    const QDir checkpoints(QDir(engine.value("repo").toString()).filePath("checkpoints"));
    lm->addItems(checkpoints.entryList({"acestep-5Hz-lm-*"}, QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name));
    lm->setCurrentText(engine.value("lm").toString());
    form.addRow(trKey("LM model"), lm);
    auto *device = new StudioComboBox(&dialog);
    device->addItems({"cuda", "cpu", "auto"});
    device->setCurrentText(engine.value("device").toString());
    form.addRow(trKey("Device"), device);
    section("Memory and execution");
    auto *mode = new StudioComboBox(&dialog);
    mode->addItem(trKey("Automatic (adaptive desktop)"), "adaptive");
    mode->addItem(trKey("Legacy automatic"), "auto");
    mode->addItem(trKey("GPU preferred"), "gpu");
    mode->addItem(trKey("GPU priority (stage-wise)"), "gpu_stage");
    mode->addItem(trKey("Safe"), "safe");
    mode->addItem(trKey("Experimental layer streaming"), "stream");
    mode->setCurrentIndex(qMax(0, mode->findData(engine.value("memory_mode").toString())));
    form.addRow(trKey("Memory profile"), mode);
    auto *placement=new StudioComboBox(&dialog);
    placement->addItem(trKey("Automatic placement"),"auto");
    placement->addItem(trKey("Resident GPU"),"resident");
    placement->addItem(trKey("Stage-wise GPU"),"staged");
    placement->addItem(trKey("GPU block streaming"),"stream");
    placement->addItem(trKey("Hybrid RAM + GPU"),"hybrid");
    placement->addItem(trKey("Sequential LM then DiT (experimental)"),"sequential");
    placement->setCurrentIndex(qMax(0,placement->findData(settings.value("ace-placement-policy","auto").toString())));
    placement->setToolTip(trKey("Hybrid keeps LM and VAE on CPU and runs DiT on GPU. Automatic selects a feasible placement from current memory."));
    form.addRow(trKey("Resource placement"),placement);
    auto *lifecycle=new StudioComboBox(&dialog);
    lifecycle->addItem(trKey("Automatic lifecycle"),"auto");
    lifecycle->addItem(trKey("Offloading"),"offloading");
    lifecycle->addItem(trKey("Unloading"),"unloading");
    lifecycle->addItem(trKey("Lazy"),"lazy");
    lifecycle->addItem(trKey("Unloading + Lazy"),"unloading_lazy");
    lifecycle->setCurrentIndex(qMax(0,lifecycle->findData(settings.value("ace-lifecycle-policy","auto").toString())));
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
    auto *cpuThreads = new QSpinBox(&dialog);
    cpuThreads->setRange(0,256);
    cpuThreads->setSpecialValueText(trKey("Auto"));
    cpuThreads->setValue(engine.value("cpu_threads").toInt());
    cpuThreads->setToolTip(trKey("Limit PyTorch intra-op threads for this job. Auto preserves the runtime default."));
    form.addRow(trKey("CPU inference threads"),cpuThreads);
    section("Experimental optimizations");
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
    auto *codec = new StudioComboBox(&dialog);
    codec->addItem(trKey("Native codec"), "native");
    codec->addItem(trKey("Split codec (experimental)"), "split");
    codec->addItem(trKey("Verify codec parity (experimental)"), "verify");
    codec->setCurrentIndex(qMax(0, codec->findData(settings.value("ace-audio-codec","native").toString())));
    form.addRow(trKey("Audio codec"), codec);
    auto *layerCache = new QSpinBox(&dialog);
    layerCache->setRange(0,8192);layerCache->setSingleStep(256);
    layerCache->setSpecialValueText(trKey("Off"));layerCache->setSuffix(" MiB");
    layerCache->setValue(settings.value("ace-layer-cache-mib",0).toInt());
    form.addRow(trKey("GPU layer cache budget"),layerCache);
    auto *codecNotice = new QLabel(trKey("Split codec requires Adaptive, Unloading + Lazy and Turbo text2music. GPU layer cache additionally requires GPU block streaming and checkpoint backing."), &dialog);
    codecNotice->setObjectName("codecNotice");
    codecNotice->setWordWrap(true);
    form.addRow(codecNotice);
    auto *streamNotice = new QLabel(trKey("Experimental streaming uses unquantized eager DiT, CPU VAE, adaptive LM placement and synchronous transfers."), &dialog);
    streamNotice->setObjectName("streamNotice");
    streamNotice->setWordWrap(true);
    form.addRow(streamNotice);
    auto *quant = new StudioComboBox(&dialog);
    // Full precision first: a saved legacy "auto" value maps to it.
    quant->addItem(trKey("Off"), "off");
    quant->addItem("INT8", "int8");
    quant->setCurrentIndex(qMax(0, quant->findData(engine.value("quantization").toString())));
    form.addRow(trKey("Quantization"), quant);
    auto updateStreamControls = [=, this] {
        const bool adaptive=mode->currentData().toString()=="adaptive";
        const bool cudaCapable=device->currentText()!="cpu";
        const bool gpuStage = mode->currentData().toString() == "gpu_stage";
        const bool streaming = cudaCapable && (mode->currentData().toString() == "stream" || gpuStage || adaptive);
        placement->setEnabled(adaptive && cudaCapable);
        lifecycle->setEnabled(adaptive && cudaCapable);
        ramReserve->setEnabled(adaptive);vramReserve->setEnabled(adaptive);idleTimeout->setEnabled(adaptive);
        streamBlocks->setEnabled(streaming);
        streamReserve->setEnabled(streaming);
        streamBudget->setEnabled(streaming);
        backing->setEnabled(streaming);
        streamNotice->setVisible(streaming);
        streamNotice->setText(trKey(adaptive ? "Automatic placement prefers GPU, uses hybrid execution when RAM permits, and preserves desktop memory reserves." : gpuStage ? "GPU priority uses whole-component CUDA execution when possible, with block streaming fallback and GPU VAE." : "Experimental streaming uses unquantized eager DiT, CPU VAE, adaptive LM placement and synchronous transfers."));
        quant->setEnabled(cudaCapable && !streaming);
    };
    connect(mode, qOverload<int>(&QComboBox::currentIndexChanged), &dialog, updateStreamControls);
    connect(device, qOverload<int>(&QComboBox::currentIndexChanged), &dialog, updateStreamControls);
    updateStreamControls();
    auto updateCodecControls = [=] {
        const bool compatible = mode->currentData().toString()=="adaptive" &&
            lifecycle->currentData().toString()=="unloading_lazy" && device->currentText()!="cpu" &&
            (placement->currentData().toString()=="auto" || placement->currentData().toString()=="stream" ||
             placement->currentData().toString()=="staged" || placement->currentData().toString()=="sequential");
        codec->setEnabled(compatible);
        const bool cacheCompatible = compatible && codec->currentData().toString()=="split" &&
            placement->currentData().toString()=="stream" && backing->isChecked();
        layerCache->setEnabled(cacheCompatible);
    };
    for (auto *combo : {mode, lifecycle, placement, device, codec})
        connect(combo, qOverload<int>(&QComboBox::currentIndexChanged), &dialog, updateCodecControls);
    connect(backing, &QCheckBox::toggled, &dialog, updateCodecControls);
    updateCodecControls();
    section("Language model");
    auto *enableLm = new QCheckBox(&dialog);
    enableLm->setChecked(engine.value("init_llm").toBool());
    form.addRow(trKey("Enable LM"), enableLm);
    auto *lmLoader=new StudioComboBox(&dialog);
    lmLoader->addItem(trKey("Automatic loader"),"auto");
    lmLoader->addItem(trKey("Native ACE loader"),"standard");
    lmLoader->addItem(trKey("Low-memory BF16 host loader"),"bf16_host");
    lmLoader->addItem(trKey("Direct GPU BF16 (experimental)"),"direct_gpu");
    const auto savedLoader = settings.value("ace-lm-loader-policy", settings.value("ace-low-memory-lm",false).toBool() ? QString("bf16_host") : QString("auto")).toString();
    lmLoader->setCurrentIndex(qMax(0,lmLoader->findData(savedLoader)));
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
    settings.setValue("ace-audio-codec", codec->currentData().toString());
    settings.setValue("ace-layer-cache-mib", layerCache->value());
    settings.setValue("ace-cpu-threads", cpuThreads->value());
    settings.setValue("ace-quant", quant->currentData().toString());
    settings.setValue("ace-init-lm", enableLm->isChecked());
    settings.setValue("ace-lm-loader-policy", lmLoader->currentData().toString());
    updateSummary();updateModelTooltip();
}

