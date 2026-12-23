# RS-01 hardware handoff

Use a dedicated local test account on x86-64 Arch or CachyOS. These are setup instructions for the operator. No GPU, Plasma or real model execution was verified in the cloud. Start with a fresh directory. Keep the blocked assignment intact and keep this host separate from other development work.

## 1. Prepare Plasma and audio

On an existing CachyOS Plasma installation with a working NVIDIA driver, skip desktop and driver installation. On a fresh standard Arch installation with the stock linux kernel and a supported modern NVIDIA GPU such as an RTX 5060, run as an administrator in Bash. Do not replace an existing distribution driver, desktop manager or conflicting audio stack blindly. For a custom kernel use the distribution's matching driver and kernel headers. With Secure Boot the module must also be trusted.

```bash
sudo pacman -Syu --needed plasma-meta sddm konsole pipewire pipewire-audio pipewire-pulse wireplumber
sudo pacman -S --needed nvidia-open nvidia-utils
sudo systemctl enable sddm.service
```

On both systems install the development tools and create a test account if needed.

```bash
sudo pacman -Syu --needed base-devel git cmake ninja qt6-base qt6-multimedia qt6-multimedia-ffmpeg ffmpeg desktop-file-utils uv patchelf gnupg curl
sudo useradd -m -s /bin/bash rs01
sudo passwd rs01
```

Reboot after saving work. In SDDM select Plasma (Wayland) or Plasma, sign in as rs01 and open Konsole. Run the following blocks in that same Bash session. Do not source the cloud env.sh, which forces offscreen Qt. Keep the normal session variables. Check that the first two session checks show wayland, KWin and Plasma are running, the GPU is listed, and wpctl shows a real output sink. Play a known audio file through it.

```bash
echo "$XDG_SESSION_TYPE $WAYLAND_DISPLAY"
loginctl show-session "$XDG_SESSION_ID" -p Type -p Desktop
pgrep -x kwin_wayland
pgrep -x plasmashell
test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
wpctl status
free -h
df -h "$HOME"
```

Stop on any failed prerequisite. Use a driver compatible with CUDA 12.8 and the GPU. The PyTorch wheel supplies its CUDA runtime. A full CUDA toolkit is unnecessary for this check.

## 2. Restore the exact checkpoint

Use a clean folder. The following creates detached verification worktrees so an older revision cannot overwrite newer owner work. Check the remote tips first. If main differs, reconcile AGENTS.md, RULES.md and GOAL.md before continuing.

```bash
umask 077
export R="$HOME/rs01-lab"
mkdir "$R" && cd "$R"
git clone -b main https://github.com/YoungLionOrganization/Resonance-Studio.git main
git -C main rev-parse HEAD
cat main/AGENTS.md main/RULES.md main/GOAL.md
git -C main branch -r -v --no-abbrev
```

Expected main is 0c4d24beb1957eef2355ace87504a3c6989e5287fb27578e121f93a8ee27b778.

```bash
git -C main worktree add --detach "$R/maint" 42eb1d5746713d504d7bf6d1027919e788afa5b585b30c0ae75110016850e3dc
git -C main worktree add --detach "$R/edit" 95bff046c40fb7a2ef47e37dde18bb07cb1152d9ed2a943a787b458fa5793c13
for t in maint edit; do
  mkdir -p "$R/$t-cache"
  XDG_CACHE_HOME="$R/$t-cache" cmake -S "$R/$t" -B "$R/$t-build" -G Ninja -DBUILD_TESTING=ON -DCMAKE_BUILD_TYPE=Release &&
  cmake --build "$R/$t-build" --parallel 2 || break
done
test -x "$R/edit-build/verify_edit"
```

## 3. Provision the approved runtime

Only run download steps after accepting the source, runtime and weight licenses and authorizing their use. If already provisioned, set ACE and PY to the absolute checkout and Python executable paths instead. Never commit or upload private audio, credentials, models or environments. The pinned hosted ACE source below differs from the older f36ff660 benchmark. Do not pool their results.

```bash
export ACE="$R/ACE-Step-1.5"
export PY="$R/ace-env/bin/python"
git clone --branch v0.1.8 --depth 1 https://github.com/ACE-Music/ACE-Step-1.5.git "$ACE"
git -C "$ACE" rev-parse HEAD
```

Require dce621408bee8c31b4fcf4811682eb9359e1bc94. If the tag differs, stop. The pinned source declares Python 3.11 or 3.12. Use 3.11 for the repository lock.

```bash
uv venv --python 3.11 "$R/ace-env"
uv pip install --python "$PY" --require-hashes --only-binary :all: \
  --index https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match \
  -r "$R/maint/packaging/locks/linux-x86_64-cu128.lock"
"$PY" -c 'import torch,torchaudio; print(torch.__version__,torchaudio.__version__,torch.version.cuda); assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0),torch.cuda.mem_get_info()); print(torch.ones(1,device="cuda").item())'
"$PY" "$R/maint/backends/ace_step/runtime_setup.py" --ace-source "$ACE" --variant cu128
```

Require a clean probe. If the pinned wheels cannot resolve or the probe reports problems, keep the exact error and stop. Do not remove hash checks, install arbitrary replacements, or change the system Python.

## 4. Stage one fixed set of weights

Use the repository downloader for new directories only. If you already have trusted models, skip their download commands and verify their provenance. The ACE downloader resolves an official Hub revision, validates it and saves .resonance-source.json. Retain the same files and revisions for all comparisons. Whisper is the one optional adapter chosen here. Its repository pin is openai/whisper-large-v3-turbo at 41f01f3fe87f28c78e2fbf8b568835947dd65ed9. Do not download other optional adapters.

```bash
DL="$R/edit/backends/ace_step/model_download.py"
"$PY" "$DL" --repo "$ACE" --core
"$PY" "$DL" --repo "$ACE" --model acestep-5Hz-lm-1.7B
"$PY" "$DL" --repo "$ACE" --model whisper-large-v3-turbo
export WHISPER="$ACE/analysis-models/whisper-large-v3-turbo"
find "$ACE/checkpoints" "$WHISPER" -name .resonance-source.json -print -exec cat {} \;
find "$ACE/checkpoints" "$WHISPER" -type f -name '*.safetensors' -print0 | sort -z | xargs -0 -r sha256sum > "$R/weights.sha256"
sha256sum -c "$R/weights.sha256"
```

Check for nonempty safetensors in checkpoints/acestep-v15-turbo, checkpoints/vae, checkpoints/Qwen3-Embedding-0.6B and checkpoints/acestep-5Hz-lm-1.7B. The LM is for batch comparison. Repaint uses the first three with LM disabled. Keep at least 7 GiB free host RAM for the Whisper admission check. This is a floor, not a peak estimate.

## 5. Supply authorized audio

Place your own or licensed files in the private inputs directory. Use a vocal song with a chorus at 42–58 seconds, an instrumental with a bridge at the same interval, and 10–30 seconds of clear speech for Whisper. Document consent and use rights privately. Write prompt.txt and bridge-prompt.txt in UTF-8 and lyrics.txt with the intended two changed lines. Use the names below or adjust the input filenames. Each music input must contain at least 60 seconds.

```bash
mkdir -p "$R/inputs" "$R/audio" "$R/export"
```

After copying the inputs, run the following.

```bash
for name in chorus bridge; do
  ffmpeg -n -v error -i "$R/inputs/$name.wav" -t 60 -ar 48000 -ac 2 -c:a pcm_s16le "$R/audio/$name.wav"
done
ffmpeg -n -v error -i "$R/inputs/speech.wav" -t 30 -ar 48000 -ac 1 -c:a pcm_s16le "$R/audio/speech.wav"
for f in "$R"/audio/*.wav; do
  ffprobe -v error -show_entries stream=codec_name,sample_rate,channels,duration "$f"
done
sha256sum "$R"/audio/*.wav > "$R/audio.sha256"
```

Confirm both music durations are 60 seconds. Keep the inputs and accepted mix unchanged. Use absolute paths.

## 6. Run or hand off

Start a local Codex session from Konsole in the test account with access to the lab. A cloud chat cannot inherit your local GPU or Wayland socket. If running manually, these commands start the actual model checks. Stop if admission fails. Do not lower memory reserves. Use the same Bash session as above.

```bash
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
cd "$R/edit"
export XDG_CACHE_HOME="$R/edit-cache"
"$PY" scripts/verify_analysis.py whisper-large-v3-turbo "$WHISPER" "$R/audio/speech.wav"
"$PY" scripts/verify_repaint.py "$R/audio/chorus.wav" --verifier "$R/edit-build/verify_edit" --ace "$ACE" --device cuda --prompt-file "$R/inputs/prompt.txt" --lyrics-file "$R/inputs/lyrics.txt"
"$PY" scripts/verify_repaint.py "$R/audio/bridge.wav" --verifier "$R/edit-build/verify_edit" --ace "$ACE" --device cuda --prompt-file "$R/inputs/bridge-prompt.txt"
cd "$R/maint"
export XDG_CACHE_HOME="$R/maint-cache"
"$PY" scripts/verify_gpu.py --ace-repo "$ACE" --models acestep-v15-turbo --lm acestep-5Hz-lm-1.7B --device cuda:0 --duration 15 --steps 8 --profiles auto safe gpu stream gpu_stage adaptive --repeat 3
```

The verifier repeats use fresh workers. Separately exercise the Studio queue with three consecutive jobs on one worker, active cancellation, restart and playable MP3 or Opus export. In the editing build configure the ACE checkout and private interpreter, use Local analysis with the Whisper folder and a private export directory, and verify missing-model behavior offline. Keep gpu-validation reports private. Record exact versions, memory peaks, load counts, timings, failures, alignment, exterior PCM, non-silent changes, undo, recovery, stale results and listening observations.

For the installer pass, provide Qt 6.8.3 and Qt Installer Framework 4.7 SDK paths, the signed original and a locally built maintenance setup. The portable and Arch archives are separate v0.1.0 trials. Use the test account, a prefix such as $HOME/YoungLion/Studio Test, and an isolated local update repository. Capture both wizards before and after, search and launch both entries, check distinct icons, pin and relaunch, test migration, repair, upgrade, purge and rollback, and verify project/model/settings hashes. Do not enable a production feed or publish.

For remote review share only sanitized summaries, hashes, version information, screenshots cleared of personal data and test results. Keep raw reports, music and weights local. Do not send SSH keys, API tokens or login credentials.

## 7. Local installer preparation

Run these in a separate Bash subshell on the hardware host after approval for the SDK and bootstrap downloads. Stop on failure. Keep the normal Plasma session for wizard testing. The build uses the existing maintenance version and a private local update repository.

```bash
(
set -e
cd "$R/maint"
uv venv --seed --python 3.11 "$R/packaging-env"
source "$R/packaging-env/bin/activate"
python -m pip install aqtinstall==3.3.0 setuptools Cython==3.2.4
python -m aqt install-qt linux desktop 6.8.3 linux_gcc_64 -m qtmultimedia -O "$R/qt"
python -m aqt install-tool linux desktop tools_ifw qt.tools.ifw.47 -O "$R/ifw"
export CMAKE_PREFIX_PATH="$R/qt/6.8.3/gcc_64"
export IFW_ROOT="$R/ifw/Tools/QtInstallerFramework/4.7"
export PATH="$CMAKE_PREFIX_PATH/bin:$IFW_ROOT/bin:$PATH"
export XDG_CACHE_HOME="$R/maint-cache"
python scripts/build_installer.py --ace-repo "$ACE" \
  --ace-revision dce621408bee8c31b4fcf4811682eb9359e1bc94 \
  --ifw-root "$IFW_ROOT" --build-dir "$R/ifw-build" \
  --update-repo "$R/local-update" --parallel 2
find "$R/ifw-build/installers" -name '*.run' -exec sha256sum {} +
)
```

To obtain the previously verified original for migration, use the exact signed manifest and setup hash. Do not run it if any check fails.

```bash
(
set -e
mkdir "$R/original"
cd "$R/original"
file=YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run
for asset in manifest.json manifest.json.sig "$file"; do
  curl -fSL "https://github.com/YoungLionOrganization/Resonance-Studio/releases/download/v0.1.0/$asset" -o "$asset"
done
gpgv --keyring "$R/maint/releases/trusted-release-keys.gpg" manifest.json.sig manifest.json
printf '%s  %s\n' 67aa63d74373db0eebbaa19f3937a072b699da9d117d7a94e9cf23061dc2b229 "$file" | sha256sum -c -
chmod 700 "$file"
)
```
