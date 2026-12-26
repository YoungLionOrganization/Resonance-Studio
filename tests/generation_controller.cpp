#include "generation_controller.h"
#include <QCoreApplication>
#include <QDebug>
#include <QTemporaryDir>
#include <QTimer>

#define CHECK(expr) do { if (!(expr)) { qCritical() << "Failed:" << #expr << __LINE__; return 1; } } while (false)

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    const auto args=app.arguments();
    QTemporaryDir root;
    CHECK(root.isValid() && args.size()==3);

    // Use the controlled pipe without a workspace, ACE checkout or settings.
    const WorkerLaunch launch{args[1],root.path(),{"-E","-B","-u",args[2]},QProcessEnvironment::systemEnvironment()};
    GenerationController queue([&](const QJsonObject &) { return launch; },
                               [](const QString &key) { return key; });
    const auto &jobs=queue.records();
    const auto request=[&](const QString &id) {
        return QJsonObject{{"op","generate"},{"id",id},{"output",root.path()},
                           {"params",QJsonObject{{"seed",42}}}};
    };
    queue.setSetupRunning(true);
    auto first=request("warm");
    CHECK(queue.enqueue(first));
    first.insert("params",QJsonObject{{"seed",17}});
    CHECK(!queue.enqueue(first));
    CHECK(jobs["warm"].request.value("params").toObject().value("seed")==42);
    auto preview=request("next");
    preview.insert("editPreview",true);
    int libraryAdds=0;
    QObject::connect(&queue,&GenerationController::audioReady,&app,[&](QJsonObject){ ++libraryAdds; });
    CHECK(queue.enqueue(preview) && !queue.workerRunning());
    CHECK(queue.enqueue(request("cancel")) && queue.cancelById("cancel"));
    CHECK(!queue.cancelById("cancel") && queue.retryJob("next",false).isEmpty());
    const auto retry=queue.retryJob("cancel",false);
    CHECK(!retry.isEmpty() && retry!="cancel" && jobs[retry].request.value("retry_of")=="cancel");
    CHECK(jobs[retry].request.value("params")==jobs["cancel"].request.value("params"));
    CHECK(queue.cancelById(retry) && queue.waitingCount()==2);

    QStringList finished;
    QObject::connect(&queue, &GenerationController::jobFinished, &app,
                     [&](const QString &state, const QString &) {
        finished.append(state);
        if (finished.size()==1 && queue.isPaused() && queue.isReady() && queue.waitingCount()==1)
            queue.setQueuePaused(false);
        else
            app.exit(0);
    });
    queue.setQueuePaused(true);
    queue.setSetupRunning(false);
    queue.startNext();
    CHECK(!queue.workerRunning());
    queue.setQueuePaused(false);
    CHECK(queue.currentRequest().value("id")=="warm");
    QTimer::singleShot(15000,&app,[&] { app.exit(2); });
    CHECK(app.exec()==0);
    CHECK(finished==QStringList({"Failed","Completed"}));
    CHECK(jobs["warm"].message=="first done" && jobs["next"].progress==100);
    CHECK(jobs["next"].outputs.size()==1 && !queue.busy());
    CHECK(libraryAdds==0);
    queue.shutdown();
    CHECK(!queue.workerRunning() && !queue.enqueue(request("closed")));

    // The fixture only accepts this sequence within a single worker lifetime.
    GenerationController budget([&](const QJsonObject &) { return launch; },
                                [](const QString &key) { return key; });
    budget.setQueuePaused(true);
    auto chain=request("chain");
    chain["op"]="audio_task";
    chain["params"]=QJsonObject{{"model","hdemucs_high_trained"},
                                {"followup",QJsonObject{{"model","Qwen3-ASR-1.7B"}}}};
    auto small=request("small");
    small["op"]="audio_task";
    small["params"]=QJsonObject{{"model","DeepFilterNet3"}};
    CHECK(budget.enqueue(chain) && budget.enqueue(small) && budget.setPriority("chain",1));
    budget.updateMemory(16384,4096,-1);
    budget.setQueuePaused(false);
    CHECK(!budget.workerRunning() && budget.waitingCount()==2);
    budget.updateMemory(16384,8192,-1);
    CHECK(budget.currentRequest()["id"]=="small" && budget.waitingCount()==1);
    budget.shutdown();

    GenerationController gpu([&](const QJsonObject &) { return launch; },
                             [](const QString &key) { return key; });
    auto explicitGpu=request("explicit");
    explicitGpu["engine"]=QJsonObject{{"device","cuda"},{"desktop_vram_reserve_mib",2048}};
    gpu.updateMemory(16384,15000,1024);
    CHECK(gpu.enqueue(explicitGpu) && !gpu.workerRunning());
    gpu.setQueuePaused(true);
    gpu.updateMemory(16384,15000,4096);
    CHECK(!gpu.workerRunning());
    gpu.setQueuePaused(false);
    CHECK(gpu.currentRequest()["id"]=="explicit");
    gpu.shutdown();

    GenerationController batch([&](const QJsonObject &) { return launch; },
                               [](const QString &key) { return key; });
    const QStringList ids{"batch-3","batch-1","batch-2"};
    batch.setQueuePaused(true);
    for (const auto &id : {"parent","child","grandchild"}) CHECK(batch.enqueue(request(id)));
    CHECK(!batch.setDependency("parent","child") && !batch.setDependency("child","child"));
    CHECK(batch.setDependency("child","parent") && batch.setDependency("grandchild","child"));
    CHECK(batch.cancelById("parent") && !batch.busy());
    CHECK(batch.records()["grandchild"].state=="Cancelled");
    CHECK(batch.retryJob("child",false).isEmpty());
    for (const auto &id : ids) CHECK(batch.enqueue(request(id)));
    CHECK(batch.waitingCount()==3 && !batch.workerRunning());
    QObject::connect(&batch, &GenerationController::jobFinished, &app,
                     [&](const QString &state, const QString &) {
        if (state!="Completed" || !batch.busy()) app.exit(0);
    });
    CHECK(!batch.setPriority("missing",1) && !batch.setPriority("batch-1",2));
    CHECK(batch.setPriority("batch-3",-1));
    CHECK(batch.setPriority("batch-2",1) && batch.setPriority("batch-1",1));
    CHECK(!batch.records()["batch-2"].request.contains("priority"));
    CHECK(batch.setDependency("batch-2","batch-1"));
    CHECK(batch.setPriority("batch-1",0));
    batch.setQueuePaused(false);
    CHECK(batch.currentRequest()["id"]=="batch-1" && !batch.setPriority("batch-1",-1));
    CHECK(app.exec()==0);
    CHECK(!batch.busy() && batch.isReady());
    for (const auto &id : ids) {
        const auto &record=batch.records()[id];
        CHECK(record.state=="Completed" && record.outputs.size()==1);
    }
    CHECK(!batch.setPriority("batch-3",0));
    batch.shutdown();
    CHECK(!batch.workerRunning());
    return 0;
}
