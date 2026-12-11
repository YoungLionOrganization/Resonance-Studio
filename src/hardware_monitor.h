#pragma once
#include <QObject>
#include <QProcess>
#include <QTimer>
#include <functional>

struct HardwareSample {
    qint64 ramTotalMiB = -1, ramAvailableMiB = -1, swapAvailableMiB = -1;
    int gpuUtilization = -1, vramUsedMiB = -1, vramTotalMiB = -1;
    QString gpuName, driverVersion;
};
class HardwareMonitor final : public QObject {
public:
    explicit HardwareMonitor(QObject *parent, std::function<void(const HardwareSample &)> callback);
    ~HardwareMonitor() override;
    void start();
    static HardwareSample readSystem();
    static void parseLinuxMeminfo(const QByteArray &meminfo, HardwareSample &sample);
    static bool parseNvidia(const QByteArray &output, HardwareSample &sample);
    static bool cuda128DriverRecommended(const QString &version, bool windows);
private:
    void poll();
    void publish();
    QProcess process;
    QTimer timer;
    QTimer deadline;
    HardwareSample sample;
    std::function<void(const HardwareSample &)> notify;
};
