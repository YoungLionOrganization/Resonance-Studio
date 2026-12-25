#include "runtime_paths.h"
#include <QCoreApplication>
#include <QDebug>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QTemporaryDir>

#define CHECK(expr) do { if (!(expr)) { qCritical() << "Failed:" << #expr << __LINE__; return 1; } } while (false)

static bool handshake(const QString &python, const QString &script, const QString &cwd)
{
    QProcess process;
    process.setWorkingDirectory(cwd);
    process.start(python, {"-E", "-s", "-B", "-u", script});
    if (!process.waitForStarted()) {
        qCritical() << process.errorString();
        return false;
    }
    process.write("{\"op\":\"shutdown\"}\n");
    process.closeWriteChannel();
    if (!process.waitForFinished(10000) || process.exitStatus()!=QProcess::NormalExit || process.exitCode()!=0) {
        qCritical() << process.errorString() << process.readAllStandardError();
        return false;
    }
    const auto ready=QJsonDocument::fromJson(process.readAllStandardOutput()).object();
    return ready.value("event")=="ready" && ready.value("protocol_version")==1;
}

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    const auto args=app.arguments();
    CHECK(args.size()==3);
    const QDir source(args.at(2));
    QTemporaryDir temp;
    CHECK(temp.isValid());
    QDir root(temp.filePath(QStringLiteral("Müzik Şarkı ə")));
    CHECK(root.mkpath("."));
    const auto env=root.filePath("Python env");
    CHECK(QProcess::execute(args.at(1), {"-E", "-m", "venv", "--without-pip", env})==0);
    const auto python=pythonInterpreter(env);
    CHECK(!python.isEmpty() && python.startsWith(env + "/"));
    CHECK(pythonInterpreter(python)==python);
    CHECK(isolatedPython(env)==python);
    CHECK(isolatedPython(python).isEmpty());
    CHECK(isolatedPython(root.path()).isEmpty());
    QFile config(root.filePath("pyvenv.cfg"));
    CHECK(config.open(QIODevice::WriteOnly));
    config.write("include-system-site-packages = true\n");
    config.close();
    CHECK(root.mkpath(QFileInfo(python).dir().dirName()));
    CHECK(QFile::copy(python, root.filePath(QDir(env).relativeFilePath(python))));
    CHECK(!pythonInterpreter(root.path()).isEmpty());
    CHECK(isolatedPython(root.path()).isEmpty());
    CHECK(pythonInterpreter(root.filePath("missing env")).isEmpty());
    CHECK(pythonInterpreter(" ").isEmpty());
    qputenv("VIRTUAL_ENV", args.at(1).toLocal8Bit());
    CHECK(discoverPythonInterpreters(env).value(0)==python);
    qputenv("VIRTUAL_ENV", env.toLocal8Bit());
    CHECK(discoverPythonInterpreters(args.at(1)).value(0)==pythonInterpreter(args.at(1)));

    // Move the same payload between layouts. The child always starts elsewhere.
    QString previous=root.filePath("original");
    CHECK(root.mkpath(previous));
    for (const auto &name : source.entryList({"*.py"}, QDir::Files))
        CHECK(QFile::copy(source.filePath(name), QDir(previous).filePath(name)));
    const struct { QString bin, worker, runtime; } layouts[] = {
        {"dev", "dev/backends/ace_step", {}},
        {"stage/bin", "stage/share/resonance-studio/backends/ace_step", "stage/share/resonance-studio/runtime"},
        {"Studio.app/Contents/MacOS", "Studio.app/Contents/Resources/backends/ace_step",
         "Studio.app/Contents/Resources/runtime"}
    };
    for (const auto &layout : layouts) {
        const auto bin=root.filePath(layout.bin);
        const auto worker=root.filePath(layout.worker);
        CHECK(root.mkpath(bin));
        CHECK(workerScript(bin).isEmpty());
        CHECK(bundledRuntimePath(bin, "python").isEmpty());
        if (!layout.runtime.isEmpty()) {
            const auto bundled=root.filePath(layout.runtime + "/python");
            CHECK(root.mkpath(bundled));
            CHECK(bundledRuntimePath(bin, "python")==bundled);
        }
        CHECK(root.mkpath(QFileInfo(worker).absolutePath()));
        CHECK(root.rename(previous, worker));
        previous=worker;
        const auto script=workerScript(bin);
        CHECK(script==QDir(worker).filePath("local_worker.py"));
        CHECK(workerScript(bin, root.filePath("missing override")).isEmpty());
        CHECK(handshake(python, script, temp.path()));
        const auto cwd=QDir::currentPath();
        CHECK(QDir::setCurrent(bin));
        CHECK(workerScript({}).isEmpty());
        CHECK(bundledRuntimePath({}, "python").isEmpty());
        CHECK(QDir::setCurrent(cwd));
    }
    const auto bin=root.filePath("Studio.app/Contents/MacOS");
    const auto custom=root.filePath("chosen worker");
    CHECK(root.mkpath(custom));
    const auto overrideFile=QDir(custom).filePath("local_worker.py");
    CHECK(QFile::copy(workerScript(bin), overrideFile));
    CHECK(workerScript(bin, custom)==overrideFile);
    CHECK(workerScript(bin, "   ").isEmpty());
    CHECK(workerScript({}, custom)==overrideFile);
    CHECK(workerScript(bin, "  " + custom + "  ")==overrideFile);
    return 0;
}
