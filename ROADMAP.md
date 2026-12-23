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
  - [ ] 12.2 Enforce job state transitions — [Architecture L551–L558](ARCHITECTURE.md#L551-L558)
  - [ ] 12.3 Persist durable job state — [Architecture L560–L566](ARCHITECTURE.md#L560-L566)
  - [ ] 12.4 Preserve project and draft state — [Architecture L568–L570](ARCHITECTURE.md#L568-L570)
  - [ ] 12.5 Bound queue/history resources — [Architecture L572–L574](ARCHITECTURE.md#L572-L574)
  - [ ] 12.6 Handle retry and idempotency — [Architecture L576–L578](ARCHITECTURE.md#L576-L578)
  - [ ] 12.7 Qualify warm worker and repeated generation — [Architecture L580–L582](ARCHITECTURE.md#L580-L582)
  - [ ] 12.8 Ensure cancellation and partial output safety — [Architecture L584–L586](ARCHITECTURE.md#L584-L586)

### 13. Audio library, playback and export (P1)

- [ ] 13.0 Audio library, playback and export — [Architecture L588–L592](ARCHITECTURE.md#L588-L592)
  - [ ] 13.1 Validate library identity and metadata — [Architecture L594–L596](ARCHITECTURE.md#L594-L596)
  - [ ] 13.2 Bound large-library scanning and filtering — [Architecture L598–L600](ARCHITECTURE.md#L598-L600)
  - [ ] 13.3 Qualify playback and output-device switching — [Architecture L602–L604](ARCHITECTURE.md#L602-L604)
  - [ ] 13.4 Validate audio file formats — [Architecture L606–L608](ARCHITECTURE.md#L606-L608)
  - [ ] 13.5 Provide safe export and naming — [Architecture L610–L612](ARCHITECTURE.md#L610-L612)
  - [ ] 13.6 Improve waveform and editing later — [Architecture L614–L616](ARCHITECTURE.md#L614-L616)
  - [ ] 13.7 Integrate YoungLion Music Player later — [Architecture L618–L620](ARCHITECTURE.md#L618-L620)

### 14. Local automation API and CLI (P0)

- [ ] 14.0 Local automation API and CLI — [Architecture L622–L626](ARCHITECTURE.md#L622-L626)
  - [x] 14.1 Document v1 protocol and permissions — baseline: docs/local-api.md — [Architecture L628–L632](ARCHITECTURE.md#L628-L632)
  - [ ] 14.2 Qualify endpoint access across OSes — [Architecture L634–L636](ARCHITECTURE.md#L634-L636)
  - [ ] 14.3 Validate bounded request and response framing — [Architecture L638–L640](ARCHITECTURE.md#L638-L640)
  - [ ] 14.4 Qualify read-only and generation scopes — [Architecture L642–L644](ARCHITECTURE.md#L642-L644)
  - [ ] 14.5 Qualify control and result permissions — [Architecture L646–L648](ARCHITECTURE.md#L646-L648)
  - [ ] 14.6 Verify simultaneous GUI/CLI ownership — [Architecture L650–L652](ARCHITECTURE.md#L650-L652)
  - [ ] 14.7 Validate CLI wait/watch and exit codes — [Architecture L654–L656](ARCHITECTURE.md#L654-L656)
  - [ ] 14.8 Harden paths, limits and idempotency — [Architecture L658–L660](ARCHITECTURE.md#L658-L660)
  - [ ] 14.9 Document language bindings and examples — [Architecture L662–L664](ARCHITECTURE.md#L662-L664)

### 15. MCP and explicit headless operation (P1)

- [ ] 15.0 MCP and explicit headless operation — [Architecture L666–L670](ARCHITECTURE.md#L666-L670)
  - [x] 15.1 Document MCP and headless entrypoints — baseline: README.md; docs/local-api.md — [Architecture L672–L676](ARCHITECTURE.md#L672-L676)
  - [ ] 15.2 Qualify MCP initialize and tool schemas — [Architecture L678–L680](ARCHITECTURE.md#L678-L680)
  - [ ] 15.3 Verify permissions propagate through MCP — [Architecture L682–L684](ARCHITECTURE.md#L682-L684)
  - [ ] 15.4 Test headless lifecycle — [Architecture L686–L688](ARCHITECTURE.md#L686-L688)
  - [ ] 15.5 Requalify real GUI/CLI/MCP generation — [Architecture L690–L692](ARCHITECTURE.md#L690-L692)
  - [ ] 15.6 Qualify host interoperability — [Architecture L694–L696](ARCHITECTURE.md#L694-L696)
  - [ ] 15.7 Consider subscriptions only after need — [Architecture L698–L700](ARCHITECTURE.md#L698-L700)

### 16. Performance measurement and evidence ledger (P0)

- [ ] 16.0 Performance measurement and evidence ledger — [Architecture L702–L706](ARCHITECTURE.md#L702-L706)
  - [x] 16.1 Record historical device suite — baseline: docs/runtime-priorities.md (2026-12-10 full device regression) — [Architecture L708–L712](ARCHITECTURE.md#L708-L712)
  - [ ] 16.2 Build controlled benchmark matrix — [Architecture L714–L716](ARCHITECTURE.md#L714-L716)
  - [ ] 16.3 Measure repeat distributions — [Architecture L718–L720](ARCHITECTURE.md#L718-L720)
  - [ ] 16.4 Measure host resource cost — [Architecture L722–L724](ARCHITECTURE.md#L722-L724)
  - [ ] 16.5 Measure device and transfer cost — [Architecture L726–L728](ARCHITECTURE.md#L726-L728)
  - [ ] 16.6 Measure CPU, I/O and stage attribution — [Architecture L730–L732](ARCHITECTURE.md#L730-L732)
  - [ ] 16.7 Measure desktop responsiveness — [Architecture L734–L736](ARCHITECTURE.md#L734-L736)
  - [ ] 16.8 Qualify audio quality independently — [Architecture L738–L740](ARCHITECTURE.md#L738-L740)
  - [ ] 16.9 Record and redact diagnostic bundles — [Architecture L742–L744](ARCHITECTURE.md#L742-L744)
  - [ ] 16.10 Turn evidence into policy only with review — [Architecture L746–L748](ARCHITECTURE.md#L746-L748)

### 17. Cross-platform acceleration and portability (P0)

- [ ] 17.0 Cross-platform acceleration and portability — [Architecture L750–L754](ARCHITECTURE.md#L750-L754)
  - [x] 17.1 Record current native CI baseline — baseline: https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49031753365 — [Architecture L756–L760](ARCHITECTURE.md#L756-L760)
  - [ ] 17.2 Qualify Linux physical CUDA — [Architecture L762–L764](ARCHITECTURE.md#L762-L764)
  - [ ] 17.3 Qualify Windows physical CUDA — [Architecture L766–L768](ARCHITECTURE.md#L766-L768)
  - [ ] 17.4 Qualify macOS CPU and MPS — [Architecture L770–L772](ARCHITECTURE.md#L770-L772)
  - [ ] 17.5 Qualify portable CPU route — [Architecture L774–L776](ARCHITECTURE.md#L774-L776)
  - [ ] 17.6 Evaluate AMD ROCm — [Architecture L778–L780](ARCHITECTURE.md#L778-L780)
  - [ ] 17.7 Evaluate Intel XPU and other accelerators — [Architecture L782–L784](ARCHITECTURE.md#L782-L784)
  - [ ] 17.8 Test host-probe portability — [Architecture L786–L788](ARCHITECTURE.md#L786-L788)
  - [ ] 17.9 Evaluate additional architecture targets — [Architecture L790–L792](ARCHITECTURE.md#L790-L792)

### 18. Build, compiled payload and CI (P0)

- [ ] 18.0 Build, compiled payload and CI — [Architecture L794–L798](ARCHITECTURE.md#L794-L798)
  - [ ] 18.1 Verify exact revision checkout — [Architecture L800–L802](ARCHITECTURE.md#L800-L802)
  - [ ] 18.2 Qualify native build matrix — [Architecture L804–L806](ARCHITECTURE.md#L804-L806)
  - [ ] 18.3 Qualify source Python tests — [Architecture L808–L810](ARCHITECTURE.md#L808-L810)
  - [ ] 18.4 Qualify compiled first-party backend — [Architecture L812–L814](ARCHITECTURE.md#L812-L814)
  - [ ] 18.5 Verify source vs compiled inference parity — [Architecture L816–L818](ARCHITECTURE.md#L816-L818)
  - [ ] 18.6 Resolve hosted installer/candidate failures — [Architecture L820–L822](ARCHITECTURE.md#L820-L822)
  - [ ] 18.7 Pin and inventory build inputs — [Architecture L824–L826](ARCHITECTURE.md#L824-L826)
  - [ ] 18.8 Add static and regression gates — [Architecture L828–L830](ARCHITECTURE.md#L828-L830)
  - [ ] 18.9 Keep CI and publication independent — [Architecture L832–L834](ARCHITECTURE.md#L832-L834)

### 19. Release integrity, signing and distribution (P0)

- [ ] 19.0 Release integrity, signing and distribution — [Architecture L836–L840](ARCHITECTURE.md#L836-L840)
  - [x] 19.1 Record v0.1.0 release identity — docs/release-readiness.md — [Architecture L842–L846](ARCHITECTURE.md#L842-L846)
  - [ ] 19.2 Collect complete immutable candidate — [Architecture L848–L850](ARCHITECTURE.md#L848-L850)
  - [ ] 19.3 Verify independent signing — [Architecture L852–L854](ARCHITECTURE.md#L852-L854)
  - [ ] 19.4 Qualify platform signing and notarization — [Architecture L856–L858](ARCHITECTURE.md#L856-L858)
  - [ ] 19.5 Qualify signed IFW feed and freshness — [Architecture L860–L862](ARCHITECTURE.md#L860-L862)
  - [ ] 19.6 Test release preflight — [Architecture L864–L866](ARCHITECTURE.md#L864-L866)
  - [ ] 19.7 Qualify package-manager channels separately — [Architecture L868–L870](ARCHITECTURE.md#L868-L870)
  - [ ] 19.8 Keep sandboxed formats deferred — [Architecture L872–L874](ARCHITECTURE.md#L872-L874)
  - [ ] 19.9 Optimize shared package storage — [Architecture L876–L878](ARCHITECTURE.md#L876-L878)
  - [ ] 19.10 Audit license and SBOM — [Architecture L880–L882](ARCHITECTURE.md#L880-L882)
  - [ ] 19.11 Require explicit publication authorization — [Architecture L884–L886](ARCHITECTURE.md#L884-L886)

### 20. Security, privacy and recovery (P0)

- [ ] 20.0 Security, privacy and recovery — [Architecture L888–L892](ARCHITECTURE.md#L888-L892)
  - [ ] 20.1 Threat-model external Python and ACE source — [Architecture L894–L896](ARCHITECTURE.md#L894-L896)
  - [ ] 20.2 Constrain file and subprocess ownership — [Architecture L898–L900](ARCHITECTURE.md#L898-L900)
  - [ ] 20.3 Validate untrusted model and media metadata — [Architecture L902–L904](ARCHITECTURE.md#L902-L904)
  - [ ] 20.4 Protect local automation endpoints — [Architecture L906–L908](ARCHITECTURE.md#L906-L908)
  - [ ] 20.5 Keep credentials and diagnostics private — [Architecture L910–L912](ARCHITECTURE.md#L910-L912)
  - [ ] 20.6 Fault-inject recovery boundaries — [Architecture L914–L916](ARCHITECTURE.md#L914-L916)
  - [ ] 20.7 Review dependency and update risks — [Architecture L918–L920](ARCHITECTURE.md#L918-L920)

### 21. Post-release product and engine roadmap (P2)

- [ ] 21.0 Post-release product and engine roadmap — [Architecture L922–L926](ARCHITECTURE.md#L922-L926)
  - [ ] 21.1 Define v0.1.x stability backlog — [Architecture L928–L930](ARCHITECTURE.md#L928-L930)
  - [ ] 21.2 Define future v0.2 scope — [Architecture L932–L934](ARCHITECTURE.md#L932-L934)
  - [ ] 21.3 Evaluate BF16/FP8/INT8/INT4 — [Architecture L936–L938](ARCHITECTURE.md#L936-L938)
  - [ ] 21.4 Evaluate native inference and alternative adapters — [Architecture L940–L942](ARCHITECTURE.md#L940-L942)
  - [ ] 21.5 Evaluate process isolation and bounded parallel work — [Architecture L944–L946](ARCHITECTURE.md#L944-L946)
  - [ ] 21.6 Evaluate advanced music/audio workflows — [Architecture L948–L950](ARCHITECTURE.md#L948-L950)
  - [ ] 21.7 Keep optional ecosystem integration — [Architecture L952–L954](ARCHITECTURE.md#L952-L954)
  - [ ] 21.8 Define beta/1.0 quality gates — [Architecture L956–L958](ARCHITECTURE.md#L956-L958)

### 22. Verification, governance and agent workflow (P0)

- [ ] 22.0 Verification, governance and agent workflow — [Architecture L960–L964](ARCHITECTURE.md#L960-L964)
  - [x] 22.1 Preserve product and owner rules — baseline: AGENTS.md; README.md — [Architecture L966–L970](ARCHITECTURE.md#L966-L970)
  - [ ] 22.2 Maintain exact architecture references — [Architecture L972–L974](ARCHITECTURE.md#L972-L974)
  - [ ] 22.3 Reconcile open issue and ledger sources — [Architecture L976–L978](ARCHITECTURE.md#L976-L978)
  - [ ] 22.4 Separate historical and current evidence — [Architecture L980–L982](ARCHITECTURE.md#L980-L982)
  - [ ] 22.5 Maintain fixed validation output root — [Architecture L984–L986](ARCHITECTURE.md#L984-L986)
  - [ ] 22.6 Isolate release maintenance — [Architecture L988–L990](ARCHITECTURE.md#L988-L990)
  - [ ] 22.7 Maintain incremental commits and review — [Architecture L992–L994](ARCHITECTURE.md#L992-L994)
  - [ ] 22.8 End each development conversation with runtime priorities — [Architecture L996–L998](ARCHITECTURE.md#L996-L998)

### 23. YoungLion Local Link Studio publisher (P2)

- [ ] 23.0 YoungLion Local Link Studio publisher — [Architecture L1000–L1004](ARCHITECTURE.md#L1000-L1004)
  - [ ] 23.1 Preserve an isolated, opt-in Studio network boundary — [Architecture L1006–L1008](ARCHITECTURE.md#L1006-L1008)
  - [ ] 23.2 Export stable completed-audio collection identities — [Architecture L1010–L1012](ARCHITECTURE.md#L1010-L1012)
  - [ ] 23.3 Publish only successful atomic completion events — [Architecture L1014–L1016](ARCHITECTURE.md#L1014-L1016)
  - [ ] 23.4 Discover, pair and authorize compatible Music Players — [Architecture L1018–L1020](ARCHITECTURE.md#L1018-L1020)
  - [ ] 23.5 Serve one-time sends and linked read-only Studio collections — [Architecture L1022–L1024](ARCHITECTURE.md#L1022-L1024)
  - [ ] 23.6 Deliver media safely without competing with inference — [Architecture L1026–L1028](ARCHITECTURE.md#L1026-L1028)
  - [ ] 23.7 Provide native controls, consent and link status — [Architecture L1030–L1032](ARCHITECTURE.md#L1030-L1032)
  - [ ] 23.8 Verify Studio–Player compatibility and isolation — [Architecture L1034–L1036](ARCHITECTURE.md#L1034-L1036)

### 24. Published track metadata and lyrics (P2)

- [ ] 24.0 Published track metadata and lyrics — [Architecture L1038–L1042](ARCHITECTURE.md#L1038-L1042)
  - [ ] 24.1 Separate published song metadata from private generation state — [Architecture L1044–L1046](ARCHITECTURE.md#L1044-L1046)
  - [ ] 24.2 Preserve and expose user-selected song lyrics — [Architecture L1048–L1050](ARCHITECTURE.md#L1048-L1050)
  - [ ] 24.3 Manage artwork, musical metadata and optional external audio imports — [Architecture L1052–L1054](ARCHITECTURE.md#L1052-L1054)
  - [ ] 24.4 Publish atomic metadata revisions and compatible local handoff — [Architecture L1056–L1058](ARCHITECTURE.md#L1056-L1058)
  - [ ] 24.5 Keep Studio library and song details uncluttered — [Architecture L1060–L1062](ARCHITECTURE.md#L1060-L1062)
  - [ ] 24.6 Export audio with optional portable published metadata — [Architecture L1064–L1066](ARCHITECTURE.md#L1064-L1066)
  - [ ] 24.7 Include approved metadata assets in Local Link publication — [Architecture L1068–L1070](ARCHITECTURE.md#L1068-L1070)
  - [ ] 24.8 Qualify published metadata, inference isolation and interoperability — [Architecture L1072–L1074](ARCHITECTURE.md#L1072-L1074)
  - [ ] 24.9 Enforce demand-only published metadata and history unloading — [Architecture L1076–L1082](ARCHITECTURE.md#L1076-L1082)

## Issue coverage and evidence maintenance

GitHub returned zero open issues on 2026-12-13. Reconcile on each planning refresh; link new issue IDs to relevant leaves without renumbering. No issue mutation is implied.

Record new results in docs/runtime-priorities.md (measurements and open work), docs/release-readiness.md (exact release gates) and the relevant brief. Keep validation output under gpu-validation, with per-run subdirectories. Only evidence changes status.

- [ ] 25.0 Audio project and edit transactions — [Architecture L1084–L1088](ARCHITECTURE.md#L1084-L1088)
  - [ ] 25.1 Repaint a chorus — [Architecture L1090–L1092](ARCHITECTURE.md#L1090-L1092)
  - [ ] 25.2 Repaint an instrumental bridge — [Architecture L1094–L1096](ARCHITECTURE.md#L1094-L1096)
  - [ ] 25.3 Preserve PCM — [Architecture L1098–L1100](ARCHITECTURE.md#L1098-L1100)
  - [ ] 25.4 Reject bad alignment — [Architecture L1102–L1104](ARCHITECTURE.md#L1102-L1104)
  - [ ] 25.5 Decode lossy input once — [Architecture L1106–L1108](ARCHITECTURE.md#L1106-L1108)
  - [ ] 25.6 Recover transactions — [Architecture L1110–L1112](ARCHITECTURE.md#L1110-L1112)
  - [ ] 25.7 Edit named sections — [Architecture L1114–L1116](ARCHITECTURE.md#L1114-L1116)
  - [ ] 25.8 Mix real stems — [Architecture L1118–L1120](ARCHITECTURE.md#L1118-L1120)
  - [ ] 25.9 Navigate the timeline — [Architecture L1122–L1124](ARCHITECTURE.md#L1122-L1124)

- [ ] 26.0 Local model execution — [Architecture L1126–L1130](ARCHITECTURE.md#L1126-L1130)
  - [ ] 26.1 ACE-Step 1.5 Turbo — [Architecture L1132–L1134](ARCHITECTURE.md#L1132-L1134)
  - [ ] 26.2 ACE-Step 1.5 SFT — [Architecture L1136–L1138](ARCHITECTURE.md#L1136-L1138)
  - [ ] 26.3 ACE-Step 1.5 Base — [Architecture L1140–L1142](ARCHITECTURE.md#L1140-L1142)
  - [ ] 26.4 Demucs — [Architecture L1144–L1146](ARCHITECTURE.md#L1144-L1146)
  - [ ] 26.5 Whisper large-v3-turbo — [Architecture L1148–L1150](ARCHITECTURE.md#L1148-L1150)
  - [ ] 26.6 Qwen3-ASR 1.7B — [Architecture L1152–L1154](ARCHITECTURE.md#L1152-L1154)
  - [ ] 26.7 DeepFilterNet — [Architecture L1156–L1158](ARCHITECTURE.md#L1156-L1158)
  - [ ] 26.8 Stable Audio Open Small — [Architecture L1160–L1162](ARCHITECTURE.md#L1160-L1162)
  - [ ] 26.9 Stable Audio Open 1.0 — [Architecture L1164–L1166](ARCHITECTURE.md#L1164-L1166)
  - [ ] 26.10 Qwen3-TTS — [Architecture L1168–L1170](ARCHITECTURE.md#L1168-L1170)
  - [ ] 26.11 VoxCPM2 — [Architecture L1172–L1174](ARCHITECTURE.md#L1172-L1174)
  - [ ] 26.12 Azerbaijani Zenfira — [Architecture L1176–L1178](ARCHITECTURE.md#L1176-L1178)
  - [ ] 26.13 RVC — [Architecture L1180–L1182](ARCHITECTURE.md#L1180-L1182)
  - [ ] 26.14 Manage models and chained jobs — [Architecture L1184–L1186](ARCHITECTURE.md#L1184-L1186)

- [ ] 27.0 Creative operations — [Architecture L1188–L1190](ARCHITECTURE.md#L1188-L1190)
  - [ ] 27.1 Arrange around reference — [Architecture L1192–L1194](ARCHITECTURE.md#L1192-L1194)
  - [ ] 27.2 Map humming to instrument — [Architecture L1196–L1198](ARCHITECTURE.md#L1196-L1198)
  - [ ] 27.3 Add a layer — [Architecture L1200–L1202](ARCHITECTURE.md#L1200-L1202)
  - [ ] 27.4 Extend a song — [Architecture L1204–L1206](ARCHITECTURE.md#L1204-L1206)
  - [ ] 27.5 Change genre — [Architecture L1208–L1210](ARCHITECTURE.md#L1208-L1210)
  - [ ] 27.6 Resing selected lines — [Architecture L1212–L1214](ARCHITECTURE.md#L1212-L1214)
  - [ ] 27.7 Translate sung lyrics — [Architecture L1216–L1218](ARCHITECTURE.md#L1216-L1218)
  - [ ] 27.8 Replace backing — [Architecture L1220–L1222](ARCHITECTURE.md#L1220-L1222)

- [ ] 28.0 Maintenance and Linux delivery — [Architecture L1224–L1226](ARCHITECTURE.md#L1224-L1226)
  - [ ] 28.1 Qt IFW Linux x86_64 — [Architecture L1228–L1230](ARCHITECTURE.md#L1228-L1230)
  - [ ] 28.2 Portable tar.zst — [Architecture L1232–L1234](ARCHITECTURE.md#L1232-L1234)
  - [ ] 28.3 Arch and CachyOS signed Pacman — [Architecture L1236–L1238](ARCHITECTURE.md#L1236-L1238)
  - [ ] 28.4 AUR source — [Architecture L1240–L1242](ARCHITECTURE.md#L1240-L1242)
  - [ ] 28.5 AUR binary — [Architecture L1244–L1246](ARCHITECTURE.md#L1244-L1246)
  - [ ] 28.6 Debian and Ubuntu signed APT — [Architecture L1248–L1250](ARCHITECTURE.md#L1248-L1250)
  - [ ] 28.7 Fedora signed RPM — [Architecture L1252–L1254](ARCHITECTURE.md#L1252-L1254)
  - [ ] 28.8 COPR — [Architecture L1256–L1258](ARCHITECTURE.md#L1256-L1258)
  - [ ] 28.9 AppImage FUSE and extraction — [Architecture L1260–L1262](ARCHITECTURE.md#L1260-L1262)
  - [ ] 28.10 Flatpak portal runtime — [Architecture L1264–L1266](ARCHITECTURE.md#L1264-L1266)
  - [ ] 28.11 Flathub review — [Architecture L1268–L1270](ARCHITECTURE.md#L1268-L1270)
  - [ ] 28.12 Snap confined runtime — [Architecture L1272–L1274](ARCHITECTURE.md#L1272-L1274)
  - [ ] 28.13 Index stable release — [Architecture L1276–L1278](ARCHITECTURE.md#L1276-L1278)
  - [ ] 28.14 Qualify next patch — [Architecture L1280–L1282](ARCHITECTURE.md#L1280-L1282)
  - [ ] 28.15 Linux per-user launchers and IFW accessibility — [Architecture L1284–L1286](ARCHITECTURE.md#L1284-L1286)
