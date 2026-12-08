# Native migration

The scope of 0.1.0 is the native workspace and existing backend integration. Keep inference independent of Qt. The user interface owns editor state, queue, persistent history and playback. The Python worker owns model initialization, tensor execution and memory plans. Only JSON messages and file paths cross the process boundary. Do not introduce a web service for local work.

Protocol: a single pending command per worker, newline-delimited UTF-8 JSON, `ready`, `status`, `log`, `progress`, `result`, `error` events. Commands: `generate`, `sample`, `format`, `diagnose`, `shutdown`. Restart on interpreter or repository changes. Cancelling kills only the worker. Waiting jobs keep their generation parameters and engine settings as snapshots.

Default workspace: central track editor, right-side tabified Library / Queue / Track settings / Advanced settings docks (Library initially active), bottom Engine log, playback toolbar and status bar.

Next: build and smoke-test on the real workstation, verify generation against each checkpoint, add backend capability metadata and model-specific defaults, then port additional audio tools. More aggressive GPU memory optimizations should follow real hardware measurements.
