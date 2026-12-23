#include "controller_fixture.h"
#include "../src/workspace.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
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

bool Workspace::cliSmokeTest(const QString &cli,const QString &directory,bool allowGenerate,bool allowControl,bool allowResults)
{
    if (QCoreApplication::arguments().contains("--headless")) CHECK(!isVisible());
    controller.setQueuePaused(true);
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
    CHECK(capabilities.value("control_enabled")==allowControl && capabilities.value("results_enabled")==allowResults);
    CHECK(capabilities.value("methods").toArray().contains("job.cancel")==allowControl);
    CHECK(capabilities.value("methods").toArray().contains("job.priority")==allowControl);
    CHECK(capabilities.value("methods").toArray().contains("job.result")==allowResults);
    CHECK(capabilities.value("methods").toArray().contains("job.diagnostics")==allowResults);
    CHECK(capabilities.value("methods").toArray().contains("library.list")==allowResults);
    CHECK(capabilities.value("methods").toArray().contains("queue.pause")==allowControl);
    CHECK(capabilities.value("methods").toArray().contains("queue.resume")==(allowControl && allowGenerate));
    CHECK(capabilities.value("methods").toArray().contains("hardware.status"));
    CHECK(capabilities.value("methods").toArray().contains("models.info"));
    // Smoke mode disables the hardware monitor; unknown values must not
    // be reported as zero or trigger a synchronous hardware probe.
    const auto unknown=call({"hardware"});
    CHECK(unknown.value("sampled_at").isNull() && unknown.value("ram_total_mib").isNull());
    latestHardware.ramTotalMiB=14000;
    latestHardware.ramAvailableMiB=8000;
    latestHardwareAt=QDateTime::currentDateTimeUtc();
    const auto hardware=call({"hardware"});
    CHECK(hardware.value("ram_total_mib")==14000 && hardware.value("ram_available_mib")==8000);
    CHECK(hardware.value("vram_total_mib").isNull() && hardware.value("sampled_at").isString());
    CHECK(hardware.value("sample_age_ms").toDouble(-1)>=0);
    if (allowControl && allowGenerate) {
        CHECK(call({"queue","resume"}).value("paused")==false);
        CHECK(call({"queue","pause"}).value("paused")==true);
    } else {
        CHECK(call({"queue","pause"},4).value("code")=="permission_denied");
        CHECK(call({"queue","resume"},4).value("code")=="permission_denied");
    }
    const auto models=call({"models","list"}).value("models").toArray();
    CHECK(models.size()==1 && models.at(0).toObject().value("id")=="acestep-v15-turbo");
    const auto modelInfo=call({"models","info","acestep-v15-turbo"});
    CHECK(modelInfo.value("id")=="acestep-v15-turbo" && modelInfo.value("family")=="DiT");
    CHECK(modelInfo.value("installed")==true && modelInfo.value("complete")==false);
    CHECK(modelInfo.value("steps")==8);
    CHECK(call({"models","info","missing"},4).value("code")=="invalid_model");
    CHECK(call({"models","info","../escape"},4).value("code")=="invalid_params");
    CHECK(call({"queue","list"}).value("total")==0);
    if (!allowResults) {
        CHECK(call({"library","list"},4).value("code")=="permission_denied");
    } else {
        const auto emptyLib=call({"library","list"});
        CHECK(emptyLib.value("total")==0 && emptyLib.value("items").toArray().isEmpty());
    }
    CHECK(call({"job","status","missing"},4).value("code")=="job_not_found");

    const QString request=R"({"prompt":"CLI smoke","duration":15,"seed":42,"idempotency_key":"smoke-key"})";
    const auto generate=call({"generate",request},allowGenerate ? 0 : 4);
    if (allowGenerate) {
        const auto id=generate.value("job_id").toString();
        CHECK(generate.value("accepted")==true && generate.value("replayed")==false && !id.isEmpty());
        const auto replay=call({"generate",request});
        CHECK(replay.value("job_id")==id && replay.value("replayed")==true);
        CHECK(call({"generate",R"({"prompt":"Different","duration":15,"idempotency_key":"smoke-key"})"},4)
                  .value("code")=="idempotency_conflict");
        CHECK(controller.waitingCount()==1);
        const auto queue=call({"call","queue.list",R"({"offset":0})"});
        const auto jobs=queue.value("jobs").toArray();
        CHECK(queue.value("total")==1 && jobs.size()==1 && queueTable->rowCount()==1);
        CHECK(jobs.at(0).toObject().value("job_id")==id);
        CHECK(controller.waitingCount()==1 && controller.records().value(id).state=="Waiting");
        const auto job=call({"job","status",id});
        CHECK(job.value("job_id")==id && job.value("status")=="waiting");
        CHECK(job.value("model")=="acestep-v15-turbo");
        const auto timeout=invokeCli(cli,directory,{"--timeout","1","job","wait",id});
        CHECK(timeout.exitCode==6 && timeout.diagnostics.contains("timed out"));
        CHECK(controller.waitingCount()==1 && controller.records().value(id).state=="Waiting");
        CHECK(call({"job","status",id}).value("status")=="waiting");
        CHECK(invokeCli(cli,directory,{"--timeout","0","job","wait",id}).exitCode==2);
        CHECK(call({"job","wait","missing"},4).value("code")=="job_not_found");
        CHECK(call({"job","diagnostics",id},4).value("code")==(allowResults?"job_not_finished":"permission_denied"));
        CHECK(call({"job","result",id},4).value("code")==
              (allowResults?"job_not_finished":"permission_denied"));
        const auto priority=[&](QString value,int code) {
            return call({"call","job.priority",QString(R"({"job_id":"%1","priority":%2})").arg(id,value)},code);
        };
        CHECK(job.value("priority")==0);
        if (!allowControl) {
            CHECK(priority("1",4).value("code")=="permission_denied");
            CHECK(call({"job","cancel",id},4).value("code")=="permission_denied");
            CHECK(call({"job","retry",id},4).value("code")=="permission_denied");
            CHECK(controller.waitingCount()==1);
        } else {
            CHECK(priority("0.5",4).value("code")=="invalid_params");
            CHECK(priority("1",0).value("priority")==1);
            CHECK(call({"job","status",id}).value("priority")==1);
            CHECK(call({"job","cancel",id}).value("status")=="cancelled");
            CHECK(priority("0",4).value("code")=="invalid_job_state");
            CHECK(controller.waitingCount()==0);
            CHECK(call({"job","cancel",id},4).value("code")=="invalid_job_state");
            const auto retry=call({"job","retry",id}).value("job_id").toString();
            CHECK(!retry.isEmpty() && retry!=id && controller.waitingCount()==1 && controller.isPaused());
            CHECK(call({"job","status",id}).value("status")=="cancelled");
            CHECK(call({"job","status",retry}).value("retry_of")==id);
            CHECK(queueTable->rowCount()==2);
            CHECK(call({"job","result",id}).value("outputs").toArray().isEmpty());
            CHECK(call({"job","diagnostics",id}).value("available")==false);
            // Simulate a worker result, not actual inference, in the
            // isolated job directory. API output must come from the record.
            const auto active=controller.records().value(retry).request;
            const QDir output(QDir(active.value("output").toString()).filePath(retry));
            CHECK(QDir().mkpath(output.absolutePath()));
            QFile audio(output.filePath("fixture.wav"));
            CHECK(audio.open(QIODevice::WriteOnly));
            CHECK(audio.write("test")==4);
            audio.close();
            ControllerFixture{controller}.simulateResult(retry,audio.fileName());
            const auto completed=call({"job","result",retry});
            CHECK(completed.value("status")=="completed" && completed.value("progress_percent")==100);
            const auto outputs=completed.value("outputs").toArray();
            CHECK(outputs.size()==1 && outputs.at(0).toObject().value("path")==QFileInfo(audio).canonicalFilePath());
            CHECK(call({"job","status",id}).value("status")=="cancelled");
            const auto waited=invokeCli(cli,directory,{"job","wait",retry});
            CHECK(waited.exitCode==0 && waited.message.value("result").toObject().value("status")=="completed");
            const auto watched=invokeCli(cli,directory,{"job","watch",retry});
            CHECK(watched.exitCode==0 && watched.message.value("result").toObject().value("status")=="completed");
            const auto cancelled=invokeCli(cli,directory,{"job","wait",id});
            CHECK(cancelled.exitCode==5 && cancelled.message.value("result").toObject().value("status")=="cancelled");
            const auto diag=call({"job","diagnostics",retry});
            CHECK(diag.value("available")==true);
            const auto diagPath=diag.value("path").toString();
            CHECK(diagPath==QFileInfo(output.filePath("diagnostics.json")).canonicalFilePath());
            QFile diagnostics(diagPath);
            CHECK(diagnostics.open(QIODevice::ReadOnly));
            CHECK(QJsonDocument::fromJson(diagnostics.readAll()).object().value("job_id")==retry);
            CHECK(call({"job","cancel",retry},4).value("code")=="invalid_job_state");
            if (allowResults) {
                const auto lib=call({"library","list"});
                const auto libItems=lib.value("items").toArray();
                CHECK(lib.value("total")==1 && libItems.size()==1);
                CHECK(libItems.at(0).toObject().value("exists")==true);
                CHECK(libItems.at(0).toObject().value("path")==QFileInfo(audio).canonicalFilePath());
                CHECK(libItems.at(0).toObject().value("format")=="WAV");
                CHECK(!libItems.at(0).toObject().contains("engine") && !libItems.at(0).toObject().contains("project"));
                const auto filtered=call({"call","library.list",R"({"query":"fixture","limit":10,"offset":0})"});
                CHECK(filtered.value("total")==1 && filtered.value("next_offset").isNull());
                CHECK(call({"call","library.list",R"({"query":"nomatch"})"}).value("total")==0);
                CHECK(call({"call","library.list",QString::fromUtf8(R"({"query":"Şarkı ərzində"})")}).value("total")==0);
                CHECK(call({"call","library.list",R"({"limit":0})"},4).value("code")=="invalid_params");
                CHECK(call({"call","library.list",R"({"offset":2})"},4).value("code")=="invalid_params");
                CHECK(call({"call","library.list",R"({"extra":1})"},4).value("code")=="invalid_params");
            }
        }
    } else {
        CHECK(generate.value("code")=="permission_denied");
        CHECK(controller.waitingCount()==0 && queueTable->rowCount()==0);
    }
    CHECK(project()==draft && !controller.workerRunning());
    return true;
}

bool Workspace::cliSmokeNoSession(const QString &cli,const QString &directory)
{
    const auto reply=invokeCli(cli,directory,{"status"});
    CHECK(reply.exitCode==3 && reply.message.isEmpty());
    CHECK(reply.diagnostics.contains("No reachable automation session"));
    return true;
}
