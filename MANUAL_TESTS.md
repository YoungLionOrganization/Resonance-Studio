# Physical acceptance register

RS-01 remains physically unverified. RS-02 development continues independently. Preserve this file through goal resets. Every status below is pending. A source revision for preparation is distinct from a verified commit. Fill in the exact commit, date, device, settings, evidence reference and observed outcome only after execution. Record failure and the next reproducible step. Never commit raw private logs, audio, credentials or weights.

## Shared setup and evidence

Run the numbered Bash blocks in [the hardware guide](docs/RS-01-hardware.md) on an authorized host. Section numbers in the setup column refer to those exact commands. For RS-01 use the pinned worktrees. For RS-02 use the separate worktree commands below in place of section 2. Verify the selected commits with the following commands. Keep builds, caches and reports separate.

```bash
git -C "$R/maint" rev-parse HEAD
git -C "$R/edit" rev-parse HEAD
mkdir -p "$R/evidence"
loginctl show-session "$XDG_SESSION_ID" -p Type -p Desktop
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
```

Use the setup commands below for I01–I03 in addition to sections 1, 2 and 7. Choose one maintenance artifact by absolute path and record its digest. Only use a disposable test account and a local update source.

```bash
prefix="$HOME/YoungLion/Studio Test"
original="$R/original/YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run"
find "$R/ifw-build/installers" -name '*.run'
read -r -p 'Local maintenance setup path: ' setup
sha256sum "$original" "$setup"
mkdir -p "$HOME"/{projects,models,settings}
for item in projects models settings; do printf '%s\n' "$item" > "$HOME/$item/rs01-sentinel"; done
sha256sum "$HOME"/*/rs01-sentinel > "$R/evidence/before.sha256"
```

| ID and feature | Requirements and setup | Test command and actions | Expected outcome and pass criteria | Collect | Verified commit | Status |
|---|---|---|---|---|---|---|
| I01 · #6 fresh install and launch | Plasma 6 Wayland, empty prefix, 1, 2, 7 | Run `"$setup"`, choose the prefix, search for Studio and Maintenance, pin each, close and relaunch after login | Exactly two searchable entries, correct executables, distinct visible icons, correct taskbar grouping, no duplicates | Session, hashes, desktop entries, screenshots before and after login | — | Pending |
| I02 · migration, repair, upgrade, purge and rollback | Clean account, signed original, 1, 2, 7, local IFW repository | Run `"$original"`, migrate per docs/installer.md, remove one owned launcher, run `bash "$prefix/share/resonance-studio/desktop/register.sh" install`. Run `"$prefix/ResonanceMaintenanceTool"` against local-update only, upgrade then uninstall, restore original and run `sha256sum -c "$R/evidence/before.sha256"` | Repair both launchers, verify component versions and CLI, remove only owned files, restore original and preserve all hashes | IFW logs, file inventory, hashes and version list at each step | — | Pending |
| I03 · wizard accessibility | Same session, light/dark, 100% and 200% scaling, 1, 2, 7 | Run `"$original"` and `"$setup"` in separate clean homes. Run each installed `"$prefix/ResonanceMaintenanceTool"`. Navigate with Tab, Shift+Tab, Enter and Esc. Test invalid path, retry and cancellation | Readable focus, path, sizes, progress and errors. Distinguish update, components and removal. Confirm before removal. No clipped controls | Matched before/after captures of both wizards and keyboard notes | — | Pending |
| I04 · Linux packages and playback | Clean CachyOS with audio sink, 1, 2, verified private staging files. Set ARCHIVE and PACKAGE to absolute paths | Run `tar --zstd -xf "$ARCHIVE"` in a fresh directory. Run extracted bin/resonance-studio. Separately run `sudo pacman -U "$PACKAGE"`, `resonance-studio`, `resonance-cli --help`, then `sudo pacman -R younglion-resonance-studio-bin` for the binary repack. Restore the previous verified package | Play audible output, locate worker, remove and restore each isolated version, retain settings and projects. Verify checksums before and after | Package digests, OS, playback backend, worker events, rollback inventory | — | Pending |
| G01 · automatic and explicit profiles | CUDA, fixed authorized ACE snapshot and LM, 1–4 | Run section 6 verify_gpu.py on baseline and candidate. Repeat adaptive with each `--lifecycle` value offloading, unloading, lazy and unloading_lazy | Identical musical settings and seeds, no unsafe admission, record placement and every full DiT load. No redundant loads or idle ownership on supported routes | gpu-validation summaries, peak RSS/PSS, free RAM, swap, VRAM allocated/reserved, transfer counters, elapsed time, checkpoint hashes | — | Pending |
| G02 · batch recovery and export | G01 and audio sink, 1–5 | Run `"$R/maint-build/resonance-studio"`, select private Python and ACE, queue three fixed jobs, cancel active work, restart and retry. Run `ffprobe -v error -show_streams "$exported"` on the chosen MP3 or Opus | Three consecutive completions, no lost job, no orphan worker, decoded audible file of requested duration | Job IDs, PID history, before/after resource traces, probe and listening notes | — | Pending |
| E01 · vocal repaint and instrumental inpainting | Licensed 60 s inputs, 1–5 | Run both section 6 verify_repaint.py commands and `"$R/edit-build/resonance-studio"`. Compare 42–58 s with accepted mix, audition boundaries, undo and reopen. Try bad alignment, locked stem and stale result | Non-silent change, zero exterior sample differences per channel, no clicks, exact undo, stale and malformed jobs rejected | Report JSON, mix hashes, seed, model revision, timings, listening observations | — | Pending |
| E02 · shared adapter queue | Pinned Whisper and authorized speech, 1–5 | Run section 6 verify_analysis.py, then `"$R/edit-build/resonance-studio"` and queue Local analysis after ACE. Try an empty model directory, retry with the approved one and cancel a job | Correct transcript and job routing, no implicit download, safe retry and cancellation, no worker leak | Model revision, queue transitions, CPU peak, redacted transcript assessment | — | Pending |

## RS-02 additional device matrix

These rows describe acceptance only. Keep each unimplemented operation open in roadmap 29.1–29.6. Use sections 1–5, a clean feature build and a separately authorized private model directory and interpreter for each applicable adapter. Never fetch a model or use a voice on the strength of this checklist. Record results separately per model and device.

| ID and feature | Requirements and setup | Test command and actions | Expected outcome and pass criteria | Collect | Verified commit | Status |
|---|---|---|---|---|---|---|
| R01 · codec and memory | G01, verified split-capable checkpoint | Run section 6 GPU command with `--audio-codec verify`, then adaptive with supported checkpoint backing, KV and cache configurations. Simulate pressure within an isolated budget | Native parity and buffer fingerprints, preserved settings, bounded cache, safe recovery or explicit rejection | Stage metrics, load counts, comparisons and OOM diagnostics | — | Pending |
| R02 · model execution | E02, approved model-specific inputs, rights and weights | Run `"$R/edit-build/resonance-studio"` once per ACE-Step, Demucs, Whisper, DeepFilterNet, Stable Audio Open, Qwen3-ASR, Qwen3-TTS, VoxCPM2 and RVC. Discover, choose device, run, cancel, retry, release and switch models | Real validated output for each supported capability, bounded memory, no silent network access or unauthorized voice use | Per-model code and weight revisions, device, memory, quality, recovery and errors | — | Pending |
| R03 · chained jobs and project recovery | R02, E01, writable test project | Follow the R03 procedure below. Chain models, interrupt and reopen the test project. Compare extend, track and stem edits | Stable dependencies and priorities, explicit restart recovery, no duplicates, intact source and accepted audio | Session states, IDs, file hashes and listening results | — | Pending |
| R04 · desktop and player | 1, 2, 5, installed YoungLion Music Player and physical audio sink | Run `"$R/edit-build/resonance-studio"`, navigate all docks with keyboard and screen reader, test scaling and languages. Export four formats and open in Player. Run `ffprobe -v error -show_format -show_streams "$exported"` for each | Accessible layout, correct metadata, artwork, lyrics and parameters, audible playback, no redundant project copies | Screenshots, accessibility observations, export hashes, tags and handoff logs | — | Pending |
| R05 · selected recording handoff | R04, approved completed WAV, Python 3 and installed desktop Music Player | Follow the R05 procedure below | Player imports the intended recording, audio plays through the selected sink, the original hash stays unchanged and the handoff contains only title and path | Studio SHA, Player version, redacted import status, local manifest check, hashes and audio device | — | Pending |

### Prepare separate RS-02 worktrees

Keep the RS-01 lab intact. In a new Bash session on the same authorized
host, repeat section 1 checks and use these commands instead of section 2.
Stop if the directory exists, a revision is unavailable or a build fails.

```bash
umask 077
export R="$HOME/rs02-lab"
mkdir "$R" && cd "$R"
git clone -b main https://github.com/YoungLionOrganization/Resonance-Studio.git main
git -C main worktree add --detach "$R/maint" 231650f6ce75068c9f05c2a87512f8c3f0ea6b91ea2facc8ed0d6643ae72c724
git -C main worktree add --detach "$R/edit" 4b4975eec83135ef7de8e4eecedc9d410c761588acb0d89cdaee19b78cfc6d3a
mkdir "$R/evidence"
for t in maint edit; do
  git -C "$R/$t" rev-parse HEAD
  export XDG_CACHE_HOME="$R/$t-cache"
  cmake -S "$R/$t" -B "$R/$t-build" -G Ninja -DBUILD_TESTING=ON -DCMAKE_BUILD_TYPE=Release &&
    cmake --build "$R/$t-build" --parallel 2 || break
done
test -x "$R/edit-build/verify_edit" && test -x "$R/edit-build/resonance-cli"
```

Use sections 3–5 with the new R. Reuse the approved absolute ACE and PY
paths when available. Check the pinned source, model provenance and device
before testing. Run the following only with approval for actual inference.

### R01 procedure

Use a split-capable approved Turbo checkpoint and the 1.7B LM. Run from
the maintenance checkout, then repeat from the feature checkout. Keep
each report in its original gpu-validation subdirectory. Stop on failure.
Do not try split mode unless verification succeeds on that revision.

```bash
cd "$R/maint"
export XDG_CACHE_HOME="$R/maint-cache" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
base=("$PY" scripts/verify_gpu.py --ace-repo "$ACE" --device cuda:0 --models acestep-v15-turbo --lm acestep-5Hz-lm-1.7B --duration 15 --steps 8 --profiles adaptive --repeat 2)
"${base[@]}" --audio-codec verify
```

Inspect parity and buffer fingerprints. Then compare automatic and
explicit component lifetimes. Run the cache case only when the device
can admit it with unchanged reserves. Record a rejection separately.

```bash
for mode in auto offloading unloading lazy unloading_lazy; do
  "${base[@]}" --lifecycle "$mode" --audio-codec split --checkpoint-backing || break
done
"${base[@]}" --lifecycle unloading_lazy --audio-codec split --checkpoint-backing --layer-cache-mib 256
```

Repeat with `cd "$R/edit"` and `export XDG_CACHE_HOME="$R/edit-cache"`.
Record effective placement, layer cache size, LM and KV policy, full DiT
loads, failures, timings, peaks, transfers and playable output. A fresh
worker repeat does not demonstrate warm reuse. Compare consecutive jobs
in the same Studio worker separately as described in section 6.

### R03 procedure

Use an isolated account. These flags give other processes of the same
user generation and queue control. Configure Studio with the approved ACE
environment, Turbo checkpoint and a writable private output folder.
Close other sessions. Launch from the feature checkout.

```bash
cd "$R/edit"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
cli="$R/edit-build/resonance-cli"
"$R/edit-build/resonance-studio" --automation-generate --automation-control &
studio_pid=$!
```

Enable Generation → Queue recovery with an empty queue. In the same shell
run the block below. Confirm the paused state before submitting.

```bash
"$cli" queue pause
request='{"prompt":"Short percussion study","duration":15,"instrumental":true,"model":"acestep-v15-turbo","seed":42,"idempotency_key":"r03-first"}'
"$cli" generate "$request"
"$cli" generate "$request"
"$cli" queue list
ps -p "$studio_pid" -o pid,args
```

Require one waiting job, identical IDs and replayed=true on the second
response. Add a second new music job in Studio, raise its priority and
make it wait for the first. Confirm recovery is enabled. After verifying
the PID belongs to this disposable session with no other work, interrupt it.

```bash
kill -TERM "$studio_pid"
wait "$studio_pid" || true
"$R/edit-build/resonance-studio" --automation-generate --automation-control &
```

Enable Queue recovery again. Require two paused jobs with fresh IDs and
preserved order, dependency and priority. Check for existing outputs
before resuming. Run the following in the same shell.

```bash
"$cli" queue list
"$cli" queue resume
"$cli" queue list
```

Require the parent to finish before its dependent starts. Check two
playable outputs. Close the session and keep redacted queue states, hashes,
resource readings and exact revision. Use R07–R09 for chained models,
mixer recovery and extension. Temporary media jobs do not restart.

### R05 procedure

Use the RS-02 feature worktree and a fresh evidence directory. Set `AUDIO` to
the absolute path of the authorized completed library WAV. Choose a fixture
whose path contains spaces and non-ASCII characters. Keep the actual path
and manifest private.

```bash
test -f "${AUDIO:?Set AUDIO to the approved library WAV}"
git -C "$R/edit" rev-parse HEAD
handoff=$(mktemp -d "$R/evidence/player.XXXXXX")
printf '%s\n' "$handoff"
sha256sum "$AUDIO" > "$handoff/before.sha256"
"$R/edit-build/resonance-studio"
```

In the library select that WAV, open **File → Song details**, set the title
to **Player check** and save. Choose **File → Export for YoungLion Music Player**
and save `history.json` inside the printed directory. Repeat with the same
destination and verify Studio refuses to replace it. Close Studio.

```bash
python3 - "$handoff/history.json" "$AUDIO" <<'PY'
import json, pathlib, sys
manifest, audio = map(pathlib.Path, sys.argv[1:])
assert json.loads(manifest.read_text(encoding="utf-8")) == [
    {"title": "Player check", "path": str(audio.resolve())}]
print("Selected file and public fields verified")
PY
sha256sum -c "$handoff/before.sha256"
```

In an isolated desktop Player profile select the new manifest as the Resonance
history. Confirm **Player check** appears and plays from the existing file.
Verify playback after restarting Player and rerun the hash check. Record
each failure separately. A passing manifest assertion alone cannot close R05.

### R06 · authorized RVC v2 voice conversion

**Pending** · Verified commit — none. Requires R02, a CPU worker with at
least 8 GiB free RAM, a 1–50 second approved PCM16 mix and matching Demucs
vocals, and permission for the source and target voice. Use a separate
worker environment with NumPy, SciPy and ONNX Runtime. Follow the feature
branch usage guide for the exact single-speaker 40 kHz ONNX and ContentVec
formats. No automatic model installation. Use a trusted manifest digest
from a verified bundle. Keep the recordings and all voice assets private.

```bash
git -C "$R/edit" rev-parse HEAD
uv venv --python 3.12 "$R/rvc-env"
uv pip install --python "$R/rvc-env/bin/python" numpy scipy onnxruntime psutil
"$R/rvc-env/bin/python" -c 'import onnxruntime as ort; print(ort.__version__, ort.get_available_providers())'
test -f "${RVC_DIR:?Set the authorized bundle directory}/rvc.json"
printf '%s  %s\n' "${RVC_SHA256:?Set the trusted digest}" "$RVC_DIR/rvc.json" | sha256sum -c -
"$R/edit-build/resonance-studio"
```

Select the isolated interpreter, open the matching project and select an
unlocked range. Choose Local analysis → RVC. Decline once and confirm no job.
Repeat with approval, enter the trusted manifest digest, pitch 0 and index
0. Cancel a running job and verify no completed folder appears. Retry with
a fresh output folder. Compare and accept, undo, redo and reopen. With an
approved feature bank repeat at +2 semitones and 30 percent index mix.

```bash
for wav in "${VOCALS:?Set the stem path}" "${JOB_DIR:?Set the completed folder}/converted.wav"; do
  ffprobe -v error -show_entries stream=codec_name,channels,sample_rate,duration_ts "$wav"
  sha256sum "$wav"
done
```

Pass only with a changed, intelligible vocal, matching rate, channels and
frame count, no clipping, audible intended pitch change, exact exterior PCM
in the accepted mix, unchanged original and working cancellation and history.
Record Studio SHA, dependency versions, model digests, consent reference,
control values, time, peak host RAM, redacted worker events, frame and
sample comparisons and listening observations. Synthetic graph tests cannot
close this row.

### R07 · Demucs vocal transcription

**Pending. Verified commit —.** Use the feature build from sections 1–5 and
a private CPU worker with torch, matching torchaudio, safetensors and the
approved ASR dependencies. Repeat in a separate environment per ASR if
necessary. Supply an authorized 10–30 second PCM16 song at 44.1 or 48 kHz
with known words, a trusted Demucs safetensors digest, and approved local
directories matching the feature branch pins. Allow at least 7 GiB free
for Whisper or 12 GiB for Qwen3-ASR. These are admission thresholds.

From the feature checkout, set SONG, DEMUCS_DIR, DIGEST and ASR_DIR to
the private input, separation folder, trusted digest and ASR folder. Set
ASR to whisper-large-v3-turbo and repeat with Qwen3-ASR-1.7B.

```sh
git rev-parse HEAD
"$PY" -m pip check
printf '%s  %s\n' "$DIGEST" "$DEMUCS_DIR/hdemucs_high_trained.safetensors" | sha256sum -c -
"$PY" scripts/verify_analysis.py hdemucs_high_trained "$DEMUCS_DIR" "$SONG" --sha256 "$DIGEST"
"$R/edit-build/resonance-studio"
```

Configure the worker with the same interpreter. Open SONG in the editor,
choose Local analysis → hdemucs_high_trained, enter the trusted digest,
then choose ASR under Transcribe vocals. First select an empty directory
and check failure. Repeat with ASR_DIR and cancel during transcription.
Neither run may publish a final job folder. Run again to completion,
leave the transcript unchanged and set RESULT to the new job directory.

```sh
sha256sum "$RESULT"/{bass,drums,other,vocals}.wav "$RESULT/transcript.txt"
"$PY" scripts/verify_analysis.py "$ASR" "$ASR_DIR" "$RESULT/vocals.wav"
```

Require four distinct aligned stems and a nonempty transcript consistent
with the separate vocal run and known words. Listen to vocals and compare
the words privately. Record the SHA, pins, dependency versions, queue
states, peak RAM, output hashes, discrepancies and redacted failure logs.
Keep each model pending until its own checks pass.

### R08 · Track mixer, playback and preview recovery

**Pending. Verified commit —.** Follow E01 setup on a physical audio output.
Use a disposable project and an authorized 60 s vocal recording with aligned
vocal and drum stems. Set MIX, VOCALS and DRUMS to the three PCM16 WAV paths.
Choose a recording with enough headroom for the summed stems. Use a separate
test desktop with no other Studio process or unsaved work.

```bash
git -C "$R/edit" rev-parse HEAD
for input in "$MIX" "$VOCALS" "$DRUMS"; do
  ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,channels,sample_rate,duration_ts "$input"
done
sha256sum "$MIX" "$VOCALS" "$DRUMS" > "$R/evidence/R08.sha256"
"$R/edit-build/resonance-studio" &
studio_pid=$!
```

Check matching PCM format, frame count and channel layout. Import MIX in
Edit selection, save a fresh .rse and select 42–58 s. Open Selection effects
→ Mix aligned tracks. Add VOCALS, lock it, add DRUMS at 50% and enable solo
on DRUMS. Cancel one long preview during preparation. Repeat to completion
and compare Loop A and Loop B. Leave the preview unaccepted. After checking
the PID belongs to this disposable Studio instance, simulate interruption.

```bash
ps -p "$studio_pid" -o pid,args
```

```bash
kill -TERM "$studio_pid"
wait "$studio_pid" || true
"$R/edit-build/resonance-studio"
sha256sum -c "$R/evidence/R08.sha256"
```

Reopen the project, recover the preview, compare both loops, accept, undo
and redo. Reopen the mixer and check levels, lock and solo. Mute DRUMS and
audition again. Require intact source hashes, no preview after cancellation,
no automatic acceptance, unchanged exterior samples, both stems audible
during solo with locked vocals, only vocals in the muted interior, and no
clicks or clipping. Compare exported WAVs with the previous accepted mix
using the E01 sample checks. Record the build SHA, device, driver, sample
rate, channel layout, peak memory, cancellation time, comparison results,
recovery prompts and listening observations privately.

For the exterior comparison set BEFORE and AFTER to WAV exports immediately
before and after acceptance. Run this command for each bounded edit.

```bash
"$PY" - "$BEFORE" "$AFTER" <<'PY'
import sys, wave
with wave.open(sys.argv[1]) as a, wave.open(sys.argv[2]) as b:
    assert a.getparams()[:4] == b.getparams()[:4] and a.getsampwidth() == 2
    hz = a.getframerate()
    assert a.getnframes() >= 60 * hz
    for start, end in ((0, 42 * hz), (58 * hz, a.getnframes())):
        a.setpos(start)
        b.setpos(start)
        for pos in range(start, end, hz):
            n = min(end - pos, hz)
            old, new = a.readframes(n), b.readframes(n)
            assert len(old) == n * 2 * a.getnchannels() and old == new
    a.setpos(42 * hz)
    b.setpos(42 * hz)
    old, new = a.readframes(16 * hz), b.readframes(16 * hz)
    assert old != new and any(new)
    print("Changed selection, zero exterior PCM differences")
PY
```

### R09 · ACE-Step continuation

**Pending. Verified commit —.** Use E01 setup with an authorized 60 s,
48 kHz PCM16 stereo recording, a compatible ACE checkpoint and a physical
audio output. Run these commands from the feature checkout.

```bash
git rev-parse HEAD
"$R/edit-build/resonance-studio"
```

Open the recording as a new edit and export the accepted mix to BEFORE.
Enter a continuation prompt and choose Selection effects → Extend with
ACE-Step → 10 seconds. Cancel once and confirm the project is intact.
Run again and save to a new AFTER path. Reopen AFTER, audition 58–65 s
and listen through the ending. Set BEFORE and AFTER to the export paths.

```bash
"$PY" - "$BEFORE" "$AFTER" <<'PY'
import sys, wave
with wave.open(sys.argv[1]) as a, wave.open(sys.argv[2]) as b:
    assert a.getparams()[:3] == b.getparams()[:3] == (2, 2, 48000)
    assert a.getnframes() == 60 * 48000 and b.getnframes() == 70 * 48000
    for _ in range(60):
        old = a.readframes(48000)
        assert len(old) == 192000 and old == b.readframes(48000)
    tail = b.readframes(480000)
    assert len(tail) == 1920000 and any(tail[960:])
    print("Exact original PCM and ten additional seconds")
PY
```

Require exact prefix PCM, audible new material without clicks or a gap at
the join, unchanged source project and no published output on cancellation.
Record SHA, model revision, device, prompt reference, seed, timings, peak
memory, comparison output and listening notes. Retain files privately.

### R10 · Keyboard navigation, resource readings and source comparison

**Pending. Verified commit —.** Complete sections 1, 2 and 5 on a physical
Plasma Wayland desktop with a working audio output. Use a disposable R08
project with an accepted gain change. Keep a copy of the approved test
source for the last check. No model is required.

```bash
git -C "$R/edit" rev-parse HEAD
wpctl status
free -m
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,memory.free --format=csv
QT_QPA_PLATFORM=wayland "$R/edit-build/resonance-studio"
QT_QPA_PLATFORM=wayland QT_SCALE_FACTOR=2 "$R/edit-build/resonance-studio"
```

On each launch use a narrow window and a maximized window. Try Light,
Dark Gold and System in English, Turkish and Azerbaijani. Use a screen
reader and keyboard. Open the resource dock with Ctrl+Shift+R, navigate
the readings, undock and redock, restart, then reset the layout. Compare
current readings with fresh command output. Allow for sampling time and
memory used by the application. Missing readings must appear as a dash.
Check that View restores a hidden toolbar. Open Model manager with
Ctrl+Shift+M and the editor with Ctrl+Shift+E.

Focus the waveform, change both boundaries with the arrow keys and Shift,
and preview a fade. Switch among Loop original, Loop A and Loop B. Listen
for the unmodified source, accepted gain and proposed fade respectively,
within the same interval. With playback stopped and the editor closed,
replace the disposable source with a different WAV of the same duration.
Reopen and verify that only the matching original can restore the project.

Require reachable controls, visible focus, readable values without overlap,
announced labels and distinct playback from the three sources. Record SHA,
scaling, themes, languages, physical sink, screen reader, keyboard results,
redacted screenshots, resource samples and listening notes.

### R11 · Offline inventory, cleanup, effects and speech

**Pending. Verified commit —.** Repeat separately for each authorized
model. Use R02 setup, a writable private results directory, 60 seconds
of approved PCM16 48 kHz speech with headroom, and a private environment
for each dependency set. Set PY to that environment's Python, ACE to the
checkout, DIRECTORY to an approved local snapshot and MODEL to the exact
identifier below. Keep networking disabled. Obtain model and voice
permission separately. The commands do not download anything.

| MODEL | Additional requirements | Operation and acceptance |
|---|---|---|
| DeepFilterNet3 | 4 GiB free RAM, DeepFilterNet, trusted DeepFilterNet3.zip | Use speech with background noise. Compare clean.wav with the original for retained speech, frame alignment, noise reduction and audible delay. |
| stable-audio-open-1.0 | 12 GiB free RAM, diffusers and authorized gated weights | Confirm the license. Request a short nonmusical rain effect. Verify an audible matching texture and an intact voice outside the selection. |
| Qwen3-TTS-12Hz-1.7B-CustomVoice | 12 GiB free RAM, qwen-tts and rights to the selected stock voice | Choose an authorized stock voice and a short original spoken sentence. Check words, voice and intelligibility. |
| VoxCPM2 | 12 GiB free RAM, voxcpm and PyTorch ≥ 2.6 | Use an original short spoken sentence without a reference voice. Verify intelligibility, no denoiser download and no network request. |

Supply a separate recording of at least 60 seconds at
`$R/inputs/r11-speech.wav`. The shorter Whisper fixture cannot cover
the selection. Prepare this file once before testing the four models.

```bash
ffmpeg -n -v error -i "$R/inputs/r11-speech.wav" -t 60 -ar 48000 -ac 1 -c:a pcm_s16le "$R/audio/r11-speech.wav"
"$PY" - "$R/audio/r11-speech.wav" <<'CHECK'
import sys, wave
with wave.open(sys.argv[1]) as recording:
    assert recording.getparams()[:4] == (1, 2, 48000, 60 * 48000)
CHECK
sha256sum "$R/audio/r11-speech.wav" > "$R/evidence/R11.sha256"
```

These CPU admission floors exclude desktop reserves. Use compatible
torch and torchaudio builds. Run from the delivered feature checkout.

```bash
git rev-parse HEAD
"$PY" -m pip check
"$PY" -m pip list --format=freeze > "$R/evidence/$MODEL-packages.txt"
"$PY" backends/ace_step/model_download.py --repo "$ACE" --model "$MODEL" --verify-local "$DIRECTORY"
if [ "$MODEL" = DeepFilterNet3 ]; then
  "$PY" scripts/verify_analysis.py "$MODEL" "$DIRECTORY" "$R/audio/r11-speech.wav"
fi
"$R/edit-build/resonance-studio"
```

Use Model manager → Local adapters → Adapter environments to select
the corresponding environment. Check local files against an empty folder
first. Then verify the approved folder and remember it. Reopen the
manager and confirm the suggested directory. In Edit selection open the
60 s r11-speech.wav fixture, save BEFORE and select 42–58 s. Choose Local analysis and
the model. For generated layers use seed 42 and level 25%. Cancel once
and rerun to completion. Set RESULT to the successful job directory.

```bash
for path in "$RESULT"/*.wav; do
  ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,channels,sample_rate,duration_ts "$path"
  sha256sum "$path"
done
```

Require a rejected empty folder, valid pins, no final job directory on
cancel, matched channels and sample rate, and full duration for clean.wav
or mix.wav. Each layer.wav must fit in 16 s. Compare before accepting,
export AFTER and run the R08 exterior check against BEFORE. Reject
clipping, missing content or unintended timing shifts. Record the exact
SHA, environment, model pins, permissions, seed, elapsed time, peak RAM,
redacted diagnostics, output properties and listening notes per model.
