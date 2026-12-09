# YoungLion Resonance Studio — development rules

- Product name: YoungLion Resonance Studio. Repository: YoungLionOrganization/Resonance-Studio.
- Use small, independent English Conventional Commits. Group tightly coupled files; avoid artificial commit fragmentation.
- Keep builds and tests working as features are integrated.
- Use C++23, Qt 6 Widgets and separate QSS files. Add translatable UI text through language catalogs from the start.
- Preserve stable language-neutral model and IPC keys. Never translate project text, checkpoint identifiers or filesystem paths.
- Keep local inference independent of the GUI. Use QProcess and JSON Lines; do not introduce a local HTTP server or REST API.
- Prefer hardware-aware memory policies; do not silently change musical parameters or skip model layers.
- Do not commit model weights, generated audio, local user settings, credentials or virtual environments.
- Preserve the repository license.
- Independence and cross-platform compatibility are YoungLion requirements. Keep the desktop and local worker usable independently. ACE-specific hooks stay inside the ACE adapter; no OS or NVIDIA assumptions in generic interfaces.
- Prefer the standard library, Qt and existing dependencies. Do not add a framework, abstraction, or backend solely for a possible future use case.
- Keep verified inference paths intact during refactoring. Do not weaken admission, CUDA execution or release checks to get a passing test.
- Treat Linux, Windows and macOS as distinct qualification targets. Document unverified runtime/device combinations honestly. Never equate a build or a mocked test with real inference.
- At the end of every Resonance Studio development conversation, include a brief outstanding-runtime-priority reminder from docs/runtime-priorities.md, updating that file when evidence changes.

## Release gate

v0.1.0 is unreleased. Do not create release tags, GitHub Releases, published packages or automated publication triggers for it until the project maintainer explicitly authorizes publication. CI may build and test development commits without publishing them.
