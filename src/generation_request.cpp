#include "generation_request.h"
#include "runtime_paths.h"
#include <QCoreApplication>
#include "model_catalog.h"
#include <QDir>
#include <QFileInfo>
#include <QUuid>

QJsonObject generationRequest(const QJsonObject &snapshot, const QJsonArray &schema,
                              const QJsonObject &engine, const QString &output, QString *error)
{
    if (error) error->clear();
    const auto task = snapshot.value("task_type").toString();
    const bool idea = snapshot.value("input_mode").toString() == "idea";
    const auto source = snapshot.value("source").toString();
    const auto reference = snapshot.value("reference").toString();
    const auto fail = [error](const QString &message) { if (error) *error=message; };
    if (idea && (task != "text2music" || snapshot.value("instrumental").toBool() ||
                 snapshot.value("caption").toString().trimmed().isEmpty())) {
        fail("Song idea mode requires a description, vocal generation and New music.");
        return {};
    }
    if (task == "text2music" && snapshot.value("caption").toString().trimmed().isEmpty() &&
        (snapshot.value("instrumental").toBool() || snapshot.value("lyrics").toString().trimmed().isEmpty())) {
        fail("Enter a description or lyrics.");
        return {};
    }
    if ((task != "text2music" || !source.isEmpty()) && !QFileInfo(source).isFile()) {
        fail("Choose a valid source audio file.");
        return {};
    }
    if (!reference.isEmpty() && !QFileInfo(reference).isFile()) {
        fail("Choose a valid reference audio file.");
        return {};
    }
    QJsonObject params;
    for (const auto &entry : schema) {
        const auto key = entry.toObject().value("key").toString();
        params.insert(key, snapshot.value(key));
    }
    const auto chosen=params.value("model").toString();
    const auto modelInfo=modelDefaults(chosen.isEmpty()?engine.value("config").toString():chosen);
    if(modelInfo.known && !modelInfo.base && (task=="extract"||task=="lego"||task=="complete")){
        fail("This task requires a Base model.");return {};
    }
    if(modelInfo.turbo){
        // Keep the saved project unchanged; normalize unsupported effective inputs.
        params.insert("guidance_scale",1.0);params.insert("use_adg",false);
        params.insert("cfg_interval_start",0);params.insert("cfg_interval_end",1);
    }
    // Missing fields in older snapshots use the ACE defaults. Reject malformed
    // fields instead of letting QJsonValue convert them to zero.
    const double start = params.value("repainting_start").toDouble(
        params.contains("repainting_start") ? -2 : 0);
    const double end = params.value("repainting_end").toDouble(
        params.contains("repainting_end") ? -2 : -1);
    const bool validRange = start >= 0 && start <= 3600 &&
                            (end == -1 || (end > start && end <= 3600));
    if (params.value("cfg_interval_start").toDouble() > params.value("cfg_interval_end").toDouble() ||
        (!params.value("use_random_seed").toBool() && params.value("seed").toInt() < 0) ||
        (task == "repaint" && !validRange)) {
        fail("Invalid duration, BPM, seed, CFG range or repaint range.");
        return {};
    }
    const auto times = params.value("timesteps").toString().trimmed();
    if (!times.isEmpty()) {
        double previous = 2;
        const auto entries = times.split(',');
        if (entries.size() < 2) { fail("Timesteps must descend between 0 and 1."); return {}; }
        for (const auto &entry : entries) {
            bool ok = false;
            const double value = entry.toDouble(&ok);
            if (!ok || !(value >= 0 && value <= 1 && value < previous)) {
                fail("Timesteps must descend between 0 and 1.");
                return {};
            }
            previous = value;
        }
    }
    params.insert("sample_mode", idea);
    if (idea) params.insert("sample_query", snapshot.value("caption").toString().trimmed());
    params.insert("prompt", snapshot.value("caption").toString().trimmed());
    params.insert("lyrics", snapshot.value("instrumental").toBool() ? QString("[inst]") : snapshot.value("lyrics").toString().trimmed());
    for (const auto *key : {"audio_duration", "bpm"})
        if (params.value(key).toInt() == 0) params.remove(key);
    for (const auto *key : {"model", "key_scale", "time_signature", "timesteps", "instruction", "audio_code_string"})
        if (params.value(key).toString().isEmpty()) params.remove(key);
    if (task == "cover" || task == "repaint" || task == "extract") params.insert("thinking", false);
    if (engine.value("audio_codec").toString()!="native" &&
        (modelInfo.id!="acestep-v15-turbo" || task!="text2music" || idea ||
         params.value("use_format").toBool() || !source.isEmpty() || !reference.isEmpty())) {
        fail("Experimental codec requires Turbo text2music without source or reference audio.");
        return {};
    }
    if (idea && !engine.value("init_llm").toBool()) {
        fail("Enable LM");
        return {};
    }
    if (!QDir().mkpath(output)) { fail("Could not save file."); return {}; }
    const auto id = QUuid::createUuid().toString(QUuid::WithoutBraces);
    return {{"op","generate"},{"id",id},{"output",output},
            {"params",params},{"project",snapshot},{"engine",engine}};
}

WorkerLaunch generationWorker(const QJsonObject &engine)
{
    const auto repo = engine.value("repo").toString();
    const auto python = pythonInterpreter(engine.value("env").toString());
    const auto script = workerScript(QCoreApplication::applicationDirPath(), qEnvironmentVariable("RESONANCE_WORKER_DIR"));
    if (!QFileInfo(script).isFile() || !QFileInfo(python).isFile() ||
        repo.isEmpty() || !QFileInfo(QDir(repo).filePath("acestep")).isDir()) return {};

    auto env = QProcessEnvironment::systemEnvironment();
    env.insert("PYTHONUTF8", "1");
    env.remove("PYTHONHOME");
    env.remove("PYTHONPATH");
    env.insert("PYTHONNOUSERSITE","1");
    env.insert("PYTHONDONTWRITEBYTECODE","1");
    env.insert("HF_HUB_OFFLINE", "1");
    env.insert("TRANSFORMERS_OFFLINE", "1");
    return {python, repo, {"-u", script}, env};
}
