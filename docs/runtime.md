# Runtime requirements and deployment

## Current development build

Resonance Studio is a native C++23 Qt 6 Widgets application. It launches
a local Python worker through QProcess only when an inference job needs it.
The worker communicates over stdin/stdout (JSON Lines). No HTTP server,
Gradio UI, Ollama, separate desktop AI application or cloud API is required.

| Component | Current requirement |
|---|---|
| GUI | Qt 6 Core, Gui, Widgets and Multimedia; Qt platform/media plugins |
| Build from source | C++23 compiler, CMake, Ninja, Qt development files |
| Inference | Existing compatible Python environment with ACE-Step dependencies, including PyTorch and safetensors |
| Backend implementation | ACE-Step source checkout, configured in engine settings |
| Models | Local DiT, VAE, text encoder and optional LM checkpoints |
| NVIDIA acceleration | Compatible NVIDIA driver and CUDA-enabled PyTorch; CUDA toolkit is not inherently needed for prebuilt wheels |
| Hardware status | Linux procfs; Windows native memory API; macOS native `sysctl`/`mach` memory estimate in desktop and Python (`psutil` optional on Windows/macOS). NVIDIA status is optional; worker `diagnose` reports detected PyTorch accelerators (`cpu`, `cuda`, `rocm`, `mps`, `xpu`) without treating unqualified backends as supported. |
| Audio | Qt Multimedia platform backend and codecs; ACE audio dependencies vary by requested format |

New installations default to the platform application-data directory under
runtime/ace-step and runtime/python. Existing ~/AI/music/ACE-Step-1.5 and
~/AI/.envs/ace directories are discovered for backward compatibility;
explicit saved settings take precedence. No downloads are triggered. The app accepts an explicit Python executable (including leading `~`) or an
environment directory (venv or supported Conda layout), and resolves worker/MCP paths across development builds, staged `share/resonance-studio` prefixes and macOS `.app/Contents/Resources` bundles. It does not require
the source checkout used to compile the desktop. To stage the app and
worker, use `cmake --install build --config Release --prefix stage`.
This is not a complete installer: Qt libraries/plugins and the Python
runtime still need to be provided. Unsupported/unknown memory
values stay unknown rather than being reported as zero.
HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE are set for desktop worker startup.
The worker can retain loaded models between jobs; use Engine > Unload model
to release them. Closing the app terminates the worker.

## Distribution target (development implementation)

The default native IFW setup stages Qt and pinned ACE source without Python
or PyTorch. Engine > Runtime setup discovers/checks existing interpreters and
can install missing dependencies into a private environment after approval.
A complete relocatable Python payload is available only in explicit offline builds. The Model
Manager offers explicit bundled source preparation and official checkpoint
downloads. See [installer build and verification](installer.md). No actual
installer or update feed has been published. Platform-specific wheelhouse
locks, clean-machine testing, license review and publication remain open.
