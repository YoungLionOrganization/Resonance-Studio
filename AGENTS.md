# YoungLion Resonance Studio — development rules

## Current assignment and handoff

Read [RULES.md](RULES.md) and [GOAL.md](GOAL.md) before selecting work. For a file-driven `/goal`, use the named outcomes to limit roadmap selection. Follow explicit owner requests independently. An idle goal authorizes no backlog work.

Track maintenance and feature revisions separately. Verify fixes on each affected branch before claiming parity.

On every resume compare remote main, your working revision and existing evidence. Record the next unmet check before yielding. Preserve the goal on failure or interruption. Verify the reset on main before marking the Codex goal complete. Stop there, even if more roadmap items remain.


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

v0.1.0 is public and immutable. Keep compatible fixes and packaging in maintenance/0.1. Develop editing and additional adapters in feature/audio-editing with separate build, test and cache directories. Never point development builds at production update feeds. Before work and after each feature increment inspect issues, CI, setup, upgrades, playback and generation. Reproduce regressions on maintenance, add a failing test, ship the smallest compatible fix and port it forward.

Release authority is task-specific. Require explicit scope, an unused patch with a user-visible fix, trusted maintenance SHA, passed checks, protected approvals, manifest signature and exact uploaded hashes. Check the existing index before promotion. Never infer permission for another version, keys, publisher, store agreement or production channel. Do not create v0.2.0 under the current task.

For audio edits compare changed, non-silent selection and exact exterior PCM against the previous accepted mix. Test cancellation, stale revisions, recovery and locked stems. Keep optional adapters isolated behind one queue. Check pinned code and weight licenses separately and require permission for downloads and voices. Record branch, revision, fixture rights, device, commands, metrics, known gaps and next open ID. Separate listening, model execution, package installation and public access.

## Repository contract

Read the runtime ledger before changing admission or placement. Preserve numerical settings and distinguish measured hardware results from estimates.

Read the applicable local sources before editing — [docs/runtime-priorities.md](docs/runtime-priorities.md), [docs/architecture.md](docs/architecture.md), [LICENSE](LICENSE), [README.md](README.md).

Read the [architecture](ARCHITECTURE.md) preamble once. Pick the smallest relevant open ID in the [roadmap](ROADMAP.md), then read its linked section, ancestors and prerequisites. Keep IDs stable. Add children for partial work. Refresh line references after edits. Check a leaf only with its source, test or fixture, revision and observed result; explicitly named historical/documented facts are not fresh execution evidence. Reopen contradicted claims. Check a parent only after every child passes.

## Roadmap-driven development and context budget

1. Confirm the exact repository, branch and source revision, owner instructions, relevant issues/PRs and freeze/release status. Read the shared preamble and ROADMAP.md rules once per session. Read only the required architecture line ranges, ancestors, dependencies and relevant source/tests. For GitHub retrieval use start/end lines at the same revision. Do not load all of ARCHITECTURE.md or the historical ledger for every narrow task.
2. Select the smallest open brief(s) and inspect actual implementation. Prioritize P0 correctness, admission, portability, installer and release qualification. Reproduce reported failures rather than assuming they persist. Add permanent IDs/children for missing or partial scope; never renumber existing IDs or invent issue references.
3. Identify the contract, resource and trust boundary, expected outcome, affected hardware and compatibility constraints. Prefer a failing regression before a fix, maintain independent desktop/worker contracts, and run the smallest relevant checks before broader tests. Keep future native inference and experimental accelerator designs separate from the current ACE adapter.
4. Record evidence: exact source SHA (including SHA-256 repositories), test/fixture, environment, command, expected and observed result. For inference record ACE/checkpoint revision, Python/PyTorch/device, effective settings, output and resource metrics; for installers bind report to exact artifact digest. Source tests, mock IPC, compiled ABI3, CI, actual inference, clean setup and signing are different evidence classes.
5. Keep root architecture/roadmap consistent with docs/architecture.md, docs/runtime-priorities.md and docs/release-readiness.md. Update those specialized documents only when actual contracts or measured evidence change. Run `python3 scripts/sync_roadmap_refs.py` then `python3 scripts/sync_roadmap_refs.py --check` and `python -m pytest -q tests/test_roadmap_refs.py`. Commit coupled requirement/range edits together; add new issue links when they exist. No issue closure on documentation alone.
6. Review diff, report completed requirement IDs, commits, exact checks and blockers. Do not convert historical observations or green CI into physical/release evidence. Keep unresolved leaves unchecked; parent state is derived from children. Respect explicit owner branch instructions per task, otherwise use the existing branch/review policy.

## Runtime engineering constraints

- Separate placement (`resident`, `staged`, `stream`, `hybrid`, `sequential`, `cpu`) from lifetime (`offloading`, `unloading`, `lazy`, `unloading_lazy`). Offload retains data on another permitted tier; unload releases the owned component for validated reload; lazy defers materialization; unloading_lazy combines both. Automatic selection must account for current workload, real host/VRAM availability, supported geometry and desktop reserves. Never substitute model, precision, CFG, seed, duration, steps, decoder blocks or token count to fit a request. Preserve explicit settings; show effective compatible values separately.
- Native codec and zero GPU layer cache remain defaults. Keep quantizer/detokenizer separated from unnecessary full DiT materialization on qualified split routes; require exact parity and buffer fingerprints, one full DiT materialization, bounded latent reuse and actual audio. Direct GPU lazy LM, KV-cache offload, checkpoint backing, cache and prefetch must be explicitly capability-gated; retain safe rejection and native reference. The 260 s SFT + 1.7B LM scoped cache fallback needs physical qualification. Do not lower desktop reserves.
- Measure wall/stage time, RSS/anon/file/PSS where available, minimum available RAM, swap pressure, CPU seconds, physical I/O, CUDA allocation/reservation and directional logical H2D/D2H independently. Nested counters and independently sampled peaks are not additive. Unknown metrics stay unknown. Use matched seeds, model/revision/runtime, settings and cold/warm/repeat conditions; record failures. No automatic default change based on one uncontrolled run. Keep `gpu-validation` as the fixed output root with unique child directories; never rename it for each run.
- Keep ACE hooks inside its adapter, one checkout per process, no OS/GPU assumptions in generic contracts. Historical local ACE f36ff660 and hosted public v0.1.8 dce621408 are different qualification targets. C++23/Qt Widgets stays the current native host; Python remains the inference adapter until an approved, measured migration. ABI3 import compatibility does not establish supported ACE Python range or real inference.
- One authoritative queue, immutable jobs, one owned worker shared by GUI/CLI/headless/MCP. Private QProcess protocol is distinct from opt-in local socket/named-pipe API; no TCP/HTTP, arbitrary shell, silent new session or widened permission. Same-user access is not a security sandbox. Cancel only owned processes, bound inputs/outputs, preserve user data and redacted diagnostics.
- Runtime and model downloads require explicit user approval, pinned identity, verified hashes, bounded staging, clear progress, safe resume and recoverable atomic migration. External Python, checkpoints, user audio and settings are not installer-owned. Preserve thin setup and optional offline runtime; measure current installer size and qualify native Linux/Windows/macOS separately. No silent system Python downgrade or dependency installation.
- Maintain local-first and ad-free operation, separate QSS, Light/Dark Gold/System and EN/TR/AZ. Never translate machine keys, paths, checkpoint IDs, prompts or lyrics. Keep quality, resource safeguards, accessibility and licensing intact. No weights, generated audio, private reports, credentials or virtual environments in commits.
- Keep signed releases immutable. A public installer is not evidence of platform trust or real inference.

## End-of-conversation runtime handoff

Briefly report offloading, unloading, lazy, unloading_lazy and automatic selection; broader codec/DiT parity, direct GPU lazy LM and scoped KV fallback, GPU transfer/cache, measured planner, cross-platform/adapter, quality benchmarks, durable session/CLI/MCP and installer/release gates. State what was actually measured versus pending. Update docs/runtime-priorities.md only when evidence changes; do not make new claims from a documentation edit.

## Owner workflow · Atomic & Incremental Commits

These defaults apply to every personal and organization project unless the owner explicitly changes them. Keep repository-specific constraints in force. Inspect the tree, working changes, history, relevant policies and nearest instructions before editing. Preserve unrelated work. Break the task into observable increments with a check for each.

- Review the diff, run relevant checks and commit each meaningful increment promptly during development. Never save the entire task for a final batch. Prefer a single file when independent. Keep coupled changes together so each commit remains coherent, reviewable, traceable, reversible, testable and buildable. Never split just to increase the count.
- Separate features (`feat`), fixes (`fix`), architecture and restructuring (`refactor`), formatting and visual changes (`style`), optimization (`perf`), tests (`test`), documentation (`docs`), build and packaging (`build`), automation (`ci`), maintenance (`chore`) and reversions (`revert`) when independent. Isolate dependencies, cleanup, security, platform compatibility and newly discovered defects by purpose. Update tests and documentation alongside behavior.
- Use short, specific English Conventional Commits. Add a scope, explanation of why or breaking change notice where useful. Check staged files for unrelated edits, secrets, temporary files and unnecessary build output.
- Use a suitable branch for substantial changes. Respect permissions and branch protections. Before a PR review changes, build status and relevant test results. Preserve the incremental history in review. Avoid unnecessary squash. Rewrite history only on explicit request or when repository policy requires it.

## Working with the engineering plugins

Apply each practice within its scope. Follow the project's own release, compatibility and review rules even when a tool is unavailable.

- **GitHub** · Confirm owner, repository, branch and revision. Read applicable issues, reviews and checks. Link changes to requirement IDs and evidence. Separate local results from remote CI. Never infer permission to publish, merge or change protection from write access.
- **Superpowers** · Select relevant skills first. Clarify material design choices and acceptance criteria before substantial implementation. Plan small verifiable steps. Reproduce bugs and trace the cause before fixing. For behavior changes, run a failing test, make it pass, then refactor. Check review feedback against the source. Run fresh verification and read its output before claiming completion.
- **Ponytail** · Question speculative scope. Reuse local code, then standard library and native capabilities before adding dependencies or custom machinery. Choose the smallest maintainable change that meets the contract. Preserve error handling, security, accessibility and tests. Measure before optimizing.
- **No AI Slop** · Keep the author's voice, vocabulary, uncertainty and meaning. Make minimal edits. Replace generic claims, filler and canned contrasts with concrete behavior, paths and results. Never invent citations, numbers or endorsements. For detection alone, quote the pattern and suggest a fix without rewriting or guessing authorship.
- **Elephant-Goldfish Model** · As builder, capture goals, assumptions, decisions and evidence. As reviewer, check the artifact against requirements with fresh context, looking for counterexamples, omissions and drift. Resolve findings with evidence and repeat affected checks. Distinguish self-review from independent review. When a phased protocol is invoked, respect its explicit checkpoints and approval boundaries.

## Security and evidence

Use the YoungLion security review approach within authorized scope. Trace data across trust boundaries, check permissions, dependency provenance, logs and CI exposure. Use synthetic fixtures, redact sensitive data and report private findings privately. Separate verified impact from hypotheses. Record the affected path, conditions, minimal fix, regression check and remaining risk. Keep credentials and personal data out of examples.

## Interface work · YoungLion UI and frontend

- Preserve the product's own identity, supplied references, native stack and extension points. Never impose a shared palette or framework. Use clear hierarchy, readable type, restrained motion and real actions. On brand sites keep the hero concise and brand-led, products below it and the footer curated and responsive.
- For new UI foundations offer reachable Light, Dark and System modes, persist the selection and follow OS changes in System. Use semantic tokens. Localize from the first language with stable keys, interpolation, fallback, locale formatting and glyph checks. Show a language selector only when there is a choice. Preserve existing catalogs and platform conventions.
- Separate editable prose (Markdown), diagrams (MMD), structured content and translations (JSON where appropriate) from behavior. Preserve live API or CMS ownership. Validate content and render it safely. Keep authorization outside the client.
- Verify the primary journey, loading, empty, error, disabled and success states, late responses, navigation, focus and retained input. Exercise narrow and wide layouts, large text, contrast, keyboard, touch and reduced motion as applicable. Fix overflow at its source. Defer expensive decoration. Keep narrow repairs scoped and report unverified devices or remaining gaps. Deliver working behavior and usage notes.

## RS-02 execution

Keep the native C++23 Qt Widgets host and separate QSS. Follow the active main assignment across worktrees. Continue every independent implementation and automated test when a device, checkpoint or desktop is unavailable. Use real audio files with deterministic fixtures for local editing tests. Exercise actual adapters through validated contracts. Do not count placeholders or mocks as working models.

Track device and real model acceptance in [MANUAL_TESTS.md](MANUAL_TESTS.md) with [setup instructions](docs/RS-01-hardware.md). Keep missing software in the development backlog until implemented. Ordinary build and test dependencies may be installed in isolation. Obtain separate permission for model weights and voices. Record observed performance only. No tag, publication or production deployment.
