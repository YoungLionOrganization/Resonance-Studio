# YoungLion Resonance Studio

A local music and audio production studio built with C++23 and Qt 6 Widgets. ACE-Step is the first inference backend, running through a dedicated Python subprocess without a local web server.

**Development status:** work in progress toward v0.1.0. No release has been authorized.

## Architecture

- Native Qt Widgets workspace with movable docks, toolbars and a menu bar.
- Language catalogs for English, Turkish and Azerbaijani; stable protocol keys independent of UI language.
- Separate QSS themes: Dark Gold, Light and System.
- Local JSON Lines IPC over stdin/stdout using QProcess.
- Adaptive inference, model selection, generation queue and audio library.
- Existing ACE-Step checkpoints and compatible Python/PyTorch environments are reused.

The desktop application and its Python backend are being migrated incrementally. Native compilation and real GPU inference must be verified before the first release.

## Development

See [runtime requirements](docs/runtime.md), [architecture](docs/architecture.md), [GPU validation and experimental streaming](docs/gpu-validation.md), and [contribution rules](AGENTS.md), and [runtime priorities](docs/runtime-priorities.md).

The first public release will be created only after explicit maintainer approval. Source commits on main do not constitute a release.
