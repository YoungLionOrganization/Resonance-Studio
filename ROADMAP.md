# YoungLion Resonance Studio — Granular Delivery Roadmap

Audit baseline: `71c5c2ed7e66c9652c5df3503b5eb391f0b103d858eeb8c994e393c61c4fa182` (2026-12-13). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). v0.1.0 is public. Keep maintenance isolated from feature work. This is not a release authorization.

## Rules for agents and maintainers

- Read [the shared architecture preamble](ARCHITECTURE.md#L1-L48) once, then the smallest linked leaf, relevant ancestors, dependencies and source/tests from the same revision. Parent links cover only parent text, not descendants.
- Permanent hierarchical IDs: add children without renumbering. `[x]` only means the narrow documented/configuration or historical evidence stated in the leaf; it never proves the latest revision passes runtime/device/release checks. `[ ]` means pending, unverified or planned, not necessarily absent code.
- Before completing an implementation leaf record exact revision, source paths, fixture/test, environment, command and observed result. Include ACE/checkpoint, Python/torch, device, artifact digest where relevant. Reopen contradicted items; parent checked only if all children checked.
- After architecture edits run `python3 scripts/sync_roadmap_refs.py` and `python3 scripts/sync_roadmap_refs.py --check`. Never guess stale ranges; select stable ID and regenerate.
- No open issues returned by GitHub search and list at baseline. Use the runtime ledger and release readiness as backlog sources. Link future issues to existing briefs or new children; do not create/close issues solely for documentation.
- Preserve existing runtime ledger and specialized docs. No automatic publication, altered quality, weakened admission or new feature scope on maintenance. Use English Atomic & Incremental Conventional Commits.

## Proposed delivery order

| Gate | Briefs | Exit condition |
| --- | --- | --- |
| Patch qualification | 1–4, 8–10, 12, 14, 16–20, 22 | Exact candidate builds, compatible public ACE inference, clean setup/model acquisition and safety gates; signing and explicit owner approval |
| Resource and numerical qualification | 2, 4–7, 16–17 | Controlled parity and memory evidence; 260 s SFT fallback, codec, GPU cache, direct GPU lazy, CPU and warm worker |
| Native user experience | 11–15 | Actual desktop/CLI/MCP tests and durable state; features stay on the editor branch |
| Later architecture | 21, 23, 24 and deferred P2 leaves | Owner-approved design after release qualification; optional Local Link publisher, published metadata/artwork/lyrics and interoperability; no promised dates |

Dependencies: 1/9 before new inference mechanisms; 2/4 before 5–7; 8 before load; 10/12 before automation generation; 14 before 15; 3/17/18 before 19; 16/20/22 throughout; 12/13/14/15/20/22.6 before 23; 10/11/12/13/16/20/22.6 before 24, mandatory demand-only history lifetime 24.9 from the first metadata increment, and 23 interoperability gates before 24.7; explicit feature authorization required. Preserve all historical evidence and do not substitute historical local ACE pin for current hosted pin.

## Verification plan

### 1. Process boundary and backend independence (P0)

- [ ] 1.0 Process boundary and backend independence — [Architecture L49–L53](ARCHITECTURE.md#L49-L53)
  - [ ] 1.1 Compare desktop and standalone worker — [Architecture L55–L57](ARCHITECTURE.md#L55-L57)
    - [x] 1.1.1 Exercise both transports with a controlled ACE fixture — [Architecture L59–L61](ARCHITECTURE.md#L59-L61)
    - [ ] 1.1.2 Repeat with pinned ACE weights on a qualified device — [Architecture L63–L65](ARCHITECTURE.md#L63-L65)
  - [x] 1.2 Interrupt a worker without silent substitution — [Architecture L67–L69](ARCHITECTURE.md#L67-L69)
  - [x] 1.3 Document native build and private transport — baseline: CMakeLists.txt; docs/architecture.md — [Architecture L71–L75](ARCHITECTURE.md#L71-L75)
  - [x] 1.4 Negotiate worker protocol version — [Architecture L77–L79](ARCHITECTURE.md#L77-L79)
  - [x] 1.5 Bound frames, streams and errors — [Architecture L81–L83](ARCHITECTURE.md#L81-L83)
    - [x] 1.5.1 Bound Python worker protocol frames — [source test evidence](docs/runtime-priorities.md#worker-frame-recovery) — [Architecture L85–L87](ARCHITECTURE.md#L85-L87)
    - [x] 1.5.2 Bound native reads and diagnostics — [Qt subprocess evidence](docs/runtime-priorities.md#native-worker-streams) — [Architecture L89–L91](ARCHITECTURE.md#L89-L91)
  - [x] 1.6 Separate request identity and worker generation — [worker and queue evidence](docs/runtime-priorities.md#request-and-process-identity) — [Architecture L93–L95](ARCHITECTURE.md#L93-L95)
  - [x] 1.7 Maintain relocatable and Unicode paths — [three-platform evidence](docs/runtime-priorities.md#relocatable-worker-and-interpreter-paths) — [Architecture L97–L99](ARCHITECTURE.md#L97-L99)
  - [x] 1.8 Refine backend-independent controller — [controller and worker evidence](docs/runtime-priorities.md#qt-core-generation-controller) — [Architecture L101–L103](ARCHITECTURE.md#L101-L103)

### 2. Memory admission and scheduling (P0)

- [ ] 2.0 Memory admission and scheduling — [Architecture L105–L109](ARCHITECTURE.md#L105-L109)
  - [ ] 2.1 Record native-cache reference run — [Architecture L111–L113](ARCHITECTURE.md#L111-L113)
  - [ ] 2.2 Qualify 260-second SFT KV fallback — [Architecture L115–L117](ARCHITECTURE.md#L115-L117)
  - [ ] 2.3 Separate placement from lifetime policy — [Architecture L119–L121](ARCHITECTURE.md#L119-L121)
  - [ ] 2.4 Unify diagnosis, cold execution and retry — [Architecture L123–L125](ARCHITECTURE.md#L123-L125)
  - [ ] 2.5 Compute per-stage resource budgets — [Architecture L127–L129](ARCHITECTURE.md#L127-L129)
  - [ ] 2.6 Preserve host/desktop reserves — [Architecture L131–L133](ARCHITECTURE.md#L131-L133)
  - [ ] 2.7 Make automatic strategy explainable — [Architecture L135–L137](ARCHITECTURE.md#L135-L137)
  - [ ] 2.8 Evaluate measured adaptive planner — [Architecture L139–L141](ARCHITECTURE.md#L139-L141)
  - [ ] 2.9 Qualify CPU execution and thread budgets — [Architecture L143–L145](ARCHITECTURE.md#L143-L145)
  - [ ] 2.10 Consolidate legacy modes only after approval — [Architecture L147–L149](ARCHITECTURE.md#L147-L149)

### 3. Managed installation and runtime setup (P0)

- [ ] 3.0 Managed installation and runtime setup — [Architecture L151–L155](ARCHITECTURE.md#L151-L155)
  - [ ] 3.1 Measure installer and clean no-Python setup — [Architecture L157–L159](ARCHITECTURE.md#L157-L159)
  - [ ] 3.2 Verify removal, reinstall, upgrade and purge — [Architecture L161–L163](ARCHITECTURE.md#L161-L163)
  - [x] 3.3 Document thin versus offline packaging — baseline: docs/distribution.md; CMakeLists.txt — [Architecture L165–L169](ARCHITECTURE.md#L165-L169)
  - [ ] 3.4 Discover and reuse compatible interpreters — [Architecture L171–L173](ARCHITECTURE.md#L171-L173)
  - [ ] 3.5 Verify ACE Python range separately from ABI3 — [Architecture L175–L177](ARCHITECTURE.md#L175-L177)
  - [ ] 3.6 Create isolated dependency overlays — [Architecture L179–L181](ARCHITECTURE.md#L179-L181)
  - [ ] 3.7 Qualify CPU/CUDA recommendations — [Architecture L183–L185](ARCHITECTURE.md#L183-L185)
  - [ ] 3.8 Maintain pinned bootstrap and wheel locks — [Architecture L187–L189](ARCHITECTURE.md#L187-L189)
  - [ ] 3.9 Handle offline and unavailable dependencies — [Architecture L191–L193](ARCHITECTURE.md#L191-L193)
  - [ ] 3.10 Own setup process trees — [Architecture L195–L197](ARCHITECTURE.md#L195-L197)
  - [ ] 3.11 Qualify native installer deployment — [Architecture L199–L201](ARCHITECTURE.md#L199-L201)

### 4. Component lifecycle and resource ownership (P0)

- [ ] 4.0 Component lifecycle and resource ownership — [Architecture L203–L207](ARCHITECTURE.md#L203-L207)
  - [x] 4.1 Document four lifecycle strategies — baseline: README.md; docs/runtime-priorities.md — [Architecture L209–L213](ARCHITECTURE.md#L209-L213)
  - [ ] 4.2 Validate Offloading — [Architecture L215–L217](ARCHITECTURE.md#L215-L217)
  - [ ] 4.3 Validate Unloading — [Architecture L219–L221](ARCHITECTURE.md#L219-L221)
  - [ ] 4.4 Validate Lazy Loading — [Architecture L223–L225](ARCHITECTURE.md#L223-L225)
  - [ ] 4.5 Validate Unloading + Lazy — [Architecture L227–L229](ARCHITECTURE.md#L227-L229)
  - [ ] 4.6 Qualify automatic lifecycle choice — [Architecture L231–L233](ARCHITECTURE.md#L231-L233)
  - [ ] 4.7 Define resource ownership state machine — [Architecture L235–L237](ARCHITECTURE.md#L235-L237)
  - [ ] 4.8 Bound component keep-alive — [Architecture L239–L241](ARCHITECTURE.md#L239-L241)
  - [ ] 4.9 Test cancellation and cleanup under errors — [Architecture L243–L245](ARCHITECTURE.md#L243-L245)

### 5. DiT loading, checkpoint backing and streaming (P0)

- [ ] 5.0 DiT loading, checkpoint backing and streaming — [Architecture L247–L251](ARCHITECTURE.md#L247-L251)
  - [ ] 5.1 Qualify native DiT reference — [Architecture L253–L255](ARCHITECTURE.md#L253-L255)
  - [ ] 5.2 Verify complete decoder traversal — [Architecture L257–L259](ARCHITECTURE.md#L257-L259)
  - [ ] 5.3 Validate checkpoint-backed rebinding — [Architecture L261–L263](ARCHITECTURE.md#L261-L263)
  - [ ] 5.4 Reduce initial DiT materialization — [Architecture L265–L267](ARCHITECTURE.md#L265-L267)
  - [ ] 5.5 Qualify adaptive group streaming — [Architecture L269–L271](ARCHITECTURE.md#L269-L271)
  - [ ] 5.6 Validate GPU layer cache — [Architecture L273–L275](ARCHITECTURE.md#L273-L275)
  - [ ] 5.7 Measure allocator reclaim — [Architecture L277–L279](ARCHITECTURE.md#L277-L279)
  - [ ] 5.8 Preserve directional transfer accounting — [Architecture L281–L283](ARCHITECTURE.md#L281-L283)
  - [ ] 5.9 Evaluate async prefetch after profiling — [Architecture L285–L287](ARCHITECTURE.md#L285-L287)

### 6. Language model and KV-cache architecture (P0)

- [ ] 6.0 Language model and KV-cache architecture — [Architecture L289–L293](ARCHITECTURE.md#L289-L293)
  - [ ] 6.1 Qualify installed LM families — [Architecture L295–L297](ARCHITECTURE.md#L295-L297)
  - [ ] 6.2 Compare BF16 host and direct GPU loading — [Architecture L299–L301](ARCHITECTURE.md#L299-L301)
  - [ ] 6.3 Implement/qualify direct GPU lazy loading — [Architecture L303–L305](ARCHITECTURE.md#L303-L305)
  - [ ] 6.4 Validate native LM cache admission — [Architecture L307–L309](ARCHITECTURE.md#L307-L309)
  - [ ] 6.5 Verify scoped KV offload fallback — [Architecture L311–L313](ARCHITECTURE.md#L311-L313)
  - [ ] 6.6 Qualify long SFT request at physical boundary — [Architecture L315–L317](ARCHITECTURE.md#L315-L317)
  - [ ] 6.7 Separate LM sampling and DiT guidance — [Architecture L319–L321](ARCHITECTURE.md#L319-L321)
  - [ ] 6.8 Release LM before heavy DiT where required — [Architecture L323–L325](ARCHITECTURE.md#L323-L325)

### 7. Audio codec, quantizer, detokenizer and VAE (P0)

- [ ] 7.0 Audio codec, quantizer, detokenizer and VAE — [Architecture L327–L331](ARCHITECTURE.md#L327-L331)
  - [x] 7.1 Record historical selective codec parity — baseline: docs/runtime-priorities.md (2026-12-09 physical codec qualification) — [Architecture L333–L337](ARCHITECTURE.md#L333-L337)
  - [ ] 7.2 Separate Quantizer and Detokenizer ownership — [Architecture L339–L341](ARCHITECTURE.md#L339-L341)
  - [ ] 7.3 Qualify split versus native exact parity — [Architecture L343–L345](ARCHITECTURE.md#L343-L345)
  - [ ] 7.4 Verify one full DiT materialization — [Architecture L347–L349](ARCHITECTURE.md#L347-L349)
  - [ ] 7.5 Validate batch-local latent cache — [Architecture L351–L353](ARCHITECTURE.md#L351-L353)
  - [ ] 7.6 Expand codec qualification cautiously — [Architecture L355–L357](ARCHITECTURE.md#L355-L357)
  - [ ] 7.7 Validate VAE chunking and output assembly — [Architecture L359–L361](ARCHITECTURE.md#L359-L361)
  - [ ] 7.8 Benchmark codec/default decisions — [Architecture L363–L365](ARCHITECTURE.md#L363-L365)

### 8. Model catalog, identity and checkpoint acquisition (P0)

- [ ] 8.0 Model catalog, identity and checkpoint acquisition — [Architecture L367–L371](ARCHITECTURE.md#L367-L371)
  - [x] 8.1 Document model families and supported catalog IDs — baseline: src/model_catalog.cpp — [Architecture L373–L377](ARCHITECTURE.md#L373-L377)
  - [ ] 8.2 Validate safetensors metadata and shard maps — [Architecture L379–L381](ARCHITECTURE.md#L379-L381)
  - [ ] 8.3 Bind model identity to immutable revision — [Architecture L383–L385](ARCHITECTURE.md#L383-L385)
  - [ ] 8.4 Qualify official Hugging Face acquisition — [Architecture L387–L389](ARCHITECTURE.md#L387-L389)
  - [ ] 8.5 Bound download and disk use — [Architecture L391–L393](ARCHITECTURE.md#L391-L393)
  - [ ] 8.6 Qualify progress and resume accounting — [Architecture L395–L397](ARCHITECTURE.md#L395-L397)
  - [ ] 8.7 Validate journaled ACE source migration — [Architecture L399–L401](ARCHITECTURE.md#L399-L401)
  - [ ] 8.8 Evaluate multi-interface downloads — [Architecture L403–L405](ARCHITECTURE.md#L403-L405)
  - [ ] 8.9 Provide model management UX — [Architecture L407–L409](ARCHITECTURE.md#L407-L409)
  - [ ] 8.10 Qualify auxiliary assets — [Architecture L411–L413](ARCHITECTURE.md#L411-L413)

### 9. ACE adapter and numerical compatibility (P0)

- [ ] 9.0 ACE adapter and numerical compatibility — [Architecture L415–L419](ARCHITECTURE.md#L415-L419)
  - [ ] 9.1 Pin and qualify public ACE revision — [Architecture L421–L423](ARCHITECTURE.md#L421-L423)
  - [ ] 9.2 Reject mixed checkout imports — [Architecture L425–L427](ARCHITECTURE.md#L425-L427)
  - [ ] 9.3 Version private hook compatibility — [Architecture L429–L431](ARCHITECTURE.md#L429-L431)
  - [ ] 9.4 Keep quality/precision explicit — [Architecture L433–L435](ARCHITECTURE.md#L433-L435)
  - [ ] 9.5 Validate task-specific model capabilities — [Architecture L437–L439](ARCHITECTURE.md#L437-L439)
  - [ ] 9.6 Normalize result validation — [Architecture L441–L443](ARCHITECTURE.md#L441-L443)
  - [ ] 9.7 Design future native inference assessment — [Architecture L445–L447](ARCHITECTURE.md#L445-L447)

### 10. Music generation tasks and parameter contract (P0)

- [ ] 10.0 Music generation tasks and parameter contract — [Architecture L449–L453](ARCHITECTURE.md#L449-L453)
  - [x] 10.1 Document schema-driven task surface — baseline: resources/parameters.json — [Architecture L455–L459](ARCHITECTURE.md#L455-L459)
  - [ ] 10.2 Qualify text-to-music manual and idea modes — [Architecture L461–L463](ARCHITECTURE.md#L461-L463)
  - [ ] 10.3 Qualify cover and reference audio — [Architecture L465–L467](ARCHITECTURE.md#L465-L467)
  - [ ] 10.4 Qualify repaint interval — [Architecture L469–L471](ARCHITECTURE.md#L469-L471)
  - [ ] 10.5 Qualify lego/extract/complete tasks — [Architecture L473–L475](ARCHITECTURE.md#L473-L475)
  - [ ] 10.6 Validate DiT controls and CFG states — [Architecture L477–L479](ARCHITECTURE.md#L477-L479)
  - [ ] 10.7 Validate LM controls — [Architecture L481–L483](ARCHITECTURE.md#L481-L483)
  - [ ] 10.8 Validate duration, batch, seed and audio format — [Architecture L485–L487](ARCHITECTURE.md#L485-L487)
  - [ ] 10.9 Reconcile frontend and backend validation — [Architecture L489–L491](ARCHITECTURE.md#L489-L491)
  - [ ] 10.10 Add presets/project templates on the feature branch — [Architecture L493–L495](ARCHITECTURE.md#L493-L495)

### 11. Workspace, themes and localization (P1)

- [ ] 11.0 Workspace, themes and localization — [Architecture L497–L501](ARCHITECTURE.md#L497-L501)
  - [x] 11.1 Document current UI stack and themes — baseline: README.md; CMakeLists.txt — [Architecture L503–L507](ARCHITECTURE.md#L503-L507)
  - [ ] 11.2 Audit dock/menu/toolbar layout — [Architecture L509–L511](ARCHITECTURE.md#L509-L511)
  - [ ] 11.3 Verify QSS control states — [Architecture L513–L515](ARCHITECTURE.md#L513-L515)
  - [ ] 11.4 Qualify real KDE Wayland popup behavior — [Architecture L517–L519](ARCHITECTURE.md#L517-L519)
  - [ ] 11.5 Improve settings organization and compatibility — [Architecture L521–L523](ARCHITECTURE.md#L521-L523)
  - [ ] 11.6 Verify Light/Dark/System transitions — [Architecture L525–L527](ARCHITECTURE.md#L525-L527)
  - [ ] 11.7 Ensure complete localization — [Architecture L529–L531](ARCHITECTURE.md#L529-L531)
  - [ ] 11.8 Check accessibility and responsive layout — [Architecture L533–L535](ARCHITECTURE.md#L533-L535)
  - [ ] 11.9 Improve diagnostics and progress UX — [Architecture L537–L539](ARCHITECTURE.md#L537-L539)

### 12. Queue, projects and durable job state (P0)

- [ ] 12.0 Queue, projects and durable job state — [Architecture L541–L545](ARCHITECTURE.md#L541-L545)
  - [ ] 12.1 Validate immutable job snapshots — [Architecture L547–L549](ARCHITECTURE.md#L547-L549)
  - [ ] 12.2 Enforce job state transitions — [Architecture L551–L553](ARCHITECTURE.md#L551-L553)
  - [ ] 12.3 Persist durable job state — [Architecture L555–L557](ARCHITECTURE.md#L555-L557)
  - [ ] 12.4 Preserve project and draft state — [Architecture L559–L561](ARCHITECTURE.md#L559-L561)
  - [ ] 12.5 Bound queue/history resources — [Architecture L563–L565](ARCHITECTURE.md#L563-L565)
  - [ ] 12.6 Handle retry and idempotency — [Architecture L567–L569](ARCHITECTURE.md#L567-L569)
  - [ ] 12.7 Qualify warm worker and repeated generation — [Architecture L571–L573](ARCHITECTURE.md#L571-L573)
  - [ ] 12.8 Ensure cancellation and partial output safety — [Architecture L575–L577](ARCHITECTURE.md#L575-L577)

### 13. Audio library, playback and export (P1)

- [ ] 13.0 Audio library, playback and export — [Architecture L579–L583](ARCHITECTURE.md#L579-L583)
  - [ ] 13.1 Validate library identity and metadata — [Architecture L585–L587](ARCHITECTURE.md#L585-L587)
  - [ ] 13.2 Bound large-library scanning and filtering — [Architecture L589–L591](ARCHITECTURE.md#L589-L591)
  - [ ] 13.3 Qualify playback and output-device switching — [Architecture L593–L595](ARCHITECTURE.md#L593-L595)
  - [ ] 13.4 Validate audio file formats — [Architecture L597–L599](ARCHITECTURE.md#L597-L599)
  - [ ] 13.5 Provide safe export and naming — [Architecture L601–L603](ARCHITECTURE.md#L601-L603)
  - [ ] 13.6 Improve waveform and editing later — [Architecture L605–L607](ARCHITECTURE.md#L605-L607)
  - [ ] 13.7 Integrate YoungLion Music Player later — [Architecture L609–L611](ARCHITECTURE.md#L609-L611)

### 14. Local automation API and CLI (P0)

- [ ] 14.0 Local automation API and CLI — [Architecture L613–L617](ARCHITECTURE.md#L613-L617)
  - [x] 14.1 Document v1 protocol and permissions — baseline: docs/local-api.md — [Architecture L619–L623](ARCHITECTURE.md#L619-L623)
  - [ ] 14.2 Qualify endpoint access across OSes — [Architecture L625–L627](ARCHITECTURE.md#L625-L627)
  - [ ] 14.3 Validate bounded request and response framing — [Architecture L629–L631](ARCHITECTURE.md#L629-L631)
  - [ ] 14.4 Qualify read-only and generation scopes — [Architecture L633–L635](ARCHITECTURE.md#L633-L635)
  - [ ] 14.5 Qualify control and result permissions — [Architecture L637–L639](ARCHITECTURE.md#L637-L639)
  - [ ] 14.6 Verify simultaneous GUI/CLI ownership — [Architecture L641–L643](ARCHITECTURE.md#L641-L643)
  - [ ] 14.7 Validate CLI wait/watch and exit codes — [Architecture L645–L647](ARCHITECTURE.md#L645-L647)
  - [ ] 14.8 Harden paths, limits and idempotency — [Architecture L649–L651](ARCHITECTURE.md#L649-L651)
  - [ ] 14.9 Document language bindings and examples — [Architecture L653–L655](ARCHITECTURE.md#L653-L655)

### 15. MCP and explicit headless operation (P1)

- [ ] 15.0 MCP and explicit headless operation — [Architecture L657–L661](ARCHITECTURE.md#L657-L661)
  - [x] 15.1 Document MCP and headless entrypoints — baseline: README.md; docs/local-api.md — [Architecture L663–L667](ARCHITECTURE.md#L663-L667)
  - [ ] 15.2 Qualify MCP initialize and tool schemas — [Architecture L669–L671](ARCHITECTURE.md#L669-L671)
  - [ ] 15.3 Verify permissions propagate through MCP — [Architecture L673–L675](ARCHITECTURE.md#L673-L675)
  - [ ] 15.4 Test headless lifecycle — [Architecture L677–L679](ARCHITECTURE.md#L677-L679)
  - [ ] 15.5 Requalify real GUI/CLI/MCP generation — [Architecture L681–L683](ARCHITECTURE.md#L681-L683)
  - [ ] 15.6 Qualify host interoperability — [Architecture L685–L687](ARCHITECTURE.md#L685-L687)
  - [ ] 15.7 Consider subscriptions only after need — [Architecture L689–L691](ARCHITECTURE.md#L689-L691)

### 16. Performance measurement and evidence ledger (P0)

- [ ] 16.0 Performance measurement and evidence ledger — [Architecture L693–L697](ARCHITECTURE.md#L693-L697)
  - [x] 16.1 Record historical device suite — baseline: docs/runtime-priorities.md (2026-12-10 full device regression) — [Architecture L699–L703](ARCHITECTURE.md#L699-L703)
  - [ ] 16.2 Build controlled benchmark matrix — [Architecture L705–L707](ARCHITECTURE.md#L705-L707)
  - [ ] 16.3 Measure repeat distributions — [Architecture L709–L711](ARCHITECTURE.md#L709-L711)
  - [ ] 16.4 Measure host resource cost — [Architecture L713–L715](ARCHITECTURE.md#L713-L715)
  - [ ] 16.5 Measure device and transfer cost — [Architecture L717–L719](ARCHITECTURE.md#L717-L719)
  - [ ] 16.6 Measure CPU, I/O and stage attribution — [Architecture L721–L723](ARCHITECTURE.md#L721-L723)
  - [ ] 16.7 Measure desktop responsiveness — [Architecture L725–L727](ARCHITECTURE.md#L725-L727)
  - [ ] 16.8 Qualify audio quality independently — [Architecture L729–L731](ARCHITECTURE.md#L729-L731)
  - [ ] 16.9 Record and redact diagnostic bundles — [Architecture L733–L735](ARCHITECTURE.md#L733-L735)
  - [ ] 16.10 Turn evidence into policy only with review — [Architecture L737–L739](ARCHITECTURE.md#L737-L739)

### 17. Cross-platform acceleration and portability (P0)

- [ ] 17.0 Cross-platform acceleration and portability — [Architecture L741–L745](ARCHITECTURE.md#L741-L745)
  - [x] 17.1 Record current native CI baseline — baseline: https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49031753365 — [Architecture L747–L751](ARCHITECTURE.md#L747-L751)
  - [ ] 17.2 Qualify Linux physical CUDA — [Architecture L753–L755](ARCHITECTURE.md#L753-L755)
  - [ ] 17.3 Qualify Windows physical CUDA — [Architecture L757–L759](ARCHITECTURE.md#L757-L759)
  - [ ] 17.4 Qualify macOS CPU and MPS — [Architecture L761–L763](ARCHITECTURE.md#L761-L763)
  - [ ] 17.5 Qualify portable CPU route — [Architecture L765–L767](ARCHITECTURE.md#L765-L767)
  - [ ] 17.6 Evaluate AMD ROCm — [Architecture L769–L771](ARCHITECTURE.md#L769-L771)
  - [ ] 17.7 Evaluate Intel XPU and other accelerators — [Architecture L773–L775](ARCHITECTURE.md#L773-L775)
  - [ ] 17.8 Test host-probe portability — [Architecture L777–L779](ARCHITECTURE.md#L777-L779)
  - [ ] 17.9 Evaluate additional architecture targets — [Architecture L781–L783](ARCHITECTURE.md#L781-L783)

### 18. Build, compiled payload and CI (P0)

- [ ] 18.0 Build, compiled payload and CI — [Architecture L785–L789](ARCHITECTURE.md#L785-L789)
  - [ ] 18.1 Verify exact revision checkout — [Architecture L791–L793](ARCHITECTURE.md#L791-L793)
  - [ ] 18.2 Qualify native build matrix — [Architecture L795–L797](ARCHITECTURE.md#L795-L797)
  - [ ] 18.3 Qualify source Python tests — [Architecture L799–L801](ARCHITECTURE.md#L799-L801)
  - [ ] 18.4 Qualify compiled first-party backend — [Architecture L803–L805](ARCHITECTURE.md#L803-L805)
  - [ ] 18.5 Verify source vs compiled inference parity — [Architecture L807–L809](ARCHITECTURE.md#L807-L809)
  - [ ] 18.6 Resolve hosted installer/candidate failures — [Architecture L811–L813](ARCHITECTURE.md#L811-L813)
  - [ ] 18.7 Pin and inventory build inputs — [Architecture L815–L817](ARCHITECTURE.md#L815-L817)
  - [ ] 18.8 Add static and regression gates — [Architecture L819–L821](ARCHITECTURE.md#L819-L821)
  - [ ] 18.9 Keep CI and publication independent — [Architecture L823–L825](ARCHITECTURE.md#L823-L825)

### 19. Release integrity, signing and distribution (P0)

- [ ] 19.0 Release integrity, signing and distribution — [Architecture L827–L831](ARCHITECTURE.md#L827-L831)
  - [x] 19.1 Record v0.1.0 release identity — docs/release-readiness.md — [Architecture L833–L837](ARCHITECTURE.md#L833-L837)
  - [ ] 19.2 Collect complete immutable candidate — [Architecture L839–L841](ARCHITECTURE.md#L839-L841)
  - [ ] 19.3 Verify independent signing — [Architecture L843–L845](ARCHITECTURE.md#L843-L845)
  - [ ] 19.4 Qualify platform signing and notarization — [Architecture L847–L849](ARCHITECTURE.md#L847-L849)
  - [ ] 19.5 Qualify signed IFW feed and freshness — [Architecture L851–L853](ARCHITECTURE.md#L851-L853)
  - [ ] 19.6 Test release preflight — [Architecture L855–L857](ARCHITECTURE.md#L855-L857)
  - [ ] 19.7 Qualify package-manager channels separately — [Architecture L859–L861](ARCHITECTURE.md#L859-L861)
  - [ ] 19.8 Keep sandboxed formats deferred — [Architecture L863–L865](ARCHITECTURE.md#L863-L865)
  - [ ] 19.9 Optimize shared package storage — [Architecture L867–L869](ARCHITECTURE.md#L867-L869)
  - [ ] 19.10 Audit license and SBOM — [Architecture L871–L873](ARCHITECTURE.md#L871-L873)
  - [ ] 19.11 Require explicit publication authorization — [Architecture L875–L877](ARCHITECTURE.md#L875-L877)

### 20. Security, privacy and recovery (P0)

- [ ] 20.0 Security, privacy and recovery — [Architecture L879–L883](ARCHITECTURE.md#L879-L883)
  - [ ] 20.1 Threat-model external Python and ACE source — [Architecture L885–L887](ARCHITECTURE.md#L885-L887)
  - [ ] 20.2 Constrain file and subprocess ownership — [Architecture L889–L891](ARCHITECTURE.md#L889-L891)
  - [ ] 20.3 Validate untrusted model and media metadata — [Architecture L893–L895](ARCHITECTURE.md#L893-L895)
  - [ ] 20.4 Protect local automation endpoints — [Architecture L897–L899](ARCHITECTURE.md#L897-L899)
  - [ ] 20.5 Keep credentials and diagnostics private — [Architecture L901–L903](ARCHITECTURE.md#L901-L903)
  - [ ] 20.6 Fault-inject recovery boundaries — [Architecture L905–L907](ARCHITECTURE.md#L905-L907)
  - [ ] 20.7 Review dependency and update risks — [Architecture L909–L911](ARCHITECTURE.md#L909-L911)

### 21. Post-release product and engine roadmap (P2)

- [ ] 21.0 Post-release product and engine roadmap — [Architecture L913–L917](ARCHITECTURE.md#L913-L917)
  - [ ] 21.1 Define v0.1.x stability backlog — [Architecture L919–L921](ARCHITECTURE.md#L919-L921)
  - [ ] 21.2 Define future v0.2 scope — [Architecture L923–L925](ARCHITECTURE.md#L923-L925)
  - [ ] 21.3 Evaluate BF16/FP8/INT8/INT4 — [Architecture L927–L929](ARCHITECTURE.md#L927-L929)
  - [ ] 21.4 Evaluate native inference and alternative adapters — [Architecture L931–L933](ARCHITECTURE.md#L931-L933)
  - [ ] 21.5 Evaluate process isolation and bounded parallel work — [Architecture L935–L937](ARCHITECTURE.md#L935-L937)
  - [ ] 21.6 Evaluate advanced music/audio workflows — [Architecture L939–L941](ARCHITECTURE.md#L939-L941)
  - [ ] 21.7 Keep optional ecosystem integration — [Architecture L943–L945](ARCHITECTURE.md#L943-L945)
  - [ ] 21.8 Define beta/1.0 quality gates — [Architecture L947–L949](ARCHITECTURE.md#L947-L949)

### 22. Verification, governance and agent workflow (P0)

- [ ] 22.0 Verification, governance and agent workflow — [Architecture L951–L955](ARCHITECTURE.md#L951-L955)
  - [x] 22.1 Preserve product and owner rules — baseline: AGENTS.md; README.md — [Architecture L957–L961](ARCHITECTURE.md#L957-L961)
  - [ ] 22.2 Maintain exact architecture references — [Architecture L963–L965](ARCHITECTURE.md#L963-L965)
  - [ ] 22.3 Reconcile open issue and ledger sources — [Architecture L967–L969](ARCHITECTURE.md#L967-L969)
  - [ ] 22.4 Separate historical and current evidence — [Architecture L971–L973](ARCHITECTURE.md#L971-L973)
  - [ ] 22.5 Maintain fixed validation output root — [Architecture L975–L977](ARCHITECTURE.md#L975-L977)
  - [ ] 22.6 Isolate release maintenance — [Architecture L979–L981](ARCHITECTURE.md#L979-L981)
  - [ ] 22.7 Maintain incremental commits and review — [Architecture L983–L985](ARCHITECTURE.md#L983-L985)
  - [ ] 22.8 End each development conversation with runtime priorities — [Architecture L987–L989](ARCHITECTURE.md#L987-L989)

### 23. YoungLion Local Link Studio publisher (P2)

- [ ] 23.0 YoungLion Local Link Studio publisher — [Architecture L991–L995](ARCHITECTURE.md#L991-L995)
  - [ ] 23.1 Preserve an isolated, opt-in Studio network boundary — [Architecture L997–L999](ARCHITECTURE.md#L997-L999)
  - [ ] 23.2 Export stable completed-audio collection identities — [Architecture L1001–L1003](ARCHITECTURE.md#L1001-L1003)
  - [ ] 23.3 Publish only successful atomic completion events — [Architecture L1005–L1007](ARCHITECTURE.md#L1005-L1007)
  - [ ] 23.4 Discover, pair and authorize compatible Music Players — [Architecture L1009–L1011](ARCHITECTURE.md#L1009-L1011)
  - [ ] 23.5 Serve one-time sends and linked read-only Studio collections — [Architecture L1013–L1015](ARCHITECTURE.md#L1013-L1015)
  - [ ] 23.6 Deliver media safely without competing with inference — [Architecture L1017–L1019](ARCHITECTURE.md#L1017-L1019)
  - [ ] 23.7 Provide native controls, consent and link status — [Architecture L1021–L1023](ARCHITECTURE.md#L1021-L1023)
  - [ ] 23.8 Verify Studio–Player compatibility and isolation — [Architecture L1025–L1027](ARCHITECTURE.md#L1025-L1027)

### 24. Published track metadata and lyrics (P2)

- [ ] 24.0 Published track metadata and lyrics — [Architecture L1029–L1033](ARCHITECTURE.md#L1029-L1033)
  - [ ] 24.1 Separate published song metadata from private generation state — [Architecture L1035–L1037](ARCHITECTURE.md#L1035-L1037)
  - [ ] 24.2 Preserve and expose user-selected song lyrics — [Architecture L1039–L1041](ARCHITECTURE.md#L1039-L1041)
  - [ ] 24.3 Manage artwork, musical metadata and optional external audio imports — [Architecture L1043–L1045](ARCHITECTURE.md#L1043-L1045)
  - [ ] 24.4 Publish atomic metadata revisions and compatible local handoff — [Architecture L1047–L1049](ARCHITECTURE.md#L1047-L1049)
  - [ ] 24.5 Keep Studio library and song details uncluttered — [Architecture L1051–L1053](ARCHITECTURE.md#L1051-L1053)
  - [ ] 24.6 Export audio with optional portable published metadata — [Architecture L1055–L1057](ARCHITECTURE.md#L1055-L1057)
  - [ ] 24.7 Include approved metadata assets in Local Link publication — [Architecture L1059–L1061](ARCHITECTURE.md#L1059-L1061)
  - [ ] 24.8 Qualify published metadata, inference isolation and interoperability — [Architecture L1063–L1065](ARCHITECTURE.md#L1063-L1065)
  - [ ] 24.9 Enforce demand-only published metadata and history unloading — [Architecture L1067–L1073](ARCHITECTURE.md#L1067-L1073)

## Issue coverage and evidence maintenance

GitHub returned zero open issues on 2026-12-13. Reconcile on each planning refresh; link new issue IDs to relevant leaves without renumbering. No issue mutation is implied.

Record new results in docs/runtime-priorities.md (measurements and open work), docs/release-readiness.md (exact release gates) and the relevant brief. Keep validation output under gpu-validation, with per-run subdirectories. Only evidence changes status.

- [ ] 25.0 Audio project and edit transactions — [Architecture L1075–L1079](ARCHITECTURE.md#L1075-L1079)
  - [ ] 25.1 Repaint a chorus — [Architecture L1081–L1083](ARCHITECTURE.md#L1081-L1083)
  - [ ] 25.2 Repaint an instrumental bridge — [Architecture L1085–L1087](ARCHITECTURE.md#L1085-L1087)
  - [ ] 25.3 Preserve PCM — [Architecture L1089–L1091](ARCHITECTURE.md#L1089-L1091)
  - [ ] 25.4 Reject bad alignment — [Architecture L1093–L1095](ARCHITECTURE.md#L1093-L1095)
  - [ ] 25.5 Decode lossy input once — [Architecture L1097–L1099](ARCHITECTURE.md#L1097-L1099)
  - [ ] 25.6 Recover transactions — [Architecture L1101–L1103](ARCHITECTURE.md#L1101-L1103)
  - [ ] 25.7 Edit named sections — [Architecture L1105–L1107](ARCHITECTURE.md#L1105-L1107)
  - [ ] 25.8 Mix real stems — [Architecture L1109–L1111](ARCHITECTURE.md#L1109-L1111)
  - [ ] 25.9 Navigate the timeline — [Architecture L1113–L1115](ARCHITECTURE.md#L1113-L1115)

- [ ] 26.0 Local model execution — [Architecture L1117–L1121](ARCHITECTURE.md#L1117-L1121)
  - [ ] 26.1 ACE-Step 1.5 Turbo — [Architecture L1123–L1125](ARCHITECTURE.md#L1123-L1125)
  - [ ] 26.2 ACE-Step 1.5 SFT — [Architecture L1127–L1129](ARCHITECTURE.md#L1127-L1129)
  - [ ] 26.3 ACE-Step 1.5 Base — [Architecture L1131–L1133](ARCHITECTURE.md#L1131-L1133)
  - [ ] 26.4 Demucs — [Architecture L1135–L1137](ARCHITECTURE.md#L1135-L1137)
  - [ ] 26.5 Whisper large-v3-turbo — [Architecture L1139–L1141](ARCHITECTURE.md#L1139-L1141)
  - [ ] 26.6 Qwen3-ASR 1.7B — [Architecture L1143–L1145](ARCHITECTURE.md#L1143-L1145)
  - [ ] 26.7 DeepFilterNet — [Architecture L1147–L1149](ARCHITECTURE.md#L1147-L1149)
  - [ ] 26.8 Stable Audio Open Small — [Architecture L1151–L1153](ARCHITECTURE.md#L1151-L1153)
  - [ ] 26.9 Stable Audio Open 1.0 — [Architecture L1155–L1157](ARCHITECTURE.md#L1155-L1157)
  - [ ] 26.10 Qwen3-TTS — [Architecture L1159–L1161](ARCHITECTURE.md#L1159-L1161)
  - [ ] 26.11 VoxCPM2 — [Architecture L1163–L1165](ARCHITECTURE.md#L1163-L1165)
  - [ ] 26.12 Azerbaijani Zenfira — [Architecture L1167–L1169](ARCHITECTURE.md#L1167-L1169)
  - [ ] 26.13 RVC — [Architecture L1171–L1173](ARCHITECTURE.md#L1171-L1173)
  - [ ] 26.14 Manage models and chained jobs — [Architecture L1175–L1177](ARCHITECTURE.md#L1175-L1177)

- [ ] 27.0 Creative operations — [Architecture L1179–L1181](ARCHITECTURE.md#L1179-L1181)
  - [ ] 27.1 Arrange around reference — [Architecture L1183–L1185](ARCHITECTURE.md#L1183-L1185)
  - [ ] 27.2 Map humming to instrument — [Architecture L1187–L1189](ARCHITECTURE.md#L1187-L1189)
  - [ ] 27.3 Add a layer — [Architecture L1191–L1193](ARCHITECTURE.md#L1191-L1193)
  - [ ] 27.4 Extend a song — [Architecture L1195–L1197](ARCHITECTURE.md#L1195-L1197)
  - [ ] 27.5 Change genre — [Architecture L1199–L1201](ARCHITECTURE.md#L1199-L1201)
  - [ ] 27.6 Resing selected lines — [Architecture L1203–L1205](ARCHITECTURE.md#L1203-L1205)
  - [ ] 27.7 Translate sung lyrics — [Architecture L1207–L1209](ARCHITECTURE.md#L1207-L1209)
  - [ ] 27.8 Replace backing — [Architecture L1211–L1213](ARCHITECTURE.md#L1211-L1213)

- [ ] 28.0 Maintenance and Linux delivery — [Architecture L1215–L1217](ARCHITECTURE.md#L1215-L1217)
  - [ ] 28.1 Qt IFW Linux x86_64 — [Architecture L1219–L1221](ARCHITECTURE.md#L1219-L1221)
  - [ ] 28.2 Portable tar.zst — [Architecture L1223–L1225](ARCHITECTURE.md#L1223-L1225)
  - [ ] 28.3 Arch and CachyOS signed Pacman — [Architecture L1227–L1229](ARCHITECTURE.md#L1227-L1229)
  - [ ] 28.4 AUR source — [Architecture L1231–L1233](ARCHITECTURE.md#L1231-L1233)
  - [ ] 28.5 AUR binary — [Architecture L1235–L1237](ARCHITECTURE.md#L1235-L1237)
  - [ ] 28.6 Debian and Ubuntu signed APT — [Architecture L1239–L1241](ARCHITECTURE.md#L1239-L1241)
  - [ ] 28.7 Fedora signed RPM — [Architecture L1243–L1245](ARCHITECTURE.md#L1243-L1245)
  - [ ] 28.8 COPR — [Architecture L1247–L1249](ARCHITECTURE.md#L1247-L1249)
  - [ ] 28.9 AppImage FUSE and extraction — [Architecture L1251–L1253](ARCHITECTURE.md#L1251-L1253)
  - [ ] 28.10 Flatpak portal runtime — [Architecture L1255–L1257](ARCHITECTURE.md#L1255-L1257)
  - [ ] 28.11 Flathub review — [Architecture L1259–L1261](ARCHITECTURE.md#L1259-L1261)
  - [ ] 28.12 Snap confined runtime — [Architecture L1263–L1265](ARCHITECTURE.md#L1263-L1265)
  - [ ] 28.13 Index stable release — [Architecture L1267–L1269](ARCHITECTURE.md#L1267-L1269)
  - [ ] 28.14 Qualify next patch — [Architecture L1271–L1273](ARCHITECTURE.md#L1271-L1273)
  - [ ] 28.15 Linux per-user launchers and IFW accessibility — [Architecture L1275–L1277](ARCHITECTURE.md#L1275-L1277)
- [ ] 29.0 RS-02 development and physical acceptance — [Architecture L1279–L1283](ARCHITECTURE.md#L1279-L1283)
  - [ ] 29.1 Placement and component ownership — [Architecture L1285–L1287](ARCHITECTURE.md#L1285-L1287)
    - [x] 29.1.1 Check cache identity and component admission — [Architecture L1289–L1291](ARCHITECTURE.md#L1289-L1291)
    - [ ] 29.1.2 Verify placement and recovery on both branches — [Architecture L1293–L1295](ARCHITECTURE.md#L1293-L1295)
    - [ ] 29.1.3 Qualify real component residency — [Architecture L1297–L1299](ARCHITECTURE.md#L1297-L1299)
  - [ ] 29.2 Non-destructive timeline — [Architecture L1301–L1303](ARCHITECTURE.md#L1301-L1303)
    - [x] 29.2.1 Check PCM editing, mixer and recovery — [Architecture L1305–L1307](ARCHITECTURE.md#L1305-L1307)
    - [ ] 29.2.2 Verify complete timeline interactions — [Architecture L1309–L1311](ARCHITECTURE.md#L1309-L1311)
    - [ ] 29.2.3 Audition edited recordings — [Architecture L1313–L1315](ARCHITECTURE.md#L1313-L1315)
  - [ ] 29.3 Shared adapter services — [Architecture L1317–L1319](ARCHITECTURE.md#L1317-L1319)
    - [x] 29.3.1 Check local adapter dispatch and installation — [Architecture L1321–L1323](ARCHITECTURE.md#L1321-L1323)
    - [ ] 29.3.2 Verify the nine adapter routes — [Architecture L1325–L1327](ARCHITECTURE.md#L1325-L1327)
    - [ ] 29.3.3 Qualify real checkpoint execution — [Architecture L1329–L1331](ARCHITECTURE.md#L1329-L1331)
  - [ ] 29.4 Durable local workflows — [Architecture L1333–L1335](ARCHITECTURE.md#L1333-L1335)
    - [x] 29.4.1 Check memory-aware scheduling and chaining — [Architecture L1337–L1339](ARCHITECTURE.md#L1337-L1339)
    - [ ] 29.4.2 Verify queue durability and local submission — [Architecture L1341–L1343](ARCHITECTURE.md#L1341-L1343)
    - [ ] 29.4.3 Exercise a live worker session — [Architecture L1345–L1347](ARCHITECTURE.md#L1345-L1347)
  - [ ] 29.5 Workspace controls — [Architecture L1349–L1351](ARCHITECTURE.md#L1349-L1351)
    - [x] 29.5.1 Check resource readings and workspace controls — [Architecture L1353–L1355](ARCHITECTURE.md#L1353-L1355)
    - [ ] 29.5.2 Verify all workspace states — [Architecture L1357–L1359](ARCHITECTURE.md#L1357-L1359)
    - [ ] 29.5.3 Qualify the desktop experience — [Architecture L1361–L1363](ARCHITECTURE.md#L1361-L1363)
  - [ ] 29.6 Export and player handoff — [Architecture L1365–L1367](ARCHITECTURE.md#L1365-L1367)
    - [x] 29.6.1 Check local encoding and player manifests — [Architecture L1369–L1371](ARCHITECTURE.md#L1369-L1371)
    - [ ] 29.6.2 Verify export round trips — [Architecture L1373–L1375](ARCHITECTURE.md#L1373-L1375)
    - [ ] 29.6.3 Listen through Music Player — [Architecture L1377–L1379](ARCHITECTURE.md#L1377-L1379)
