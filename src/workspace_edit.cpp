#include "runtime_paths.h"
#include "timeline.h"
#include "workspace.h"
#include "edit.h"
#include "generation_request.h"
#include <QtWidgets>
#include <QMediaPlayer>
#include <QAudioOutput>

namespace {
class Waveform final : public QWidget {
public:
    QList<int> peaks;
    Timeline view;
    int start=0, end=1;
    std::function<void(int,int)> select;
    explicit Waveform(QWidget *parent) : QWidget(parent) { setMinimumHeight(110); setFocusPolicy(Qt::StrongFocus); }
private:
    int anchor=0;
    int timeAt(QMouseEvent *event) const {
        return view.position(event->position().x(),width());
    }
    void keyPressEvent(QKeyEvent *event) override {
        if (event->key()!=Qt::Key_Left && event->key()!=Qt::Key_Right)
            return QWidget::keyPressEvent(event);
        const auto delta=event->key()==Qt::Key_Left?-1:1;
        if (event->modifiers() & Qt::ShiftModifier)
            select(start,qBound(start,end+delta,view.duration));
        else
            select(qBound(0,start+delta,end),end);
    }
    void mousePressEvent(QMouseEvent *event) override { anchor=timeAt(event); }
    void mouseMoveEvent(QMouseEvent *event) override {
        const auto at=timeAt(event);
        select(qMin(anchor,at),qMax(anchor,at));
    }
    void paintEvent(QPaintEvent *) override {
        QPainter painter(this);
        painter.fillRect(rect(),palette().base());
        const double scale=double(width())/(view.right-view.left);
        if (hasFocus()) {
            painter.setPen(palette().highlight().color());
            painter.drawRect(rect().adjusted(0,0,-1,-1));
        }
        auto color=palette().highlight().color();
        color.setAlpha(80);
        painter.fillRect(QRectF((start-view.left)*scale,0,(end-start)*scale,height()),color);
        painter.setPen(palette().text().color());
        if (peaks.isEmpty()) return;
        const int y=height()/2;
        const auto bin=[&](int x) {
            return (view.left+x/scale)*peaks.size()/view.duration;
        };
        for (int x=0;x<width();++x) {
            int peak=0;
            for (int j=qFloor(bin(x)); j<qMin(int(peaks.size()),qCeil(bin(x+1)));++j)
                peak=qMax(peak,peaks.at(j));
            int h=qMax(1,peak*y/32768);
            painter.drawLine(x,y-h,x,y+h);
        }
    }
};
}

void Workspace::editSelection() {
    EditProject edit;
    QTemporaryDir temp;
    if (!temp.isValid()) return;
    const auto selected=selectedAudio();
    const auto track=selected.value("path").toString();
    QMessageBox choose(QMessageBox::Question,trKey("Edit selection"),trKey("Choose edit source"),QMessageBox::Cancel,this);
    auto *fromLibrary=choose.addButton(trKey("Selected track"),QMessageBox::AcceptRole);
    fromLibrary->setEnabled(!track.isEmpty());
    auto *browse=choose.addButton(trKey("Import audio"),QMessageBox::ActionRole);
    auto *open=choose.addButton(trKey("Open edit"),QMessageBox::ActionRole);
    choose.exec();
    auto failed=[&]{ QMessageBox::warning(this,windowTitle(),trKey("Edit unavailable")); };
    if (choose.clickedButton()==open) {
        auto path=QFileDialog::getOpenFileName(this,trKey("Open edit"),{},"*.rse");
        if (path.isEmpty()) return;
        if (!edit.open(path)) {
            const auto moved=QFileDialog::getOpenFileName(this,trKey("Locate matching source"),{},"*.wav");
            if (moved.isEmpty() || !edit.open(path,moved)) return failed();
        }
    } else {
        if (choose.clickedButton()!=browse && choose.clickedButton()!=fromLibrary) return;
        auto source=choose.clickedButton()==browse ?
            QFileDialog::getOpenFileName(this,trKey("Import audio"),{},"Audio (*.wav *.mp3 *.aac *.m4a)") : track;
        if (source.isEmpty()) return;
        auto path=QFileDialog::getSaveFileName(this,trKey("New edit"),{},"*.rse");
        if (path.isEmpty()) return;
        if (!path.endsWith(".rse")) path+=".rse";
        if (source.endsWith(".wav",Qt::CaseInsensitive)) {
            if (!edit.create(path,source)) return failed();
        } else {
            if (QMessageBox::question(this,windowTitle(),trKey("Decode once"))!=QMessageBox::Yes) return;
            if (!edit.importCompressed(path,source)) {
                QMessageBox::warning(this,windowTitle(),trKey("Decode failed"));
                return;
            }
        }
    }

    QDialog dialog(this);
    dialog.setWindowTitle(trKey("Edit selection")+" · "+QFileInfo(edit.source()).fileName());
    dialog.resize(760,540);
    auto *outer=new QVBoxLayout(&dialog);
    auto *scroll=new QScrollArea(&dialog);
    scroll->setWidgetResizable(true);
    scroll->setFrameShape(QFrame::NoFrame);
    auto *body=new QWidget;
    scroll->setWidget(body);
    outer->addWidget(scroll);
    auto *layout=new QVBoxLayout(body);
    auto *wave=new Waveform(&dialog);
    const int duration=int((edit.frames()*1000+edit.rate()-1)/edit.rate());
    wave->view={duration,0,duration,0};
    wave->setAccessibleName(trKey("Selection waveform"));
    wave->setToolTip(trKey("Waveform keys"));
    layout->addWidget(wave);
    auto *range=new QHBoxLayout;
    layout->addLayout(range);
    auto timeInput=[&](int ms) {
        auto *w=new QTimeEdit;
        w->setDisplayFormat("HH:mm:ss.zzz");
        w->setMaximumTime(QTime(0,0).addMSecs(qMin(duration,86399999)));
        w->setTime(QTime(0,0).addMSecs(ms));
        range->addWidget(w);
        return w;
    };
    auto *start=timeInput(duration>=58000?42000:0);
    auto *end=timeInput(qMin(duration,58000));
    start->setAccessibleName(trKey("Selection start"));
    end->setAccessibleName(trKey("Selection end"));
    auto *markers=new QComboBox;
    markers->setAccessibleName(trKey("Saved sections"));
    markers->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon);
    markers->setMinimumContentsLength(12);
    range->addWidget(markers,1);
    auto *saveMarker=new QPushButton(trKey("Save section"));
    saveMarker->setAutoDefault(false);
    range->addWidget(saveMarker);
    auto *navigation=new QHBoxLayout;
    layout->addLayout(navigation);
    auto *zoom=new QPushButton(trKey("Zoom selection"));
    auto *full=new QPushButton(trKey("Full track"));
    auto *snap=new QCheckBox(trKey("Snap to beat"));
    auto *tempo=new QSpinBox;
    tempo->setAccessibleName("BPM");
    tempo->setRange(20,400);
    tempo->setSuffix(" BPM");
    tempo->setValue(120);
    tempo->setEnabled(false);
    for (auto *control : QList<QWidget*>{zoom,full,snap,tempo}) navigation->addWidget(control);
    zoom->setAutoDefault(false);
    full->setAutoDefault(false);
    connect(zoom,&QPushButton::clicked,&dialog,[=] {
        wave->view.zoom(wave->start,wave->end);
        wave->update();
    });
    connect(full,&QPushButton::clicked,&dialog,[=] {
        wave->view.zoom(0,duration);
        wave->update();
    });
    connect(snap,&QCheckBox::toggled,&dialog,[=](bool enabled) {
        tempo->setEnabled(enabled);
        wave->view.bpm=enabled?tempo->value():0;
    });
    connect(tempo,&QSpinBox::valueChanged,&dialog,[=](int value) {
        wave->view.bpm=snap->isChecked()?value:0;
    });
    auto *prompt=new QPlainTextEdit(caption->toPlainText());
    auto *words=new QPlainTextEdit(lyrics->toPlainText());
    auto *inst=new QCheckBox(trKey("Instrumental"));
    inst->setChecked(instrumental->isChecked());
    words->setDisabled(inst->isChecked());
    connect(inst,&QCheckBox::toggled,words,&QWidget::setDisabled);
    prompt->setAccessibleName(trKey("Edit instructions"));
    words->setAccessibleName(trKey("Revised lyrics"));
    layout->addWidget(new QLabel(trKey("Edit instructions")));
    layout->addWidget(prompt);
    layout->addWidget(inst);
    layout->addWidget(new QLabel(trKey("Revised lyrics")));
    layout->addWidget(words);
    auto *actions=new QHBoxLayout;
    layout->addLayout(actions);
    auto button=[&](QString text) {
        auto *b=new QPushButton(trKey(text));
        b->setAutoDefault(false);
        actions->addWidget(b);
        return b;
    };
    auto *analysis=button("Local analysis");
    auto *run=button("Queue repaint");
    auto *cancel=button("Cancel");
    auto *stem=button("Replace stem");
    auto *effects=button("Selection effects");
    auto *effectsMenu=new QMenu(effects);
    effects->setMenu(effectsMenu);
    actions=new QHBoxLayout;
    layout->addLayout(actions);
    auto *original=button("Loop original");
    auto *a=button("Loop A");
    auto *b=button("Loop B");
    auto *stop=button("Stop");
    actions=new QHBoxLayout;
    layout->addLayout(actions);
    auto *accept=button("Accept edit");
    auto *undo=button("Undo");
    auto *redo=button("Redo");
    auto *exportMix=button("Export");
    auto *variants=new QPushButton(trKey("Variants"));
    navigation->addWidget(variants);
    variants->setAutoDefault(false);
    auto *status=new QLabel(trKey("Edit format"));
    status->setWordWrap(true);
    status->setTextFormat(Qt::PlainText);
    layout->addWidget(status);
    const auto before=temp.filePath("before.wav"), after=temp.filePath("after.wav");
    QAudioOutput output;
    std::unique_ptr<QFile> reference;
    QMediaPlayer player;
    player.setAudioOutput(&output);
    auto reset=[&] {
        player.stop();
        player.setSource({});
        b->setEnabled(false);
        accept->setEnabled(false);
    };
    auto refresh=[&] {
        reset();
        if (!edit.render(before)) return false;
        wave->peaks=edit.peaks(before);
        wave->update();
        return true;
    };
    if (!refresh()) return failed();
    auto savePreview=[&] {
        return edit.render(after,true) && edit.autosavePreview();
    };
    auto updateRange=[&] {
        reset();
        wave->start=start->time().msecsSinceStartOfDay();
        wave->end=end->time().msecsSinceStartOfDay();
        if (wave->start<wave->view.left || wave->end>wave->view.right)
            wave->view.zoom(0,duration);
        wave->update();
    };
    connect(start,&QTimeEdit::timeChanged,&dialog,updateRange);
    connect(end,&QTimeEdit::timeChanged,&dialog,updateRange);
    wave->select=[&](int left,int right) {
        start->setTime(QTime(0,0).addMSecs(left));
        end->setTime(QTime(0,0).addMSecs(right));
    };
    updateRange();
    auto populate=[&] {
        QSignalBlocker block(markers);
        markers->clear();
        markers->addItem(trKey("New section"));
        for (const auto &value : edit.sections()) {
            const auto item=value.toObject();
            markers->addItem(QString("%1. %2 %3").arg(markers->count()).arg(item["name"].toString(),
                item["locked"].toBool()?trKey("Locked"):QString()),item["id"].toString());
        }
    };
    populate();
    connect(markers,&QComboBox::activated,&dialog,[&](int row) {
        if (!row) return;
        const auto item=edit.sections().at(row-1).toObject();
        auto ms=[&](qint64 frame) {
            return frame==edit.frames()?duration:int((frame*1000+edit.rate()/2)/edit.rate());
        };
        wave->select(ms(item["a"].toInteger()),ms(item["b"].toInteger()));
    });
    connect(saveMarker,&QPushButton::clicked,&dialog,[&] {
        const int row=markers->currentIndex();
        const auto item=row?edit.sections().at(row-1).toObject():QJsonObject{};
        QDialog form(&dialog);
        form.setWindowTitle(trKey("Save section"));
        QFormLayout fields(&form);
        QLineEdit name(item["name"].toString());
        QPlainTextEdit notes(item["notes"].toString());
        QCheckBox lock(trKey("Locked"));
        lock.setChecked(item["locked"].toBool());
        fields.addRow(trKey("Section name"),&name);
        fields.addRow(trKey("Lyrics and music notes"),&notes);
        fields.addRow(&lock);
        QDialogButtonBox buttons(QDialogButtonBox::Save|QDialogButtonBox::Cancel);
        fields.addRow(&buttons);
        connect(&buttons,&QDialogButtonBox::accepted,&form,&QDialog::accept);
        connect(&buttons,&QDialogButtonBox::rejected,&form,&QDialog::reject);
        if (form.exec()!=QDialog::Accepted) return;
        if (!edit.setSection(markers->currentData().toString(),name.text(),edit.frame(wave->start),
                wave->end==duration?edit.frames():edit.frame(wave->end),lock.isChecked(),notes.toPlainText())) {
            status->setText(trKey("Edit unavailable"));
            return;
        }
        reset();
        populate();
        markers->setCurrentIndex(row?row:markers->count()-1);
        status->setText(trKey("Edit saved"));
    });
    auto writeAudio=[&](auto operation,const QString &error,QString operationName={}) {
        QProgressDialog progress(operationName.isEmpty()?trKey("Encoding audio"):operationName,trKey("Cancel"),0,0,&dialog);
        progress.setWindowTitle(operationName.isEmpty()?trKey("Export"):operationName);
        progress.setMinimumDuration(0);
        bool ok=false;
        std::unique_ptr<QThread> thread(QThread::create([operation,&ok] { ok=operation(); }));
        connect(thread.get(),&QThread::finished,&progress,&QDialog::accept);
        thread->start();
        progress.exec();
        if (!thread->isFinished()) thread->requestInterruption();
        thread->wait();
        if (!ok && !progress.wasCanceled()) QMessageBox::warning(&dialog,windowTitle(),error);
        return ok && (operationName.isEmpty() || !progress.wasCanceled());
    };
    auto play=[&](const QString &file,bool source=false) {
        if (wave->end<=wave->start) return;
        const auto pos=player.position();
        const auto seek=player.playbackState()==QMediaPlayer::PlayingState && pos>=wave->start && pos<wave->end ? pos : wave->start;
        if (source) {
            std::unique_ptr<QFile> checked;
            if (!writeAudio([&checked,&edit] {
                    auto audio=std::make_unique<QFile>();
                    if (!edit.openOriginal(*audio)) return false;
                    audio->moveToThread(qApp->thread());
                    checked=std::move(audio);
                    return true;
                },trKey("Edit unavailable"),trKey("Checking original audio"))) return;
            player.setSourceDevice(checked.get(),QUrl::fromLocalFile(file));
            reference=std::move(checked);
        } else {
            player.setSource(QUrl::fromLocalFile(file));
            reference.reset();
        }
        player.setPosition(seek);
        player.play();
    };
    connect(original,&QPushButton::clicked,&dialog,[&]{ play(edit.source(),true); });
    connect(a,&QPushButton::clicked,&dialog,[&]{ play(before); });
    connect(b,&QPushButton::clicked,&dialog,[&]{ play(after); });
    connect(stop,&QPushButton::clicked,&player,&QMediaPlayer::stop);
    connect(&player,&QMediaPlayer::positionChanged,&dialog,[&](qint64 t) {
        if (player.playbackState()==QMediaPlayer::PlayingState && t>=wave->end && wave->start<wave->end) player.setPosition(wave->start);
    });
    connect(&player,&QMediaPlayer::mediaStatusChanged,&dialog,[&](QMediaPlayer::MediaStatus s) {
        if (s==QMediaPlayer::EndOfMedia && wave->start<wave->end) {
            player.setPosition(wave->start);
            player.play();
        }
    });
    QString job;
    QJsonObject resultMeta;
    connect(&controller,&GenerationController::previewReady,&dialog,[&](const QString &id,const QJsonObject &meta) {
        if (id==job) resultMeta=meta;
    });
    qint64 base=0;
    auto busy=[&](bool active) {
        for (QWidget *widget : QList<QWidget*>{original,variants,analysis,markers,saveMarker,start,end,wave,run,undo,redo,prompt,words,inst,stem,effects})
            widget->setDisabled(active);
        words->setDisabled(active || inst->isChecked());
        cancel->setEnabled(active);
    };
    busy(false);
    connect(cancel,&QPushButton::clicked,&dialog,[&]{ controller.cancelById(job); });
    connect(analysis,&QPushButton::clicked,&dialog,[&] {
        if (!job.isEmpty() || controller.isPaused()) {
            status->setText(trKey("Check selection and queue"));
            return;
        }
        const auto model=QInputDialog::getItem(&dialog,trKey("Local analysis"),trKey("Full mix on CPU"),
            analysisModels(),0,false);
        if (model.isEmpty()) return;
        const auto suggested=settings.value("adapter-folder/"+model,
                QDir(engineSettings()["repo"].toString()).filePath("analysis-models/"+model)).toString();
        const auto directory=QFileDialog::getExistingDirectory(&dialog,trKey("Local checkpoint"),suggested);
        if (directory.isEmpty()) return;
        QJsonObject params{{"model",model},{"directory",directory},{"source",before},{"revision",edit.revision()}};
        if (model=="RVC") {
            const auto right=wave->end==duration ? edit.frames() : edit.frame(wave->end);
            if (!edit.writable(edit.frame(wave->start),right) || edit.frames()>50LL*edit.rate()) {
                status->setText(trKey("Choose an unlocked selection in a project up to 50 seconds."));
                return;
            }
            const auto vocal=QFileDialog::getOpenFileName(&dialog,trKey("Aligned vocal stem"),{},"*.wav");
            if (vocal.isEmpty()) return;
            const auto sourceHash=edit.vocalDigest(vocal);
            if (sourceHash.isEmpty()) {
                status->setText(trKey("Stem mix rejected"));
                return;
            }
            if (QMessageBox::question(&dialog,model,
                trKey("Do you have permission to convert this recording and use this voice model?"),
                QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
            const auto digest=QInputDialog::getText(&dialog,model,"rvc.json SHA-256").trimmed().toLower();
            if (!QRegularExpression("^[0-9a-f]{64}$").match(digest).hasMatch()) return;
            bool ok=false;
            params["pitch"]=QInputDialog::getInt(&dialog,model,trKey("Pitch shift (semitones)"),0,-24,24,1,&ok);
            if (!ok) return;
            params["index_percent"]=QInputDialog::getInt(&dialog,model,trKey("Feature index mix (%)"),0,0,100,1,&ok);
            if (!ok) return;
            params["source"]=vocal;
            params["source_sha256"]=sourceHash;
            params["start"]=edit.frame(wave->start);
            params["end"]=right;
            params["authorized"]=true;
            params["manifest_sha256"]=digest;
        }
        if (model.startsWith("Qwen3-TTS") || model=="VoxCPM2" || model=="stable-audio-open-1.0") {
            const auto left=edit.frame(wave->start);
            const auto right=wave->end==duration?edit.frames():edit.frame(wave->end);
            if (!edit.writable(left,right)) {
                status->setText(trKey("Check range and section locks"));
                return;
            }
            params["start"]=left;
            params["end"]=right;
            if (model=="stable-audio-open-1.0") {
                if (right-left<edit.rate() || right-left>47*edit.rate() ||
                    QMessageBox::question(&dialog,model,trKey("Check audio rights"),
                        QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) {
                    status->setText(trKey("Check audio rights"));
                    return;
                }
                params["licensed"]=true;
            } else if (model.startsWith("Qwen3-TTS")) {
                const auto speaker=QInputDialog::getItem(&dialog,model,trKey("Stock voice"),{"Ryan","Vivian"},0,false);
                if (speaker.isEmpty()) return;
                params["speaker"]=speaker;
            }
            if (model=="VoxCPM2" || model.startsWith("Qwen3-TTS")) {
                if (QMessageBox::question(&dialog,model,trKey("Do you have permission to use this voice model?"),
                        QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
                params["authorized"]=true;
            }
            const auto line=QInputDialog::getMultiLineText(&dialog,model,trKey("New layer text"));
            if (line.trimmed().isEmpty() || line.size()>500) return;
            params["text"]=line;
            bool ok=false;
            params["seed"]=QInputDialog::getInt(&dialog,model,"Seed",0,0,2147483647,1,&ok);
            if (!ok) return;
            params["level"]=QInputDialog::getInt(&dialog,model,trKey("Layer level"),25,1,100,1,&ok);
            if (!ok) return;
        }
        if (model=="hdemucs_high_trained") {
            const auto digest=QInputDialog::getText(&dialog,model,"SHA-256").trimmed().toLower();
            if (!QRegularExpression("^[0-9a-f]{64}$").match(digest).hasMatch()) return;
            params["sha256"]=digest;
            const auto only=trKey("Stems only");
            const auto next=QInputDialog::getItem(&dialog,model,trKey("Transcribe vocals"),
                {only,"whisper-large-v3-turbo","Qwen3-ASR-1.7B"},0,false);
            if (next.isEmpty()) return;
            if (next!=only) {
                const auto location=settings.value("adapter-folder/"+next,
                QDir(engineSettings()["repo"].toString()).filePath("analysis-models/"+next)).toString();
                const auto checkpoint=QFileDialog::getExistingDirectory(&dialog,trKey("Local checkpoint"),location);
                if (checkpoint.isEmpty()) return;
                params["followup"]=QJsonObject{{"model",next},{"directory",checkpoint}};
            }
        }
        const auto next=params.value("followup").toObject()["model"].toString();
        const auto route=next.isEmpty()?model:model+" + "+next;
        auto engine=engineSettings();
        const auto key="adapter-env/"+route;
        if (settings.contains(key)) {
            const auto interpreter=isolatedPython(settings.value(key).toString());
            if (interpreter.isEmpty()) {
                status->setText(trKey("Choose a virtual environment without system packages."));
                return;
            }
            engine["env"]=interpreter;
        }
        const auto folder=QFileDialog::getExistingDirectory(&dialog,trKey("Export analysis"));
        if (folder.isEmpty()) return;
        reset();
        job=QUuid::createUuid().toString(QUuid::WithoutBraces);
        resultMeta={};
        QJsonObject request{{"id",job},{"op","audio_task"},{"editPreview",true},{"engine",engine},
                            {"output",folder},{"params",params}};
        busy(true);
        status->setText(trKey("Full mix on CPU"));
        if (!controller.enqueue(request)) { job.clear(); busy(false); status->setText(trKey("Failed")); }
    });
    auto queueRepaint=[&](int extra) {
        if (!extra && !edit.writable(edit.frame(wave->start),wave->end==duration?edit.frames():edit.frame(wave->end))) {
            status->setText(trKey("Check range and section locks"));
            return;
        }
        if (!job.isEmpty() || controller.isPaused() || (!extra && wave->end-wave->start<10) ||
            duration>3600000-extra*1000) {
            status->setText(trKey("Check selection and queue"));
            return;
        }
        reset();
        auto snapshot=project();
        snapshot["input_mode"]="manual";
        snapshot["task_type"]="repaint";
        snapshot["source"]=before;
        snapshot["caption"]=prompt->toPlainText();
        snapshot["lyrics"]=words->toPlainText();
        snapshot["instrumental"]=inst->isChecked();
        snapshot["audio_format"]="wav";
        snapshot["batch_size"]=1;
        snapshot["use_format"]=false;
        snapshot["chunk_mask_mode"]="explicit";
        const double original=double(edit.frames())/edit.rate();
        if (extra) {
            const auto padded=temp.filePath(QUuid::createUuid().toString(QUuid::WithoutBraces)+".wav");
            if (!writeAudio([before,padded,extra] {
                    return EditProject::padForExtension(before,padded,extra);
                },trKey("Edit unavailable"))) return;
            snapshot["source"]=padded;
        }
        snapshot["audio_duration"]=original+extra;
        snapshot["repainting_start"]=extra?original:wave->start/1000.;
        snapshot["repainting_end"]=extra?original+extra:wave->end/1000.;
        QString error;
        auto request=generationRequest(snapshot,schema,engineSettings(),temp.path(),&error);
        if (request.isEmpty()) { status->setText(trKey(error)); return; }
        request["editPreview"]=true;
        if (extra) request["extensionSeconds"]=extra;
        resultMeta={};
        base=edit.revision();
        job=request["id"].toString();
        busy(true);
        status->setText(extra?trKey("Extend with ACE-Step"):trKey("Queue repaint"));
        if (!controller.enqueue(request)) { job.clear(); busy(false); status->setText(trKey("Failed")); }
    };
    connect(run,&QPushButton::clicked,&dialog,[&]{ queueRepaint(0); });
    auto *extend=effectsMenu->addAction(trKey("Extend with ACE-Step"));
    extend->setEnabled(duration<=3599000);
    connect(extend,&QAction::triggered,&dialog,[&] {
        bool ok=false;
        const int limit=(3600000-duration)/1000;
        const auto seconds=QInputDialog::getInt(&dialog,trKey("Extend with ACE-Step"),
            trKey("Seconds to append"),qMin(10,limit),1,limit,1,&ok);
        if (ok) queueRepaint(seconds);
    });
    connect(&controller,&GenerationController::stateChanged,&dialog,[&](int row,QString state,QString message) {
        if (job.isEmpty() || controller.order().value(row)!=job) return;
        if (state!="Completed" && state!="Cancelled" && state!="Failed") return;
        const auto record=controller.records().value(job);
        job.clear();
        busy(false);
        if (state!="Completed") { status->setText(message.isEmpty()?trKey(state):message); return; }
        if (record.request["op"]=="audio_task") {
            const auto folder=QDir(record.request["output"].toString()).filePath(record.request["id"].toString());
            status->setText(trKey("Export analysis")+" — "+folder);
            auto recipe=record.request["params"].toObject();
            if (recipe["model"]=="RVC") {
                const auto right=wave->end==duration ? edit.frames() : edit.frame(wave->end);
                const auto sourceHash=recipe["source_sha256"].toString();
                const auto outputHash=resultMeta["output_sha256"].toString();
                if (sourceHash.isEmpty() || outputHash.isEmpty() ||
                    recipe["start"].toInteger(-1)!=edit.frame(wave->start) || recipe["end"].toInteger(-1)!=right ||
                    !edit.proposeStem(recipe["source"].toString(),QDir(folder).filePath("converted.wav"),
                                      edit.frame(wave->start),right,recipe["revision"].toInteger(),false,
                                      sourceHash,outputHash)
                    || !savePreview()) {
                    status->setText(trKey("Stem mix rejected"));
                    return;
                }
                b->setEnabled(true);
                accept->setEnabled(true);
                status->setText(trKey("Compare the variant"));
                return;
            }
            const bool layer=recipe.contains("level");
            if (layer || recipe["model"]=="DeepFilterNet3") {
                const auto path=QDir(folder).filePath(layer?"mix.wav":"clean.wav");
                recipe.remove("directory");
                recipe.remove("source");
                recipe["job"]=record.request["id"];
                recipe["target"]=layer?"layer":"speech";
                if (edit.propose(path,edit.frame(wave->start),
                        wave->end==duration?edit.frames():edit.frame(wave->end),
                        recipe["revision"].toInteger(),recipe)
                        && savePreview()) {
                    b->setEnabled(true);
                    accept->setEnabled(true);
                } else status->setText(trKey("Edit unavailable"));
                return;
            }
            QFile text(QDir(folder).filePath("transcript.txt"));
            if (text.open(QIODevice::ReadOnly) && text.size()<1024*1024) {
                bool ok=false;
                const auto corrected=QInputDialog::getMultiLineText(&dialog,trKey("Correct transcript"),
                    "TXT",QString::fromUtf8(text.readAll()),&ok).toUtf8();
                if (ok && !corrected.trimmed().isEmpty()) {
                    QSaveFile out(QDir(folder).filePath("corrected.txt"));
                    if (!out.open(QIODevice::WriteOnly) || out.write(corrected)!=corrected.size() || !out.commit())
                        status->setText(trKey("Edit unavailable"));
                }
            }
            return;
        }
        auto recipe=record.request["params"].toObject();
        recipe["checkpoint"]=recipe.value("model").toString(record.request["engine"].toObject()["config"].toString());
        if (resultMeta.contains("seed")) recipe["effective_seed"]=resultMeta.value("seed");
        recipe["job"]=record.request["id"];
        recipe["target"]="mix";
        const auto path=record.outputs.at(0).toObject()["path"].toString();
        const int extra=record.request["extensionSeconds"].toInt();
        if (extra) {
            if (path.isEmpty() || edit.revision()!=base) return failed();
            auto dest=QFileDialog::getSaveFileName(&dialog,trKey("Save extended WAV"),{},"WAV (*.wav)");
            if (dest.isEmpty()) { status->setText(trKey("Cancelled")); return; }
            if (!dest.endsWith(".wav",Qt::CaseInsensitive)) dest+=".wav";
            if (writeAudio([before,path,dest,extra] {
                    return EditProject::finishExtension(before,path,dest,extra);
                },trKey("Edit unavailable"))) status->setText(trKey("Edit saved")+" — "+dest);
            else status->setText(trKey("Edit unavailable"));
            return;
        }
        if (path.isEmpty() || !edit.propose(path,edit.frame(wave->start),
            wave->end==duration?edit.frames():edit.frame(wave->end),base,recipe) || !savePreview()) {
            status->setText(trKey("Edit unavailable"));
            return;
        }
        b->setEnabled(true);
        accept->setEnabled(true);
        status->setText(trKey("Compare the variant"));
    });
    auto *mixer=effectsMenu->addAction(trKey("Mix aligned tracks"));
    connect(mixer,&QAction::triggered,&dialog,[&] {
        QDialog form(&dialog);
        form.setWindowTitle(trKey("Mix aligned tracks"));
        form.resize(740,420);
        QVBoxLayout layout(&form);
        auto *hint=new QLabel(trKey("The tracks replace the selection. Locked tracks stay at 100% even in solo."));
        hint->setWordWrap(true);
        layout.addWidget(hint);
        auto *table=new QTableWidget(0,5);
        table->setHorizontalHeaderLabels({trKey("File"),trKey("Gain (%)"),trKey("Mute track"),
                                          trKey("Solo track"),trKey("Locked")});
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
        table->horizontalHeader()->setSectionResizeMode(0,QHeaderView::Stretch);
        table->setSelectionBehavior(QAbstractItemView::SelectRows);
        table->setSelectionMode(QAbstractItemView::SingleSelection);
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        layout.addWidget(table);
        auto *buttons=new QDialogButtonBox(QDialogButtonBox::Cancel);
        auto *add=buttons->addButton(trKey("Add WAV"),QDialogButtonBox::ActionRole);
        auto *remove=buttons->addButton(trKey("Remove"),QDialogButtonBox::ActionRole);
        auto *preview=buttons->addButton(trKey("Preview mix"),QDialogButtonBox::AcceptRole);
        buttons->button(QDialogButtonBox::Cancel)->setText(trKey("Cancel"));
        layout.addWidget(buttons);
        const auto update=[&] {
            add->setEnabled(table->rowCount()<16);
            preview->setEnabled(table->rowCount()>0);
            auto *current=qobject_cast<QCheckBox*>(table->cellWidget(table->currentRow(),4));
            remove->setEnabled(current && !current->isChecked());
        };
        bool unlock=false;
        const auto append=[&](const QJsonObject &track) {
            const int row=table->rowCount();
            table->insertRow(row);
            const auto path=track["path"].toString();
            auto *item=new QTableWidgetItem(path);
            item->setData(Qt::UserRole,track);
            table->setItem(row,0,item);
            auto *gain=new QSpinBox;
            gain->setRange(0,200);
            gain->setValue(track["gain"].toInt(100));
            gain->setAccessibleName(trKey("Gain (%)")+" "+path);
            table->setCellWidget(row,1,gain);
            auto flag=[&](int column,QString key) {
                auto *box=new QCheckBox;
                box->setAccessibleName(table->horizontalHeaderItem(column)->text()+" "+path);
                box->setChecked(track[key].toBool());
                table->setCellWidget(row,column,box);
                return box;
            };
            auto *mute=flag(2,"mute"), *solo=flag(3,"solo"), *lock=flag(4,"locked");
            const auto protect=[=](bool checked) {
                if (checked) { gain->setValue(100); mute->setChecked(false); solo->setChecked(false); }
                gain->setDisabled(checked);
                mute->setDisabled(checked);
                solo->setDisabled(checked);
            };
            protect(lock->isChecked());
            connect(lock,&QCheckBox::toggled,&form,[&,protect](bool checked) {
                if (!checked) unlock=true;
                protect(checked);
                update();
            });
            table->resizeRowToContents(row);
        };
        const auto existing=edit.tracks();
        if (existing.size()>16) return failed();
        for (const auto &track : existing) append(track.toObject());
        update();
        connect(table,&QTableWidget::currentCellChanged,&form,update);
        connect(add,&QPushButton::clicked,&form,[&] {
            const auto path=QFileDialog::getOpenFileName(&form,trKey("Add WAV"),{},"*.wav");
            if (!path.isEmpty()) { append({{"path",path},{"gain",100}}); update(); }
        });
        connect(remove,&QPushButton::clicked,&form,[&] {
            table->removeRow(table->currentRow());
            update();
        });
        connect(buttons,&QDialogButtonBox::accepted,&form,&QDialog::accept);
        connect(buttons,&QDialogButtonBox::rejected,&form,&QDialog::reject);
        if (form.exec()!=QDialog::Accepted) return;
        QJsonArray tracks;
        for (int row=0;row<table->rowCount();++row) {
            auto track=table->item(row,0)->data(Qt::UserRole).toJsonObject();
            track["gain"]=qobject_cast<QSpinBox*>(table->cellWidget(row,1))->value();
            const auto checked=[&](int col){return qobject_cast<QCheckBox*>(table->cellWidget(row,col))->isChecked();};
            track["mute"]=checked(2);
            track["solo"]=checked(3);
            track["locked"]=checked(4);
            tracks.append(track);
        }
        reset();
        const auto right=wave->end==duration?edit.frames():edit.frame(wave->end);
        const auto left=edit.frame(wave->start);
        auto candidate=edit;
        if (!writeAudio([&candidate,tracks,left,right,unlock,after] {
                return candidate.proposeTracks(tracks,left,right,unlock) && candidate.render(after,true);
            },trKey("Stem mix rejected"),trKey("Mix aligned tracks"))) return;
        if (!candidate.autosavePreview()) return failed();
        edit=std::move(candidate);
        b->setEnabled(true);
        accept->setEnabled(true);
        status->setText(trKey("Compare the variant"));
    });
    auto *crossfade=effectsMenu->addAction(trKey("Crossfade to aligned WAV"));
    connect(crossfade,&QAction::triggered,&dialog,[&] {
        const auto path=QFileDialog::getOpenFileName(&dialog,trKey("Crossfade to aligned WAV"),{},"*.wav");
        if (path.isEmpty()) return;
        reset();
        const auto right=wave->end==duration ? edit.frames() : edit.frame(wave->end);
        if (!edit.proposeCrossfade(path,edit.frame(wave->start),right) || !savePreview()) {
            status->setText(trKey("Edit unavailable"));
            return;
        }
        b->setEnabled(true);
        accept->setEnabled(true);
        status->setText(trKey("Compare the variant"));
    });
    for (bool rising : {true,false}) {
        auto *action=effectsMenu->addAction(rising ? trKey("Fade in") : trKey("Fade out"));
        connect(action,&QAction::triggered,&dialog,[&,rising] {
            reset();
            const auto right=wave->end==duration ? edit.frames() : edit.frame(wave->end);
            if (!edit.proposeFade(edit.frame(wave->start),right,rising) || !savePreview()) {
                status->setText(trKey("Edit unavailable"));
                return;
            }
            b->setEnabled(true);
            accept->setEnabled(true);
            status->setText(trKey("Compare the variant"));
        });
    }
    connect(stem,&QPushButton::clicked,&dialog,[&] {
        const auto oldStem=QFileDialog::getOpenFileName(&dialog,trKey("Current aligned stem"),{},"*.wav");
        if (oldStem.isEmpty()) return;
        const auto newStem=QFileDialog::getOpenFileName(&dialog,trKey("Replacement aligned stem"),{},"*.wav");
        if (newStem.isEmpty()) return;
        reset();
        const auto right=wave->end==duration ? edit.frames() : edit.frame(wave->end);
        if (!edit.proposeStem(oldStem,newStem,edit.frame(wave->start),right,edit.revision(),false)
            || !savePreview()) {
            status->setText(trKey("Stem mix rejected"));
            return;
        }
        b->setEnabled(true);
        accept->setEnabled(true);
        status->setText(trKey("Compare the variant"));
    });
    connect(variants,&QPushButton::clicked,&dialog,[&] {
        const auto left=edit.frame(wave->start);
        const auto right=wave->end==duration?edit.frames():edit.frame(wave->end);
        const auto list=edit.variants(left,right);
        QMenu menu(&dialog);
        auto *keep=menu.addAction(trKey("Keep variant"));
        keep->setEnabled(accept->isEnabled());
        auto *clean=menu.addAction(trKey("Clean unused patches"));
        menu.addSeparator();
        for (const auto &value : list) {
            const auto item=value.toObject();
            auto *action=menu.addAction(item["label"].toString().replace("&","&&"));
            action->setData(item["id"].toString());
        }
        auto *choice=menu.exec(variants->mapToGlobal(variants->rect().bottomLeft()));
        if (!choice) return;
        if (choice==keep) {
            const auto label=QInputDialog::getText(&dialog,trKey("Keep variant"),trKey("Name"));
            if (!label.isEmpty() && !edit.saveVariant(label)) failed();
        } else if (choice==clean) {
            if (QMessageBox::question(&dialog,windowTitle(),trKey("Clean unused patches"),
                    QMessageBox::Yes|QMessageBox::No,QMessageBox::No)==QMessageBox::Yes && !edit.cleanUnused()) failed();
        } else {
            reset();
            if (!edit.recallVariant(choice->data().toString(),left,right) || !edit.render(after,true)) return failed();
            b->setEnabled(true);
            accept->setEnabled(true);
            status->setText(choice->text());
        }
    });
    auto commit=[&](int step) {
        if (!(step ? edit.move(step) : edit.accept())) { status->setText(trKey("Edit unavailable")); return; }
        if (!refresh()) { failed(); dialog.reject(); return; }
        status->setText(trKey("Edit saved"));
    };
    connect(accept,&QPushButton::clicked,&dialog,[&]{ commit(0); });
    connect(undo,&QPushButton::clicked,&dialog,[&]{ commit(-1); });
    connect(redo,&QPushButton::clicked,&dialog,[&]{ commit(1); });
    effectsMenu->addSeparator();
    enum class Clip { Crop, Split, Merge };
    auto clipAction=[&](Clip mode,const QString &title) {
        connect(effectsMenu->addAction(title),&QAction::triggered,&dialog,[&,mode,title] {
            const auto left=edit.frame(wave->start);
            const auto right=wave->end==duration ? edit.frames() : edit.frame(wave->end);
            QString incoming;
            if (mode==Clip::Merge) {
                incoming=QFileDialog::getOpenFileName(&dialog,title,{},"WAV (*.wav)");
                if (incoming.isEmpty()) return;
            }
            const bool split=mode==Clip::Split;
            auto path=QFileDialog::getSaveFileName(&dialog,title,{},split ? QString{} : "WAV (*.wav)");
            if (path.isEmpty()) return;
            if (!split && !path.endsWith(".wav",Qt::CaseInsensitive)) path+=".wav";
            if (QFileInfo::exists(path) || QFileInfo(path).isSymLink()) {
                QMessageBox::warning(&dialog,windowTitle(),trKey("Choose a new file name"));
                return;
            }
            if (writeAudio([=] {
                if (split) return EditProject::split(before,path,left);
                if (mode==Clip::Crop) return EditProject::crop(before,path,left,right);
                return EditProject::merge(before,incoming,path);
            },trKey("Edit unavailable"))) status->setText(trKey("Edit saved"));
        });
    };
    clipAction(Clip::Crop,trKey("Crop selection to WAV"));
    clipAction(Clip::Split,trKey("Split at selection start into new folder"));
    clipAction(Clip::Merge,trKey("Append WAV to mix and save"));
    connect(exportMix,&QPushButton::clicked,&dialog,[&] {
        QString filter="WAV (*.wav)";
        auto path=QFileDialog::getSaveFileName(&dialog,trKey("Export"),{},
            "WAV (*.wav);;FLAC (*.flac);;MP3 (*.mp3);;Opus (*.opus)",&filter);
        if (path.isEmpty()) return;
        const auto suffix=filter.section("*",1,1).chopped(1);
        if (!path.endsWith(suffix,Qt::CaseInsensitive)) path+=suffix;
        if (QFileInfo::exists(path) || QFileInfo(path).isSymLink()) {
            QMessageBox::warning(&dialog,windowTitle(),trKey("Choose a new file name"));
            return;
        }
        if (suffix==".wav") {
            if (!edit.render(path)) return failed();
        } else {
            if (!writeAudio([before,path] { return EditProject::encodeMix(before,path); },
                            trKey("Check FFmpeg, codec support and free disk space."))) return;
        }
        status->setText(trKey("Edit saved"));
    });
    const auto saved=edit.preview();
    if (!saved.isEmpty()) {
        const auto answer=QMessageBox::question(this,dialog.windowTitle(),trKey("Recover the last preview?"),
            QMessageBox::Yes|QMessageBox::No|QMessageBox::Cancel,QMessageBox::Yes);
        if (answer==QMessageBox::Cancel) return;
        if (answer==QMessageBox::No) {
            if (!edit.discardPreview()) return failed();
        } else {
            if (!edit.recoverPreview(after)) return failed();
            auto ms=[&](qint64 frame) {
                return frame==edit.frames()?duration:int((frame*1000+edit.rate()/2)/edit.rate());
            };
            wave->select(ms(saved["a"].toInteger()),ms(saved["b"].toInteger()));
            b->setEnabled(true);
            accept->setEnabled(true);
            status->setText(trKey("Compare the variant"));
        }
    }
    dialog.exec();
    disconnect(&controller,nullptr,&dialog,nullptr);
    if (!job.isEmpty()) controller.cancelById(job);
    if (!edit.discardPreview()) failed();
}
