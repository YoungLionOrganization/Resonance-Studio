#include "audio_player.h"
#include <QtWidgets>
#include <QUrl>
#include <QFileInfo>
#include <limits>

namespace {
QString clockText(qint64 ms)
{
    const auto seconds = qMax<qint64>(0, ms / 1000);
    return QString("%1:%2").arg(seconds / 60).arg(seconds % 60, 2, 10, QChar('0'));
}
}
AudioPlayer::AudioPlayer(QMainWindow *window) : QObject(window)
{
    player.setAudioOutput(&audio);
    bar = new QToolBar(window);
    bar->setObjectName("playerToolbar");
    bar->setMovable(false);
    window->addToolBar(Qt::BottomToolBarArea, bar);
    playButton = new QPushButton;
    stopButton = new QPushButton;
    name = new QLabel;
    name->setMinimumWidth(115);
    name->setMaximumWidth(240);
    seek = new QSlider(Qt::Horizontal);
    seek->setRange(0, 0);
    seek->setEnabled(false);
    seek->setObjectName("playerSeek");
    seek->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
    time = new QLabel("0:00 / 0:00");
    volumeLabel = new QLabel;
    volume = new QSlider(Qt::Horizontal);
    volume->setRange(0, 100);
    volume->setValue(75);
    volume->setObjectName("playerVolume");
    volume->setMaximumWidth(100);
    audio.setVolume(.75);
    for (QWidget *w : {static_cast<QWidget *>(playButton), static_cast<QWidget *>(stopButton), static_cast<QWidget *>(name), static_cast<QWidget *>(seek), static_cast<QWidget *>(time), static_cast<QWidget *>(volumeLabel), static_cast<QWidget *>(volume)}) bar->addWidget(w);
    playButton->setEnabled(false);
    stopButton->setEnabled(false);
    connect(playButton, &QPushButton::clicked, this, [this] {
        if (player.playbackState() == QMediaPlayer::PlayingState) player.pause(); else player.play();
    });
    connect(stopButton, &QPushButton::clicked, &player, &QMediaPlayer::stop);
    connect(volume, &QSlider::valueChanged, this, [this](int v) { audio.setVolume(v / 100.f); });
    // Covers keyboard, wheel, groove clicks and drag. Block feedback from
    // media position updates rather than ignoring non-drag user input.
    connect(seek, &QSlider::valueChanged, this, [this](int v) {
        if (player.isSeekable()) player.setPosition(v);
    });
    connect(&player, &QMediaPlayer::seekableChanged, this, [this](bool available) {
        seek->setEnabled(available && player.duration()>0);
    });
    connect(&player, &QMediaPlayer::durationChanged, this, [this](qint64 ms) {
        const QSignalBlocker blocker(seek);
        seek->setRange(0, static_cast<int>(qBound<qint64>(qint64{0},ms,qint64{std::numeric_limits<int>::max()})));
        seek->setEnabled(player.isSeekable() && ms>0);
        updateTime();
    });
    connect(&player, &QMediaPlayer::positionChanged, this, [this](qint64 pos) {
        if (!seek->isSliderDown()) {
            const QSignalBlocker blocker(seek);
            seek->setValue(static_cast<int>(qBound<qint64>(qint64{0},pos,qint64{std::numeric_limits<int>::max()})));
        }
        updateTime();
    });
    connect(&player, &QMediaPlayer::playbackStateChanged, this, [this](QMediaPlayer::PlaybackState state) {
        playButton->setIcon(bar->style()->standardIcon(state == QMediaPlayer::PlayingState ? QStyle::SP_MediaPause : QStyle::SP_MediaPlay));
    });
    connect(&player, &QMediaPlayer::errorOccurred, this, [this](QMediaPlayer::Error, const QString &message) {
        name->setToolTip(message);
        player.stop();
        playButton->setEnabled(false);
        stopButton->setEnabled(false);
        seek->setEnabled(false);
    });
    playButton->setIcon(bar->style()->standardIcon(QStyle::SP_MediaPlay));
    stopButton->setIcon(bar->style()->standardIcon(QStyle::SP_MediaStop));
}
void AudioPlayer::open(const QString &path, const QString &title)
{
    if (!QFileInfo(path).isFile()) return;
    player.stop();
    const auto trackTitle=title.isEmpty()?QFileInfo(path).completeBaseName():title;
    name->setText(name->fontMetrics().elidedText(trackTitle, Qt::ElideRight, 230));
    name->setToolTip(path);
    {
        const QSignalBlocker blocker(seek);
        seek->setEnabled(false);
        seek->setRange(0,0);
    }
    playButton->setEnabled(true);
    stopButton->setEnabled(true);
    player.setSource(QUrl::fromLocalFile(path));
    player.play();
}
void AudioPlayer::translate(const QString &play, const QString &stop, const QString &empty, const QString &volumeText)
{
    playButton->setText(play);
    stopButton->setText(stop);
    if (player.source().isEmpty()) name->setText(empty);
    volumeLabel->setText(volumeText);
    volumeLabel->setBuddy(volume);
    volume->setAccessibleName(volumeText);
}
void AudioPlayer::updateTime()
{
    time->setText(clockText(player.position()) + " / " + clockText(player.duration()));
}
