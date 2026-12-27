# Generate your first track

Complete [runtime and model setup](getting-started.md#prepare-the-engine) first. Start with a short job so you can check the entire path from the selected model to an audio file.

1. Open Studio and select an installed model such as `acestep-v15-turbo`. Choose a writable **Output folder** outside the application directory.
   Turbo hides the four DiT guidance controls because guidance is distilled. Base and SFT show them again. LM guidance remains separate.
2. Describe the sound you want. Try “Slow piano trio, brushed drums, warm upright bass, quiet room.” Select **Instrumental** and set **Duration** to 15 seconds. Leave advanced memory settings at their defaults.
3. Choose **Generate** once. Watch **Queue** for the job state and **Engine log** for model loading. Initial loading may take time. Use **Cancel** if you need to stop the active job.
4. After completion, check the file in your output folder. Listen with **Play** and check that the recording has the requested length. Keep the original before trying another take.
5. For vocals, clear **Instrumental** and enter your own **Lyrics**. Change one setting at a time. Record your prompt, seed, model revision and runtime if you want to compare takes.

On smaller windows, scroll within the editor, Library or Queue to reach hidden controls. In Queue, priority sits above Retry, Remove and Pause.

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

## Experimental selection editing (feature/audio-editing only)

Open **Input tools → Edit selection**. Choose a library track or import a PCM16 mono/stereo WAV. Save a new .rse file beside writable storage. Keep the source and .rse.parts directory with the project. A modified or missing source will prevent rendering.

Drag across the waveform or enter 00:00:42.000 and 00:00:58.000. Write a description and the revised full lyrics, or select Instrumental. Check the engine and seed in the generation workspace first. Queue repaint sends the current mix to ACE with an explicit mask, one WAV output and the full project duration. The range is authoritative. A text request alone does not locate the second chorus. A model may process the full song.

Choose **Loop original** for the project source, **Loop A** for the
accepted mix or **Loop B** for the current preview. All three use the same
selection. Switching during playback requests the previous position.
Studio checks the original WAV against its project hash before opening it
for playback. For a compressed import this is the preserved decoded WAV.

Accept to commit the preview. Undo and Redo move the project cursor. Open edit restores the accepted state. Export writes the accepted mix to a new file. Choose WAV for native PCM or FLAC, MP3 or Opus with a local FFmpeg encoder. Encoded files exclude input metadata. WAV may retain existing source tags. Review those before sharing. Preview playback uses Qt media seeking and is not a sample-accurate monitoring clock. Cancel stops the owned job and may pause the queue. Close the dialog to resume the main queue.

Studio saves the latest new preview in the private project as a reference
to its existing audio patch and recipe. After an interruption, reopen the
same .rse and choose **Yes** to compare it with the accepted mix. Studio
checks the revision, locks and audio hashes before playback. **No** discards
the preview. **Cancel** leaves the project closed and keeps the preview.
Accept explicitly to change the mix. Closing the editor normally discards
the temporary preview. Use **Keep variant** to retain it across normal exits.

Only aligned, full-duration PCM16 with matching channels and sample rate is accepted. Import WAV directly or confirm a one-time MP3, AAC or M4A decode using local FFmpeg. Preserve the generated .rse.source.wav. Its PCM is the edit reference. On reopen, a missing source can be replaced only by a byte-identical WAV. Preserve the original. A short, silent or incompatible result cannot be accepted. A 5 ms blend stays inside each edge. Actual timing and intelligibility need listening checks.

**Replace stem** takes the current aligned stem and a replacement of exactly the same length, rate and channels as the mix. It previews mix + new stem − old stem inside the selected interval, with the same internal fade. If the sum would clip, reduce the replacement level outside Studio before retrying. Do not subtract the same old stem twice from an overlapping interval. The application cannot infer the correct phase or alignment from matching lengths. A separated track may retain other instruments. For a persistent set of tracks, use the mixer below.

### Extend with ACE-Step

In Edit selection, enter continuation instructions and choose **Selection
effects → Extend with ACE-Step**. Enter whole seconds to add. The total
cannot exceed one hour and the model may impose a lower limit. The worker
receives the accepted mix padded with silence and an explicit repaint range
covering the new interval. Existing selection markers do not limit this
operation.

Choose a new WAV name when generation finishes. Studio copies the original
accepted samples and uses only the generated tail, transitioning from the
last sample over the first 5 ms of new audio. A silent tail, a format or
length mismatch, or an existing destination prevents export. Open the
extended WAV as a new edit to continue. The original project and history
stay intact. Actual continuity requires a listening check.

### Mix aligned tracks

Choose **Selection effects → Mix aligned tracks**. Add up to 16 distinct
full-length PCM16 WAVs aligned with the project. Include all parts you want
to hear. Their sum replaces the selected range with 5 ms edge fades.
Use gain from 0 to 200%, mute or solo. Mute takes precedence over solo.
Locking a track keeps it audible at unity gain even when another track is
soloed. Unlock before removing it. Locks apply inside this mixer.

Choose **Preview mix** and compare Loop A with Loop B. The mixer rejects
clipping and changed input files. Remove and add a track again to use a
replacement. Accept to save the mix and its list of paths, hashes and
settings in the private project. Undo and redo restore the corresponding
mixer setup. Keep original tracks available for remixing. Playback of
accepted patches uses project audio and does not reopen external tracks.

Select **New section**, set the interval, then **Save section**. Repeated names have independent IDs. Choose a numbered entry to recall its interval. Save again to change that entry. Notes are private free text, never submitted to inference. Locked intervals block overlapping audio changes including undo and redo until explicitly unlocked. Section metadata saves independently of audio undo. Saving a section upgrades the project from v1 to v2. Keep a backup for older builds.

### Experimental offline analysis (26.4–26.6)

**Local analysis** queues the complete accepted mix, not the highlighted range. Use 1–120 s PCM16 mono or stereo, 44.1 or 48 kHz. Choose a trusted model folder and a private export directory. Each successful job creates a UUID subdirectory. These files stay outside the library. The current worker requires an existing compatible private Python environment and configured ACE source. No automatic setup. CPU only. Admission floors of 4, 7 and 12 GiB free for separation, Whisper and Qwen are preliminary, not measured peaks.

- [Hybrid Demucs](https://docs.pytorch.org/audio/2.8.0/generated/torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.html) uses torchaudio 2.8 hdemucs_high and matching torch, NumPy and safetensors. Supply a trusted state dictionary converted to hdemucs_high_trained.safetensors and its independently verified SHA-256. No pickle loader. Weight redistribution rights remain unverified. Audition drums, bass, other and vocals separately before using Replace stem. Resampling and overlap can affect phase. Check for bleed.
- [Whisper](https://huggingface.co/openai/whisper-large-v3-turbo/tree/41f01f3fe87f28c78e2fbf8b568835947dd65ed9) (MIT) needs transformers and PyTorch. [Qwen3-ASR](https://huggingface.co/Qwen/Qwen3-ASR-1.7B/tree/7278e1e70fe206f11671096ffdd38061171dd6e5) (Apache-2.0) also needs qwen-asr. Use the exact local snapshot files listed in backends/ace_step/speech_models.py. Both use torchaudio for resampling. Timed Whisper chunks produce SRT/VTT when valid. Qwen outputs TXT only. Corrections save separately as corrected.txt and do not retime subtitles.

No inference, accuracy, language, listening or memory qualification yet. A missing model or inadequate free memory fails the job. Resume the queue after resolving the failure.

After entering the Demucs digest, choose **Stems only** or select Whisper
or Qwen3-ASR and its pinned local checkpoint directory. Install both sets of
dependencies in the selected worker environment first. The single queue job
checks the four stems, checks available RAM again and transcribes only
`vocals.wav`. The final job folder appears only after both stages succeed.
A failed transcription requires repeating separation. Choose **Stems only**
to keep the stems independently.

With Studio idle, run `python3 scripts/verify_analysis.py MODEL CHECKPOINT_DIRECTORY AUTHORIZED.wav` from the configured environment. Use the identifiers in Local analysis and pass `--sha256` for the Demucs weights. This sends a real worker request and checks the resulting files in a unique private gpu-validation directory. Keep those outputs local. The metrics report excludes paths and content. Distinct stems and nonempty text do not establish separation quality or transcription accuracy.

Use **Model manager → Local adapters → Speech models** to review the exact repository revision, license, download size, free space and local destination before opting in. Cancel and repeat to reuse verified staged files. Existing model directories are never overwritten. Local analysis suggests the managed folder and verifies it before loading. A present folder does not prove that inference works.

Focus the waveform and use Left or Right to move the start by 1 ms. Hold Shift to move the end. Zoom selection changes only the displayed range. Snap to beat rounds pointer selections to the stated tempo from time zero. It does not estimate the first downbeat or change the generation BPM.

### Speech cleanup (26.7, experimental)

Choose DeepFilterNet3 explicitly under Local analysis for 48 kHz speech in a compatible CPU-only environment with a current PyTorch weights-only loader and DeepFilterNet installed. Point it to a folder containing the unmodified [DeepFilterNet3.zip](https://github.com/Rikorose/DeepFilterNet/tree/7b14b895fe7fc42cab72b4a4c1e49c982bd6404b/models) from that revision. The adapter checks the Git blob ID before extraction. No model redistribution. Audio is processed with the upstream delay compensation and must retain its shape. Audition the selected part in Loop B before accepting. The exported full clean.wav can also serve as a separate transcription source. Actual model quality, residual delay and weight license review remain open.

### 26.9–26.11 · Experimental clip layers

Use Local analysis on an accepted 1–120 second PCM project. Select the destination first. Choose a local snapshot matching backends/ace_step/clip_models.py. No automatic downloads. Use an isolated CPU environment with current PyTorch and torchaudio, plus the applicable model package. These integrations still require real model and listening tests.

- **stable-audio-open-1.0** uses diffusers. Provide an English effect prompt. Confirm your own rights under the gated Stability license. Duration is the selection length, 1–47 seconds. CPU float32, 100 steps.
- **Qwen3-TTS-12Hz-1.7B-CustomVoice** uses qwen-tts and the stock Ryan or Vivian speaker with automatic language selection.
- **VoxCPM2** uses voxcpm, CPU, ten steps and guidance 2.0. Voice references and denoiser downloads are disabled. Neither speech operation is singing or translation.

To install a missing snapshot with the download helper, review the
repository, revision and license for your chosen model in advance. Obtain
permission for the weights and any voice. Stable Audio Open also requires
access to its gated repository. After approval, set MODEL to one identifier
above and ACE to your checkout. Use the interpreter with huggingface_hub.

```bash
"$PY" backends/ace_step/model_download.py --repo "$ACE" --model "$MODEL"
```

Select `$ACE/analysis-models/$MODEL` in Local analysis. Rerunning the command
can resume a partial download. Existing installation folders are preserved.
The helper checks the pinned files before moving them into place.

For each speech layer, confirm permission to use the voice model.
Declining returns to the editor without queuing a job.
Enter one short line, a seed and level. Only the generated clip is resampled to the project rate. Overlong, silent or clipping layers fail. Each successful job exports layer.wav and a full mix.wav in its own folder. Loop B previews the selection with in-range fades. Accept explicitly or leave the project untouched. The standalone mix export precedes the editor's additional selection edge fades.

Use **Variants → Keep variant** to name a preview before generating another. Reopen the saved project and select the same interval to compare takes. A different project revision hides older takes to prevent stale edits. **Clean unused patches** removes unreferenced, hash-matching audio chunks in this project only. Keep the project closed in other windows while cleaning. Saved takes and redo history are retained.

### Fade a selection

In Edit selection, mark the range and choose **Selection effects → Fade in** or **Fade out**. Loop A plays the accepted mix and Loop B previews the effect. Choose **Accept edit** to save it. Gain changes linearly across the selected frames, identically on each channel. The source and samples outside the range stay intact. Locked sections reject changes. Undo and Redo also work after reopening the project.

### Memory and queue priority

The desktop checks available RAM against the job’s desktop reserve. For
CPU analysis it also allows for the adapter threshold. A chain needs room
for the larger stage. Explicit CUDA jobs wait when free GPU memory is at
or below the reserve. Automatic placement remains with the ACE worker.
Jobs waiting for memory keep their priority and dependencies. A smaller
independent job may start first. If no eligible job fits, Studio releases
the idle worker and checks again on the next hardware sample. Free memory
or cancel a job that cannot fit. Missing measurements leave admission to
the worker, which checks its own resources before model execution.

Select a waiting row in Queue and choose Low, Normal or High priority. Equal priorities run in submission order. The current job continues uninterrupted, and the table keeps its original row order. New jobs and retries start at Normal. Local clients with control permission can use job.priority. Job status and queue listings include the numeric priority.

### Transfer waiting generation jobs

Use **Generation → Export waiting jobs** to write a new private JSON file. It contains the waiting new-music projects, including their prompts, lyrics, model names, parameter values and priorities. Keep this file private. Version 1 accepts at most 32 jobs and 1 MiB. The entire export is refused if a waiting job needs an audio input or an editing session.

**Generation → Import waiting jobs** validates the whole bundle before adding jobs. Studio assigns new session IDs and uses the current local engine and output directory. Existing work is preserved. Import pauses dispatch without stopping a running job. Review the queue, check local model availability and choose **Resume**. Reimporting the same file intentionally creates new jobs.

### Recovering unfinished music jobs

Enable **Generation → Queue recovery** for each session. This writes private
prompts, lyrics and parameters in plain text to `unfinished-jobs.json` in
Qt's application data directory. Only one instance may update this file.
After restarting, enable the same action with an empty queue. Review the
restored jobs before pressing Resume. Interrupted jobs start over with fresh
IDs and local engine settings. Check for output already created before a crash.

The waiting-job JSON limits also apply here, including the 32-job limit and
new music only. Recovery skips edit previews, analysis, jobs with file
inputs and any jobs waiting on those unfinished prerequisites. Independent
new music jobs remain recoverable in a mixed queue. When none remain,
Studio removes the recovery file. Explicit export still requires the
entire waiting queue to be portable. If writing fails the last snapshot
may be stale. Disabling recovery leaves the snapshot on disk. With the application
closed you can move or delete the file manually. Invalid files are left intact.

### Ordering related jobs

In the Queue dock choose **Pause queue** before submitting jobs. A running
job can finish. Select a waiting row and choose an earlier pending or running
job from the dependency list. Choose **No dependency** to clear the link.
The list appears only when a link is available. Choose **Resume** when ready.

For automation, pause the queue before submitting jobs, then use the local control permission
and run `resonance-cli call job.dependency '{"job_id":"CHILD","depends_on":"PARENT"}'`.
Resume after checking queue.list. A job can wait for one earlier job to succeed.
Priority applies among ready jobs. This orders execution only and passes no
audio between jobs. Failure or cancellation cancels waiting descendants.
Resubmit those descendants after retrying the parent. JSON transfer and
recovery preserve unfinished links with new IDs. Wait for a running parent
to finish before exporting its waiting children.

### Crossfade an aligned take

Select at least two frames and choose **Selection effects → Crossfade to aligned WAV**.
Use a PCM16 WAV with the same sample rate, channel count and total frame count.
The first selected frame comes from the accepted mix and the last from the
incoming take. The blend is linear within the selection. The accepted mix
resumes immediately outside it, so audition the right boundary before accepting.
Undo and redo work after reopening, even without the incoming WAV.

### Making clips from the accepted mix

Under **Selection effects**, crop saves the selection as a new WAV. Split uses
the selection start as an interior cut point. Enter a new folder name to save
`01.wav` and `02.wav` together. Append joins the entire accepted mix to the
chosen PCM16 WAV in that order. Both inputs must match in channels and rate.

These operations write new PCM16 files without tags or resampling. They leave
the timeline and undo history intact. Import a result to edit it separately.

### Library history and draft restoration

For histories over 100 entries, use **Previous page** and **Next page**.
Search matches titles and paths across all pages. Clearing the search returns
to the page containing the selected recording.

Studio reads the existing JSON history array one record at a time. It keeps
summary fields and file offsets for browsing. **Restore settings** reads the
selected record again and checks its digest before offering to replace the
draft. Keep history records under 16 MiB each. Malformed or oversized entries
prevent writes to that history. If another session changes the file, reopen
Studio before adding more recordings. Keep a backup before repairing history.

### Song details and lyrics

Select a library track and open **File → Song details**. Enter the public
title, artist, album, genre, language or lyrics. Lyrics are user-supplied
text limited to 65536 UTF-16 units. Other fields allow 256 units each.
Save updates history while preserving the original recording and draft.
Clear all fields and save to remove details. Existing exports remain unchanged.

Choose **Export → JSON** before saving for a new local sidecar.
Review everything you typed before sharing it. The Studio version 1 object
contains a stable ID, revision, user origin and the nonempty fields above.
It omits the media path, generation request and engine. Cancelling the file
chooser keeps your saved details. Existing files are never replaced.

**Choose image** attaches a PNG or JPEG of up to 8 MiB and 4096 pixels per
side. Studio preserves the aspect ratio and stores a PNG with a maximum
edge of 512 pixels. Only the image pixels are carried over. A song JSON
export includes the cover in `fields.cover` with type, SHA-256 digest and
base64 data. **Remove image** followed by Save clears the stored artwork.
Neither operation changes the original image or tags the audio file.

For a PCM16 WAV or FLAC library recording, open Song details and choose
FLAC, MP3 or Opus in **Export**. Review the fields before saving. Local
FFmpeg and ffprobe are required. The new recording carries the displayed
song text, lyrics and optional PNG artwork. Matching FLAC, MP3 and Opus inputs and outputs
copy the audio without re-encoding. When encoding from lossless input,
MP3 uses libmp3lame at quality 2 and Opus uses
libopus at 160 kb/s. Both are lossy. Studio
discards old tags, chapters and pictures, then verifies the new tags and
picture before publishing the file. If verification fails, the saved
library details remain available. Choose JSON for other input formats.
The ordinary library Export button copies the original file including
any existing embedded tags.

### YoungLion Music Player on the same desktop

Select a library recording and choose **File → Export for YoungLion Music Player**.
Save a new `history.json` in a separate folder. In Music Player, select this
file as the Resonance Studio history. It references the original audio, so
keep the recording in place and grant Player read access to both files.

The snapshot contains only the song title (or library title) and absolute
local audio path. Keep it private since paths may reveal usernames. The
snapshot stays unchanged when you edit Studio history. Export a fresh file
to update it. This action requires a readable regular audio file and rejects
symbolic links and existing destinations. Playback depends on Player codecs.

### Local analysis adapter checks

Open **Model manager → Local adapters → Check local files** to inspect
the default or remembered folder for each adapter. Choose a trusted
directory. For Demucs supply the trusted safetensors SHA-256. For RVC
confirm voice rights and supply the trusted rvc.json SHA-256. The offline
check reads the required files and reports their count, size and CPU RAM
threshold. It does not download files, import model packages or run
inference. Choose whether to remember the folder for future selections.
The worker checks files and requests any required permissions again when
you submit a job. To check a pinned snapshot from a terminal, run

```bash
"$PY" backends/ace_step/model_download.py --repo "$ACE" --model "$MODEL" --verify-local "$DIRECTORY"
```

Add `--sha256 "$DIGEST"` for Demucs or RVC. Pass `--authorized-voice` only
for an RVC model you have permission to use.

Use **Model manager → Local adapters → Adapter environments** to choose a trusted private
Python environment per model. For example, create a new environment with
`python3 -m venv "$HOME/rs-whisper"`, install the required packages there,
then select the directory containing `pyvenv.cfg`. Studio checks that system
site packages are disabled. This checks the environment layout only.
It does not verify installed packages or sandbox code.

Each Demucs + transcription combination has its own entry. Select a single
environment with dependencies for both stages there. Individual model
entries apply to standalone jobs only. Unconfigured entries use the ACE-Step
environment. **Use ACE-Step environment** clears the selected override.
Changes apply to new jobs. If a selected environment goes missing, restore
it or update its entry before submitting a new job.

The local worker uses CPU adapters for Demucs, Whisper, DeepFilterNet3,
Stable Audio Open, Qwen3-ASR, Qwen3-TTS and VoxCPM2. Admission thresholds
are 4 GiB free RAM for separation and cleanup, 7 GiB for Whisper and 12 GiB
for the others. These are policy thresholds, not measured peak requirements.

The worker verifies the selected local checkpoint and runs offline. Staged
outputs must match the operation before the job folder becomes visible.
Stems must be distinct and aligned. An isolated layer can be shorter than
the selection. A transcript can stand alone or include both subtitle formats.

### Authorized RVC vocal layer

The experimental CPU route targets the six-input pitch-conditioned
[RVC v2 ONNX export](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI/blob/2.2.231006/infer/modules/onnx/export.py)
at 40 kHz, speaker 0. Use an isolated Studio worker environment containing
NumPy, SciPy and ONNX Runtime. The admission floor is 8 GiB of free RAM.
Install dependencies in that environment only. The test suite also uses
`onnx` to create synthetic graphs.

Use only trusted assets whose licenses and voice permissions you verified.
Studio does not download them. The model folder must contain the following files.

- `content.onnx` takes mono float32 [1,1,samples] at 16 kHz and returns
  [1,frames,768] ContentVec features at 50 frames per second.
- `voice.onnx` takes phone, phone_lengths, pitch, pitchf, ds and rnd and
  returns audio. Both graphs must be self-contained.
- Optional `index.npy` contains 8–65536 authorized float32 feature vectors
  of width 768. This route uses exact eight-neighbor retrieval. A FAISS
  binary cannot be used as a NumPy array.
- `rvc.json` is a UTF-8 JSON object mapping those file names to lowercase
  SHA-256 digests. Obtain the manifest digest independently from the trusted
  provider or your verified local export. Never accept an unknown voice
  bundle solely because its own checksums match.

1. Use a 1–50 second mono or stereo PCM16 project at 44.1 or 48 kHz.
   Run Demucs on the accepted mix and keep its aligned `vocals.wav`.
2. Select an unlocked region. Under **Local analysis → RVC**, choose the
   model directory and that vocal stem. Confirm permission for both the
   source recording and the voice model. Enter the trusted manifest digest.
3. Set pitch shift between −24 and +24 semitones and index mix from 0 to
   100 percent. Leave it at zero without a feature bank. Select an output
   folder. Conversion runs on the complete stem, downmixed to mono, with
   autocorrelation pitch estimation and a fixed noise seed.
4. Keep the source stem unchanged. The job exports an aligned
   `converted.wav` with the original channel count. Compare the proposed
   stem replacement and accept or discard. Project changes are confined
   to the selection. A rejected mix can still leave the exported vocal
   in the chosen folder. Delete private exports when no longer needed.

Real voice quality and playback require separate manual acceptance.

RVC checks the selected vocal against the project's sample rate, frame count
and channel count before queuing. The vocal WAV must fit within 16 MiB.
Studio verifies the original file again before conversion and checks both
files against their recorded hashes before preview. If either file or the
selection changed, reselect the intended stem and submit a fresh job.

### Private generation settings

Select a recording in the library and choose **File → Export private
generation settings**. Confirm and choose a new JSON file. Studio leaves
the current draft alone. The exported project can include private prompts,
lyrics and audio codes. Keep it separate from shareable song details.

**File → Open** restores the requested generation controls, including the
original random seed setting. Results may differ on another run. Reselect
any source and reference files before submitting. Studio excludes those
file paths, local engine configuration, generated media and diagnostic logs.
Older records without a project cannot be exported this way.

### Workspace shortcuts and resource readings

Use **Generation → Edit selection** (Ctrl+Shift+E) or **Engine → Model
manager** (Ctrl+Shift+M). Input tools on the toolbar still opens the editor.
Use the platform Command modifier on macOS in place of Ctrl.

**View → Resource monitor** (Ctrl+Shift+R) opens the dock and puts keyboard
focus on its readings. Available RAM, swap and GPU memory use MiB. GPU
usage, model and driver depend on hardware detection. A dash means that
the current sample has no reading. Swap does not increase the memory
budget. Use View to restore a hidden toolbar. Reset layout hides the
resource dock and returns the main panels to their default positions.
