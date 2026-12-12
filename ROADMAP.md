# Resonance-Studio · roadmap

## Proposed delivery order

Use the linked checks to identify gaps first. If the current implementation already passes, record the evidence and skip the change. These proposals carry no release commitment.

1. Reproduce admission with pinned model and runtime versions. [Checks 1.1 and 1.2](ARCHITECTURE.md#L15-L27)
2. Measure physical 260 s offload parity and memory cost before additional scheduling work. [Checks 2.1 and 2.2](ARCHITECTURE.md#L29-L41)
3. Qualify clean installation and upgrade independently on Linux, Windows and macOS. [Checks 3.1 and 3.2](ARCHITECTURE.md#L43-L55)

## Verification plan

Baseline `d5aed8ebcc`. Read the [architecture preamble](ARCHITECTURE.md#system-boundary) and [agent rules](AGENTS.md). These proposed checks track evidence separately from feature delivery. Existing release plans and policies retain their priority.

Start with 1.1. Use its baseline for downstream comparisons. Within each group establish the normal case before the edge case. Record revision, environment, path, input and observed result beside each completed leaf. Keep partial work open and add child IDs without renumbering. Recheck parents after every change.

- [ ] 1.0 Process boundary — [contract](ARCHITECTURE.md#L15-L19)
  - [ ] 1.1 Compare one local job from the desktop and standalone worker using the same checkpoint. [Evidence criteria](ARCHITECTURE.md#L21-L23)
  - [ ] 1.2 Interrupt a worker and verify a visible failure without silent parameter substitution. [Evidence criteria](ARCHITECTURE.md#L25-L27)

- [ ] 2.0 Memory admission — [contract](ARCHITECTURE.md#L29-L33)
  - [ ] 2.1 Record a native-cache reference run with model revision, RSS, VRAM and audio results. [Evidence criteria](ARCHITECTURE.md#L35-L37)
  - [ ] 2.2 Qualify the 260 s fallback on supported hardware with parity and transfer metrics, retaining rejection for unsupported geometry. [Evidence criteria](ARCHITECTURE.md#L39-L41)

- [ ] 3.0 Managed installation — [contract](ARCHITECTURE.md#L43-L47)
  - [ ] 3.1 Measure native installer size and test setup on a clean host without Python. [Evidence criteria](ARCHITECTURE.md#L49-L51)
  - [ ] 3.2 Test removal, reinstall, upgrade and purge without losing unrelated user files. [Evidence criteria](ARCHITECTURE.md#L53-L55)
