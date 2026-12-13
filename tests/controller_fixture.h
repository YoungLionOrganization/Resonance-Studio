#pragma once
#include "../src/generation_controller.h"

// Only smoke tests may drive the private pipe synchronously or inject events.
struct ControllerFixture {
    GenerationController &controller;

    QProcess *process() const { return controller.worker; }
    quint64 epoch() const { return controller.workerEpoch; }
    bool drained() const { return !controller.workerStopping && controller.workerBuffer.isEmpty(); }
    void inject(quint64 epoch, const QJsonObject &event) { controller.workerEvent(epoch, event); }

    void simulateResult(const QString &id, const QString &path)
    {
        controller.active=controller.pending.dequeue();
        controller.setJobState(id,"Running");
        controller.workerReady=true;
        inject(epoch(), {{"request_id",id},{"event","metrics"},{"peak_allocated_bytes",12345}});
        inject(epoch(), {{"request_id",id},{"event","result"},{"data",QJsonArray{QJsonObject{{"path",path}}}}});
        controller.workerReady=false;
    }
};
