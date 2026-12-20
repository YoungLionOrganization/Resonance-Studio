# Generate your first track

Complete [runtime and model setup](getting-started.md#prepare-the-engine) first. Start with a short job so you can check the entire path from the selected model to an audio file.

1. Open Studio and select an installed model such as `acestep-v15-turbo`. Choose a writable **Output folder** outside the application directory.
2. Describe the sound you want. Try “Slow piano trio, brushed drums, warm upright bass, quiet room.” Select **Instrumental** and set **Duration** to 15 seconds. Leave advanced memory settings at their defaults.
3. Choose **Generate** once. Watch **Queue** for the job state and **Engine log** for model loading. Initial loading may take time. Use **Cancel** if you need to stop the active job.
4. After completion, check the file in your output folder. Listen with **Play** and check that the recording has the requested length. Keep the original before trying another take.
5. For vocals, clear **Instrumental** and enter your own **Lyrics**. Change one setting at a time. Record your prompt, seed, model revision and runtime if you want to compare takes.

## If generation fails

| Symptom | What to check |
| --- | --- |
| Missing imports | Reopen Runtime setup and verify the selected interpreter. Check that the environment it reuses still exists. |
| Missing model | Check the model identifier and checkpoint location in Model manager. Wait for verification to finish. |
| Memory admission refused | Close other memory-intensive applications. Try a shorter job or smaller installed model. Keep safety reserves enabled. |
| No audio | Check the job result and output path first. If the file plays externally, check the system audio device and Qt Multimedia plugins. |

For support, include the Studio version, OS, model, device and the first relevant error. Remove private paths, lyrics, credentials and personal audio.

## Inspect a local session

Start Studio with `resonance-studio --automation`. In a second terminal, run the following from a shell where the executables are on PATH.

```sh
resonance-cli status
resonance-cli models list
resonance-cli queue list
```

Closing Studio ends the session. See the [local API guide](local-api.md) before granting generation, control or result access to another application.

In v0.1.0, keep a copy of the source. Choose a source file for repaint, specify start and end in seconds and inspect the entire output before using it. This version does not enforce exact preservation outside the interval. See [operation status](delivery.md).
