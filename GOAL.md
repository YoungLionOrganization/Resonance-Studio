# RS-02 — Runtime Optimization, Audio Editing and Multi-Model Architecture

**Status** — Active. Owner reassignment from RS-01. Preserve all previous work. Physical RS-01 acceptance remains open in [MANUAL_TESTS.md](MANUAL_TESTS.md).

Use [29.0–29.6](ROADMAP.md) and their linked contracts. Deliver the following together with deterministic tests.

1. Automatic placement and memory budgets, adaptive CPU/GPU work, offloading, unloading, lazy and combined lifetimes, component reuse and eviction, single DiT loading, checkpoint backing, independent quantizer and detokenizer, KV cache and OOM recovery.
2. Non-destructive waveform timeline, selection, repaint, inpainting, extend, exact exterior PCM, crop, split, merge, fades and crossfades, undo/redo, projects, autosave, crash recovery, original/edit and variant comparisons, tracks and stems.
3. Implement common adapter services and real adapters in order. ACE-Step, Demucs, Whisper, DeepFilterNet, Stable Audio Open, Qwen3-ASR, Qwen3-TTS, VoxCPM2 and RVC. Cover discovery, installation, isolation, capabilities, devices, memory, lifecycle, parameters, progress, cancellation, recovery and validated I/O.
4. Chained jobs, batch, priorities, dependencies, supported pause/resume, retries, persistence, cancellation, resource-aware scheduling, restart recovery, JSON import/export and CLI submission to the running GUI.
5. Preserve native Qt Widgets and QSS. Improve docks, toolbar, menus, model manager, resource monitor, editor and timeline, queue, history, advanced settings, dynamic parameters, progressive disclosure, shortcuts, responsive layout and accessibility.
6. Export MP3, Opus, WAV and FLAC with metadata, lyrics, artwork and generation parameters. Integrate YoungLion Music Player without redundant media or project copies.

Keep execution local. No required HTTP service, unapproved weights, publication, signing, tags or v0.2.0. Use feature/audio-editing for new work and maintenance/0.1 for compatible fixes with forward ports. Record governance and cross-branch contracts on main. Continue independent work across interruptions.

Follow [RULES.md](RULES.md). Completion requires all implementations, passing automated tests and applicable GitHub Actions, verified remote commits, current architecture and roadmap, and complete manual procedures. Preserve MANUAL_TESTS.md at reset. Report pending physical acceptance separately.
