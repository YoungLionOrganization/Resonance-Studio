#pragma once
#include <QObject>
#include <QString>
#include <QMediaPlayer>
#include <QAudioOutput>

class QLabel;
class QSlider;
class QPushButton;
class QToolBar;
class QMainWindow;

class AudioPlayer final : public QObject {
public:
    explicit AudioPlayer(QMainWindow *window);
    void open(const QString &path, const QString &title);
    void translate(const QString &play, const QString &stop, const QString &empty, const QString &volume);
    QToolBar *toolbar() const { return bar; }
private:
    void updateTime();
    QMediaPlayer player;
    QAudioOutput audio;
    QToolBar *bar{};
    QPushButton *playButton{}, *stopButton{};
    QLabel *name{}, *time{}, *volumeLabel{};
    QSlider *seek{}, *volume{};
};
