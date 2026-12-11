#include "hardware_monitor.h"
#include <QFile>
#include <QStandardPaths>
#include <QVersionNumber>
#include <QRegularExpression>
#include <utility>
#if defined(Q_OS_WIN)
#include <windows.h>
#elif defined(Q_OS_MACOS)
#include <mach/mach.h>
#include <sys/sysctl.h>
#endif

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
    // procfs reports a zero file size, so QFile::atEnd() is true before the
    // first read. Read until the kernel signals EOF instead.
    QFile file("/proc/meminfo");
    if (file.open(QIODevice::ReadOnly)) parseLinuxMeminfo(file.readAll(), result);
#elif defined(Q_OS_WIN)
    MEMORYSTATUSEX state{};
    state.dwLength = sizeof(state);
    if (GlobalMemoryStatusEx(&state)) {
        result.ramTotalMiB = qint64(state.ullTotalPhys / (1024*1024));
        result.ramAvailableMiB = qint64(state.ullAvailPhys / (1024*1024));
        // Pagefile/commit headroom is not a measurement of free swap.
    }
#elif defined(Q_OS_MACOS)
    uint64_t physical = 0;
    size_t size = sizeof(physical);
    if (sysctlbyname("hw.memsize", &physical, &size, nullptr, 0) == 0)
        result.ramTotalMiB = qint64(physical / (1024*1024));
    const auto host = mach_host_self();
    vm_statistics64_data_t vm{};
    mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
    vm_size_t pageSize = 0;
    if (host_page_size(host, &pageSize) == KERN_SUCCESS &&
        host_statistics64(host, HOST_VM_INFO64, reinterpret_cast<host_info64_t>(&vm), &count) == KERN_SUCCESS) {
        // Free + inactive pages are an estimate of reclaimable memory, not a hard reservation.
        const auto available = (quint64(vm.free_count) + quint64(vm.inactive_count)) * pageSize;
        result.ramAvailableMiB = qint64(available / (1024*1024));
        if (result.ramTotalMiB >= 0) result.ramAvailableMiB = qMin(result.ramAvailableMiB, result.ramTotalMiB);
    }
    mach_port_deallocate(mach_task_self(), host);
#endif
    return result;
}
void HardwareMonitor::parseLinuxMeminfo(const QByteArray &meminfo, HardwareSample &sample)
{
    for (const auto &line : meminfo.split('\n')) {
        const auto parts = line.simplified().split(' ');
        if (parts.size() < 2) continue;
        bool ok = false;
        const auto value = parts[1].toLongLong(&ok);
        if (!ok || value < 0) continue;
        if (parts[0] == "MemTotal:") sample.ramTotalMiB = value / 1024;
        else if (parts[0] == "MemAvailable:") sample.ramAvailableMiB = value / 1024;
        else if (parts[0] == "SwapFree:") sample.swapAvailableMiB = value / 1024;
    }
}
bool HardwareMonitor::parseNvidia(const QByteArray &output, HardwareSample &sample)
{
    const auto fields = output.trimmed().split('\n').value(0).split(',');
    if (fields.size() != 4 && fields.size() != 5) return false;
    bool a=false,b=false,c=false;
    const int util=fields[1].trimmed().toInt(&a), used=fields[2].trimmed().toInt(&b), total=fields[3].trimmed().toInt(&c);
    if (!a || !b || !c || util<0 || util>100 || used<0 || total<=0 || used>total) return false;
    sample.gpuName = QString::fromUtf8(fields[0].trimmed());
    sample.driverVersion = fields.size()==5?QString::fromUtf8(fields[4].trimmed()):QString{};
    sample.gpuUtilization = util;
    sample.vramUsedMiB = used;
    sample.vramTotalMiB = total;
    return true;
}
bool HardwareMonitor::cuda128DriverRecommended(const QString &version,bool windows)
{
    // Conservative CUDA 12.8 GA toolkit driver recommendation, not a
    // hard compatibility boundary: older drivers may support minor-version
    // compatibility. The actual PyTorch probe remains authoritative.
    static const QRegularExpression pattern(QStringLiteral("^[0-9]+(\\\\.[0-9]+){1,2}$"));
    if (!pattern.match(version).hasMatch()) return false;
    const auto floor=windows?QVersionNumber(570,65):QVersionNumber(570,26);
    return QVersionNumber::compare(QVersionNumber::fromString(version),floor)>=0;
}
void HardwareMonitor::poll()
{
    if (process.state() != QProcess::NotRunning) return;
    sample = readSystem();
    const auto executable = QStandardPaths::findExecutable("nvidia-smi");
    if (executable.isEmpty()) { publish(); return; }
    process.setProgram(executable);
    process.setArguments({"--id=0", "--query-gpu=name,utilization.gpu,memory.used,memory.total,driver_version", "--format=csv,noheader,nounits"});
    process.start();
    deadline.start();
}
void HardwareMonitor::publish() { if (notify) notify(sample); }
