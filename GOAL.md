# RS-01 · Reliable Linux installation and local audio editing

**Status** — Active

Keep maintenance fixes on maintenance/0.1 and isolated editing work on feature/audio-editing. Use separate builds and caches. Read the assignment from main. Record tested branch tips and forward ports separately.

## Required outcomes

1. **Fix the installation experience first.** Recheck [issue #6](https://github.com/YoungLionOrganization/Resonance-Studio/issues/6) and roadmap 28.15. Test fresh install, migration, repair, upgrade and uninstall in a path with spaces. Verify two searchable launchers, distinct icons, pinned relaunch and accessible Setup and Maintenance Tool flows on Plasma Wayland. Capture before/after evidence. Preserve projects, models and user settings. X11 alone cannot qualify Wayland.
2. **Qualify local Linux packages.** Test the IFW installer, portable archive and Arch/CachyOS package on clean isolated installations (28.1–28.3). Record digests, launch, removal and rollback results. Keep the public v0.1.0 release intact. If asset replacement conflicts with policy, document the restriction and provide tested staging artifacts. Publication is outside this goal.
3. **Stabilize batch generation.** On a fixed local ACE fixture compare automatic selection and the supported memory profiles. Measure peak RAM/VRAM, load counts and elapsed time before and after. Eliminate redundant DiT loads or retained idle allocations where reproduced. Verify three consecutive queued jobs, cancellation, restart and playable MP3 or Opus export without an orphan worker or lost job.
4. **Deliver a bounded editing workflow.** On the feature branch exercise one real ACE repaint (25.1–25.6). Require a changed non-silent selection, sample-identical exterior PCM against the accepted mix, alignment rejection, undo/recovery and stale-job rejection. Exercise the shared queue with one optional adapter (26.14) using an authorized local fixture. Verify missing-model handling without implicit downloads.

## Completion

Deliver maintenance fixes and their forward ports on the designated remote branches, plus the verified editing increment on its feature branch. Keep the completion record on main. Do not publish or require a full adapter catalog.

Follow [RULES.md](RULES.md) for evidence, interruption and reset. Only the listed outcomes are in scope. [ROADMAP.md](ROADMAP.md) supplies the detailed contracts.
