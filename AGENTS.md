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

## Release gate

v0.1.0 is unreleased. Do not create release tags, GitHub Releases, published packages or automated publication triggers for it until the project maintainer explicitly authorizes publication. CI may build and test development commits without publishing them.
