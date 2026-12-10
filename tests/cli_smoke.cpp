#include "../src/workspace.h"

#include <QDir>
#include <QEventLoop>
#include <QJsonDocument>
#include <QTableWidget>
#include <QTimer>
#include <cstdio>

namespace {
struct CliReply {
    int exitCode;
    QJsonObject message;
    QByteArray diagnostics;
};

CliReply invokeCli(const QString &cli,const QString &directory,const QStringList &arguments)
{
    QProcess process;
    QEventLoop loop;
    QTimer timeout;
    timeout.setSingleShot(true);
    QObject::connect(&timeout,&QTimer::timeout,&loop,&QEventLoop::quit);
    QObject::connect(&process,&QProcess::finished,&loop,&QEventLoop::quit);
    QObject::connect(&process,&QProcess::errorOccurred,&loop,[&](QProcess::ProcessError error) {
        if (error==QProcess::FailedToStart) loop.quit();
    });
    process.start(cli,QStringList{"--smoke-session-directory",directory}+arguments);
    timeout.start(10000);
    if (process.state()!=QProcess::NotRunning) loop.exec();
    if (process.state()!=QProcess::NotRunning) {
        process.kill();
        process.waitForFinished(3000);
        return {-1,{},"CLI process timed out"};
    }
    const auto message=QJsonDocument::fromJson(process.readAllStandardOutput()).object();
    const auto diagnostics=process.readAllStandardError();
    if (process.error()==QProcess::FailedToStart || process.exitStatus()!=QProcess::NormalExit)
        return {-1,message,diagnostics+" "+process.errorString().toUtf8()};
    return {process.exitCode(),message,diagnostics};
}

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr,"Failed: %s (line %d)\n",#expr,__LINE__); return false; } } while (false)
}

bool Workspace::prepareCliSmoke(const QString &directory)
{
    const QDir root(directory);
    CHECK(root.mkpath("checkpoints/acestep-v15-turbo"));
    QSettings settings;
    settings.setValue("ace-repository",root.path());
    settings.setValue("ace-env",root.filePath("no-python"));
    settings.setValue("ace-dit","acestep-v15-turbo");
    settings.setValue("output-directory",root.filePath("output"));
    settings.sync();
    CHECK(settings.status()==QSettings::NoError);
    return true;
}

bool Workspace::cliSmokeTest(const QString &cli,const QString &directory,bool allowGenerate)
{
    paused=true;
    auto draft=project();
    draft.insert("caption","Keep the Studio draft");
    applyProject(draft);
    draft=project();

    const auto call=[&](const QStringList &arguments,int expected=0) {
        const auto reply=invokeCli(cli,directory,arguments);
        if (reply.exitCode!=expected) {
            std::fprintf(stderr,"CLI %s exited with %d, expected %d: %s\n",
                qPrintable(arguments.join(' ')),reply.exitCode,expected,reply.diagnostics.constData());
            return QJsonObject{};
        }
        return reply.message.value(expected==0 ? "result" : "error").toObject();
    };
    const auto status=call({"status"});
    CHECK(status.value("paused")==true && status.value("pending")==0 && status.value("worker_running")==false);
    const auto capabilities=call({"capabilities"});
    CHECK(capabilities.value("protocol")==1 && capabilities.value("generation_enabled")==allowGenerate);
    CHECK(capabilities.value("methods").toArray().contains("generate")==allowGenerate);
    const auto models=call({"models","list"}).value("models").toArray();
    CHECK(models.size()==1 && models.at(0).toObject().value("id")=="acestep-v15-turbo");
    CHECK(call({"queue","list"}).value("total")==0);
    CHECK(call({"job","status","missing"},4).value("code")=="job_not_found");

    const auto generate=call({"generate",R"({"prompt":"CLI smoke","duration":15,"seed":42})"},allowGenerate ? 0 : 4);
    if (allowGenerate) {
        const auto id=generate.value("job_id").toString();
        CHECK(generate.value("accepted")==true && !id.isEmpty());
        const auto queue=call({"call","queue.list",R"({"offset":0})"});
        const auto jobs=queue.value("jobs").toArray();
        CHECK(queue.value("total")==1 && jobs.size()==1 && queueTable->rowCount()==1);
        CHECK(jobs.at(0).toObject().value("job_id")==id);
        CHECK(pending.size()==1 && pending.head().value("id")==id);
        const auto job=call({"job","status",id});
        CHECK(job.value("job_id")==id && job.value("status")=="waiting");
        CHECK(job.value("model")=="acestep-v15-turbo");
        CHECK(call({"job","result",id},4).value("code")=="permission_denied");
        CHECK(call({"job","cancel",id},4).value("code")=="permission_denied");
        CHECK(call({"job","retry",id},4).value("code")=="permission_denied");
        const QJsonObject key{{"job_id",id}};
        CHECK(sessionCommand("job.result",key,true,true,true).value("error").toObject().value("code")=="job_not_finished");
        CHECK(sessionCommand("job.cancel",key,true,true,true).value("result").toObject().value("status")=="cancelled");
        CHECK(pending.isEmpty());
        const auto retry=sessionCommand("job.retry",key,true,true,true).value("result").toObject().value("job_id").toString();
        CHECK(!retry.isEmpty() && retry!=id && pending.size()==1 && paused);
        CHECK(call({"job","status",id}).value("status")=="cancelled");
        CHECK(call({"job","status",retry}).value("retry_of")==id);
        CHECK(queueTable->rowCount()==2);
        CHECK(sessionCommand("job.result",key,true,true,true).value("result").toObject().value("outputs").toArray().isEmpty());
    } else {
        CHECK(generate.value("code")=="permission_denied");
        CHECK(pending.isEmpty() && queueTable->rowCount()==0);
    }
    CHECK(project()==draft && worker->state()==QProcess::NotRunning);
    return true;
}

bool Workspace::cliSmokeNoSession(const QString &cli,const QString &directory)
{
    const auto reply=invokeCli(cli,directory,{"status"});
    CHECK(reply.exitCode==3 && reply.message.isEmpty());
    CHECK(reply.diagnostics.contains("No reachable automation session"));
    return true;
}
