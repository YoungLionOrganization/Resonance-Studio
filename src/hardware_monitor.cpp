#include "hardware_monitor.h"
#include <QFile>
#include <QStandardPaths>
#include <utility>

HardwareMonitor::HardwareMonitor(QObject *parent, std::function<void(const HardwareSample &)> callback)
    : QObject(parent), notify(std::move(callback))
{
    timer.setInterval(2000);
    deadline.setSingleShot(true);
    deadline.setInterval(1600);
    connect(&timer, &QTimer::timeout, this, [this] { poll(); });
    connect(&deadline, &QTimer::timeout, this, [this] { process.kill(); });
    connect(&process, qOverload<int,QProcess::ExitStatus>(&QProcess::finished), this, [this](int code, QProcess::ExitStatus state) {
        deadline.stop();
        if (code == 0 && state == QProcess::NormalExit) parseNvidia(process.readAllStandardOutput(), sample);
        publish();
    });
    connect(&process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) { deadline.stop(); publish(); }
    });
}
HardwareMonitor::~HardwareMonitor()
{
    timer.stop();
    deadline.stop();
    QObject::disconnect(&process, nullptr, this, nullptr);
    if (process.state() != QProcess::NotRunning) {
        process.kill();
        process.waitForFinished(1000);
    }
}
void HardwareMonitor::start() { timer.start(); poll(); }
HardwareSample HardwareMonitor::readSystem()
{
    HardwareSample result;
#ifdef Q_OS_LINUX
    QFile file("/proc/meminfo");
    if (file.open(QIODevice::ReadOnly)) {
        while (!file.atEnd()) {
            const auto parts = file.readLine().simplified().split(' ');
            if (parts.size() < 2) continue;
            bool ok = false;
            const auto value = parts[1].toLongLong(&ok);
            if (!ok) continue;
            if (parts[0] == "MemTotal:") result.ramTotalMiB = value / 1024;
            else if (parts[0] == "MemAvailable:") result.ramAvailableMiB = value / 1024;
            else if (parts[0] == "SwapFree:") result.swapAvailableMiB = value / 1024;
        }
    }
#endif
    return result;
}
bool HardwareMonitor::parseNvidia(const QByteArray &output, HardwareSample &sample)
{
    const auto fields = output.trimmed().split('\n').value(0).split(',');
    if (fields.size() != 4) return false;
    bool a=false,b=false,c=false;
    const int util=fields[1].trimmed().toInt(&a), used=fields[2].trimmed().toInt(&b), total=fields[3].trimmed().toInt(&c);
    if (!a || !b || !c || util<0 || util>100 || used<0 || total<=0 || used>total) return false;
    sample.gpuName = QString::fromUtf8(fields[0].trimmed());
    sample.gpuUtilization = util;
    sample.vramUsedMiB = used;
    sample.vramTotalMiB = total;
    return true;
}
void HardwareMonitor::poll()
{
    if (process.state() != QProcess::NotRunning) return;
    sample = readSystem();
    const auto executable = QStandardPaths::findExecutable("nvidia-smi");
    if (executable.isEmpty()) { publish(); return; }
    process.setProgram(executable);
    process.setArguments({"--id=0", "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"});
    process.start();
    deadline.start();
}
void HardwareMonitor::publish() { if (notify) notify(sample); }
