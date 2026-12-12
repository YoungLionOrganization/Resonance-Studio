# YoungLion Resonance Studio — Granular Delivery Roadmap

Audit baseline: `71c5c2ed7e66c9652c5df3503b5eb391f0b103d858eeb8c994e393c61c4fa182` (2026-12-13). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Current feature freeze and v0.1.0 release gates remain binding. This is not a release authorization.

## Rules for agents and maintainers

- Read [the shared architecture preamble](ARCHITECTURE.md#L1-L48) once, then the smallest linked leaf, relevant ancestors, dependencies and source/tests from the same revision. Parent links cover only parent text, not descendants.
- Permanent hierarchical IDs: add children without renumbering. `[x]` only means the narrow documented/configuration or historical evidence stated in the leaf; it never proves the latest revision passes runtime/device/release checks. `[ ]` means pending, unverified or planned, not necessarily absent code.
- Before completing an implementation leaf record exact revision, source paths, fixture/test, environment, command and observed result. Include ACE/checkpoint, Python/torch, device, artifact digest where relevant. Reopen contradicted items; parent checked only if all children checked.
- After architecture edits run `python3 scripts/sync_roadmap_refs.py` and `python3 scripts/sync_roadmap_refs.py --check`. Never guess stale ranges; select stable ID and regenerate.
- No open issues returned by GitHub search and list at baseline. Use the runtime ledger and release readiness as backlog sources. Link future issues to existing briefs or new children; do not create/close issues solely for documentation.
- Preserve existing runtime ledger and specialized docs. No automatic publication, altered quality, weakened admission or new feature scope during freeze. Use English Atomic & Incremental Conventional Commits.

## Proposed delivery order

| Gate | Briefs | Exit condition |
| --- | --- | --- |
| Current release blockers | 1–4, 8–10, 12, 14, 16–20, 22 | Exact candidate builds, compatible public ACE inference, clean setup/model acquisition and safety gates; signing and explicit owner approval |
| Resource and numerical qualification | 2, 4–7, 16–17 | Controlled parity and memory evidence; 260 s SFT fallback, codec, GPU cache, direct GPU lazy, CPU and warm worker |
| Native user experience | 11–15 | Actual desktop/CLI/MCP tests and durable state; freeze restricts new features |
| Later architecture | 21 and deferred P2 leaves | Owner-approved design after release qualification; no promised dates |

Dependencies: 1/9 before new inference mechanisms; 2/4 before 5–7; 8 before load; 10/12 before automation generation; 14 before 15; 3/17/18 before 19; 16/20/22 throughout. Preserve all historical evidence and do not substitute historical local ACE pin for current hosted pin.

## Verification plan

### 1. Process boundary and backend independence (P0)

- [ ] 1.0 Process boundary and backend independence — [Architecture L49–L53](ARCHITECTURE.md#L49-L53)
  - [ ] 1.1 Compare desktop and standalone worker — [Architecture L55–L57](ARCHITECTURE.md#L55-L57)
  - [ ] 1.2 Interrupt a worker without silent substitution — [Architecture L59–L61](ARCHITECTURE.md#L59-L61)
  - [x] 1.3 Document native build and private transport — baseline: CMakeLists.txt; docs/architecture.md — [Architecture L63–L67](ARCHITECTURE.md#L63-L67)
  - [ ] 1.4 Negotiate worker protocol version — [Architecture L69–L71](ARCHITECTURE.md#L69-L71)
  - [ ] 1.5 Bound frames, streams and errors — [Architecture L73–L75](ARCHITECTURE.md#L73-L75)
  - [ ] 1.6 Separate request identity and worker generation — [Architecture L77–L79](ARCHITECTURE.md#L77-L79)
  - [ ] 1.7 Maintain relocatable and Unicode paths — [Architecture L81–L83](ARCHITECTURE.md#L81-L83)
  - [ ] 1.8 Refine backend-independent controller — [Architecture L85–L87](ARCHITECTURE.md#L85-L87)

### 2. Memory admission and scheduling (P0)

- [ ] 2.0 Memory admission and scheduling — [Architecture L89–L93](ARCHITECTURE.md#L89-L93)
  - [ ] 2.1 Record native-cache reference run — [Architecture L95–L97](ARCHITECTURE.md#L95-L97)
  - [ ] 2.2 Qualify 260-second SFT KV fallback — [Architecture L99–L101](ARCHITECTURE.md#L99-L101)
  - [ ] 2.3 Separate placement from lifetime policy — [Architecture L103–L105](ARCHITECTURE.md#L103-L105)
  - [ ] 2.4 Unify diagnosis, cold execution and retry — [Architecture L107–L109](ARCHITECTURE.md#L107-L109)
  - [ ] 2.5 Compute per-stage resource budgets — [Architecture L111–L113](ARCHITECTURE.md#L111-L113)
  - [ ] 2.6 Preserve host/desktop reserves — [Architecture L115–L117](ARCHITECTURE.md#L115-L117)
  - [ ] 2.7 Make automatic strategy explainable — [Architecture L119–L121](ARCHITECTURE.md#L119-L121)
  - [ ] 2.8 Evaluate measured adaptive planner — [Architecture L123–L125](ARCHITECTURE.md#L123-L125)
  - [ ] 2.9 Qualify CPU execution and thread budgets — [Architecture L127–L129](ARCHITECTURE.md#L127-L129)
  - [ ] 2.10 Consolidate legacy modes only after approval — [Architecture L131–L133](ARCHITECTURE.md#L131-L133)

### 3. Managed installation and runtime setup (P0)

- [ ] 3.0 Managed installation and runtime setup — [Architecture L135–L139](ARCHITECTURE.md#L135-L139)
  - [ ] 3.1 Measure installer and clean no-Python setup — [Architecture L141–L143](ARCHITECTURE.md#L141-L143)
  - [ ] 3.2 Verify removal, reinstall, upgrade and purge — [Architecture L145–L147](ARCHITECTURE.md#L145-L147)
  - [x] 3.3 Document thin versus offline packaging — baseline: docs/distribution.md; CMakeLists.txt — [Architecture L149–L153](ARCHITECTURE.md#L149-L153)
  - [ ] 3.4 Discover and reuse compatible interpreters — [Architecture L155–L157](ARCHITECTURE.md#L155-L157)
  - [ ] 3.5 Verify ACE Python range separately from ABI3 — [Architecture L159–L161](ARCHITECTURE.md#L159-L161)
  - [ ] 3.6 Create isolated dependency overlays — [Architecture L163–L165](ARCHITECTURE.md#L163-L165)
  - [ ] 3.7 Qualify CPU/CUDA recommendations — [Architecture L167–L169](ARCHITECTURE.md#L167-L169)
  - [ ] 3.8 Maintain pinned bootstrap and wheel locks — [Architecture L171–L173](ARCHITECTURE.md#L171-L173)
  - [ ] 3.9 Handle offline and unavailable dependencies — [Architecture L175–L177](ARCHITECTURE.md#L175-L177)
  - [ ] 3.10 Own setup process trees — [Architecture L179–L181](ARCHITECTURE.md#L179-L181)
  - [ ] 3.11 Qualify native installer deployment — [Architecture L183–L185](ARCHITECTURE.md#L183-L185)

### 4. Component lifecycle and resource ownership (P0)

- [ ] 4.0 Component lifecycle and resource ownership — [Architecture L187–L191](ARCHITECTURE.md#L187-L191)
  - [x] 4.1 Document four lifecycle strategies — baseline: README.md; docs/runtime-priorities.md — [Architecture L193–L197](ARCHITECTURE.md#L193-L197)
  - [ ] 4.2 Validate Offloading — [Architecture L199–L201](ARCHITECTURE.md#L199-L201)
  - [ ] 4.3 Validate Unloading — [Architecture L203–L205](ARCHITECTURE.md#L203-L205)
  - [ ] 4.4 Validate Lazy Loading — [Architecture L207–L209](ARCHITECTURE.md#L207-L209)
  - [ ] 4.5 Validate Unloading + Lazy — [Architecture L211–L213](ARCHITECTURE.md#L211-L213)
  - [ ] 4.6 Qualify automatic lifecycle choice — [Architecture L215–L217](ARCHITECTURE.md#L215-L217)
  - [ ] 4.7 Define resource ownership state machine — [Architecture L219–L221](ARCHITECTURE.md#L219-L221)
  - [ ] 4.8 Bound component keep-alive — [Architecture L223–L225](ARCHITECTURE.md#L223-L225)
  - [ ] 4.9 Test cancellation and cleanup under errors — [Architecture L227–L229](ARCHITECTURE.md#L227-L229)

### 5. DiT loading, checkpoint backing and streaming (P0)

- [ ] 5.0 DiT loading, checkpoint backing and streaming — [Architecture L231–L235](ARCHITECTURE.md#L231-L235)
  - [ ] 5.1 Qualify native DiT reference — [Architecture L237–L239](ARCHITECTURE.md#L237-L239)
  - [ ] 5.2 Verify complete decoder traversal — [Architecture L241–L243](ARCHITECTURE.md#L241-L243)
  - [ ] 5.3 Validate checkpoint-backed rebinding — [Architecture L245–L247](ARCHITECTURE.md#L245-L247)
  - [ ] 5.4 Reduce initial DiT materialization — [Architecture L249–L251](ARCHITECTURE.md#L249-L251)
  - [ ] 5.5 Qualify adaptive group streaming — [Architecture L253–L255](ARCHITECTURE.md#L253-L255)
  - [ ] 5.6 Validate GPU layer cache — [Architecture L257–L259](ARCHITECTURE.md#L257-L259)
  - [ ] 5.7 Measure allocator reclaim — [Architecture L261–L263](ARCHITECTURE.md#L261-L263)
  - [ ] 5.8 Preserve directional transfer accounting — [Architecture L265–L267](ARCHITECTURE.md#L265-L267)
  - [ ] 5.9 Evaluate async prefetch after profiling — [Architecture L269–L271](ARCHITECTURE.md#L269-L271)

### 6. Language model and KV-cache architecture (P0)

- [ ] 6.0 Language model and KV-cache architecture — [Architecture L273–L277](ARCHITECTURE.md#L273-L277)
  - [ ] 6.1 Qualify installed LM families — [Architecture L279–L281](ARCHITECTURE.md#L279-L281)
  - [ ] 6.2 Compare BF16 host and direct GPU loading — [Architecture L283–L285](ARCHITECTURE.md#L283-L285)
  - [ ] 6.3 Implement/qualify direct GPU lazy loading — [Architecture L287–L289](ARCHITECTURE.md#L287-L289)
  - [ ] 6.4 Validate native LM cache admission — [Architecture L291–L293](ARCHITECTURE.md#L291-L293)
  - [ ] 6.5 Verify scoped KV offload fallback — [Architecture L295–L297](ARCHITECTURE.md#L295-L297)
  - [ ] 6.6 Qualify long SFT request at physical boundary — [Architecture L299–L301](ARCHITECTURE.md#L299-L301)
  - [ ] 6.7 Separate LM sampling and DiT guidance — [Architecture L303–L305](ARCHITECTURE.md#L303-L305)
  - [ ] 6.8 Release LM before heavy DiT where required — [Architecture L307–L309](ARCHITECTURE.md#L307-L309)

### 7. Audio codec, quantizer, detokenizer and VAE (P0)

- [ ] 7.0 Audio codec, quantizer, detokenizer and VAE — [Architecture L311–L315](ARCHITECTURE.md#L311-L315)
  - [x] 7.1 Record historical selective codec parity — baseline: docs/runtime-priorities.md (2026-12-09 physical codec qualification) — [Architecture L317–L321](ARCHITECTURE.md#L317-L321)
  - [ ] 7.2 Separate Quantizer and Detokenizer ownership — [Architecture L323–L325](ARCHITECTURE.md#L323-L325)
  - [ ] 7.3 Qualify split versus native exact parity — [Architecture L327–L329](ARCHITECTURE.md#L327-L329)
  - [ ] 7.4 Verify one full DiT materialization — [Architecture L331–L333](ARCHITECTURE.md#L331-L333)
  - [ ] 7.5 Validate batch-local latent cache — [Architecture L335–L337](ARCHITECTURE.md#L335-L337)
  - [ ] 7.6 Expand codec qualification cautiously — [Architecture L339–L341](ARCHITECTURE.md#L339-L341)
  - [ ] 7.7 Validate VAE chunking and output assembly — [Architecture L343–L345](ARCHITECTURE.md#L343-L345)
  - [ ] 7.8 Benchmark codec/default decisions — [Architecture L347–L349](ARCHITECTURE.md#L347-L349)

### 8. Model catalog, identity and checkpoint acquisition (P0)

- [ ] 8.0 Model catalog, identity and checkpoint acquisition — [Architecture L351–L355](ARCHITECTURE.md#L351-L355)
  - [x] 8.1 Document model families and supported catalog IDs — baseline: src/model_catalog.cpp — [Architecture L357–L361](ARCHITECTURE.md#L357-L361)
  - [ ] 8.2 Validate safetensors metadata and shard maps — [Architecture L363–L365](ARCHITECTURE.md#L363-L365)
  - [ ] 8.3 Bind model identity to immutable revision — [Architecture L367–L369](ARCHITECTURE.md#L367-L369)
  - [ ] 8.4 Qualify official Hugging Face acquisition — [Architecture L371–L373](ARCHITECTURE.md#L371-L373)
  - [ ] 8.5 Bound download and disk use — [Architecture L375–L377](ARCHITECTURE.md#L375-L377)
  - [ ] 8.6 Qualify progress and resume accounting — [Architecture L379–L381](ARCHITECTURE.md#L379-L381)
  - [ ] 8.7 Validate journaled ACE source migration — [Architecture L383–L385](ARCHITECTURE.md#L383-L385)
  - [ ] 8.8 Evaluate multi-interface downloads — [Architecture L387–L389](ARCHITECTURE.md#L387-L389)
  - [ ] 8.9 Provide model management UX — [Architecture L391–L393](ARCHITECTURE.md#L391-L393)
  - [ ] 8.10 Qualify auxiliary assets — [Architecture L395–L397](ARCHITECTURE.md#L395-L397)

### 9. ACE adapter and numerical compatibility (P0)

- [ ] 9.0 ACE adapter and numerical compatibility — [Architecture L399–L403](ARCHITECTURE.md#L399-L403)
  - [ ] 9.1 Pin and qualify public ACE revision — [Architecture L405–L407](ARCHITECTURE.md#L405-L407)
  - [ ] 9.2 Reject mixed checkout imports — [Architecture L409–L411](ARCHITECTURE.md#L409-L411)
  - [ ] 9.3 Version private hook compatibility — [Architecture L413–L415](ARCHITECTURE.md#L413-L415)
  - [ ] 9.4 Keep quality/precision explicit — [Architecture L417–L419](ARCHITECTURE.md#L417-L419)
  - [ ] 9.5 Validate task-specific model capabilities — [Architecture L421–L423](ARCHITECTURE.md#L421-L423)
  - [ ] 9.6 Normalize result validation — [Architecture L425–L427](ARCHITECTURE.md#L425-L427)
  - [ ] 9.7 Design future native inference assessment — [Architecture L429–L431](ARCHITECTURE.md#L429-L431)

### 10. Music generation tasks and parameter contract (P0)

- [ ] 10.0 Music generation tasks and parameter contract — [Architecture L433–L437](ARCHITECTURE.md#L433-L437)
  - [x] 10.1 Document schema-driven task surface — baseline: resources/parameters.json — [Architecture L439–L443](ARCHITECTURE.md#L439-L443)
  - [ ] 10.2 Qualify text-to-music manual and idea modes — [Architecture L445–L447](ARCHITECTURE.md#L445-L447)
  - [ ] 10.3 Qualify cover and reference audio — [Architecture L449–L451](ARCHITECTURE.md#L449-L451)
  - [ ] 10.4 Qualify repaint interval — [Architecture L453–L455](ARCHITECTURE.md#L453-L455)
  - [ ] 10.5 Qualify lego/extract/complete tasks — [Architecture L457–L459](ARCHITECTURE.md#L457-L459)
  - [ ] 10.6 Validate DiT controls and CFG states — [Architecture L461–L463](ARCHITECTURE.md#L461-L463)
  - [ ] 10.7 Validate LM controls — [Architecture L465–L467](ARCHITECTURE.md#L465-L467)
  - [ ] 10.8 Validate duration, batch, seed and audio format — [Architecture L469–L471](ARCHITECTURE.md#L469-L471)
  - [ ] 10.9 Reconcile frontend and backend validation — [Architecture L473–L475](ARCHITECTURE.md#L473-L475)
  - [ ] 10.10 Add presets/project templates after freeze — [Architecture L477–L479](ARCHITECTURE.md#L477-L479)

### 11. Workspace, themes and localization (P1)

- [ ] 11.0 Workspace, themes and localization — [Architecture L481–L485](ARCHITECTURE.md#L481-L485)
  - [x] 11.1 Document current UI stack and themes — baseline: README.md; CMakeLists.txt — [Architecture L487–L491](ARCHITECTURE.md#L487-L491)
  - [ ] 11.2 Audit dock/menu/toolbar layout — [Architecture L493–L495](ARCHITECTURE.md#L493-L495)
  - [ ] 11.3 Verify QSS control states — [Architecture L497–L499](ARCHITECTURE.md#L497-L499)
  - [ ] 11.4 Qualify real KDE Wayland popup behavior — [Architecture L501–L503](ARCHITECTURE.md#L501-L503)
  - [ ] 11.5 Improve settings organization and compatibility — [Architecture L505–L507](ARCHITECTURE.md#L505-L507)
  - [ ] 11.6 Verify Light/Dark/System transitions — [Architecture L509–L511](ARCHITECTURE.md#L509-L511)
  - [ ] 11.7 Ensure complete localization — [Architecture L513–L515](ARCHITECTURE.md#L513-L515)
  - [ ] 11.8 Check accessibility and responsive layout — [Architecture L517–L519](ARCHITECTURE.md#L517-L519)
  - [ ] 11.9 Improve diagnostics and progress UX — [Architecture L521–L523](ARCHITECTURE.md#L521-L523)

### 12. Queue, projects and durable job state (P0)

- [ ] 12.0 Queue, projects and durable job state — [Architecture L525–L529](ARCHITECTURE.md#L525-L529)
  - [ ] 12.1 Validate immutable job snapshots — [Architecture L531–L533](ARCHITECTURE.md#L531-L533)
  - [ ] 12.2 Enforce job state transitions — [Architecture L535–L537](ARCHITECTURE.md#L535-L537)
  - [ ] 12.3 Persist durable job state — [Architecture L539–L541](ARCHITECTURE.md#L539-L541)
  - [ ] 12.4 Preserve project and draft state — [Architecture L543–L545](ARCHITECTURE.md#L543-L545)
  - [ ] 12.5 Bound queue/history resources — [Architecture L547–L549](ARCHITECTURE.md#L547-L549)
  - [ ] 12.6 Handle retry and idempotency — [Architecture L551–L553](ARCHITECTURE.md#L551-L553)
  - [ ] 12.7 Qualify warm worker and repeated generation — [Architecture L555–L557](ARCHITECTURE.md#L555-L557)
  - [ ] 12.8 Ensure cancellation and partial output safety — [Architecture L559–L561](ARCHITECTURE.md#L559-L561)

### 13. Audio library, playback and export (P1)

- [ ] 13.0 Audio library, playback and export — [Architecture L563–L567](ARCHITECTURE.md#L563-L567)
  - [ ] 13.1 Validate library identity and metadata — [Architecture L569–L571](ARCHITECTURE.md#L569-L571)
  - [ ] 13.2 Bound large-library scanning and filtering — [Architecture L573–L575](ARCHITECTURE.md#L573-L575)
  - [ ] 13.3 Qualify playback and output-device switching — [Architecture L577–L579](ARCHITECTURE.md#L577-L579)
  - [ ] 13.4 Validate audio file formats — [Architecture L581–L583](ARCHITECTURE.md#L581-L583)
  - [ ] 13.5 Provide safe export and naming — [Architecture L585–L587](ARCHITECTURE.md#L585-L587)
  - [ ] 13.6 Improve waveform and editing later — [Architecture L589–L591](ARCHITECTURE.md#L589-L591)
  - [ ] 13.7 Integrate YoungLion Music Player later — [Architecture L593–L595](ARCHITECTURE.md#L593-L595)

### 14. Local automation API and CLI (P0)

- [ ] 14.0 Local automation API and CLI — [Architecture L597–L601](ARCHITECTURE.md#L597-L601)
  - [x] 14.1 Document v1 protocol and permissions — baseline: docs/local-api.md — [Architecture L603–L607](ARCHITECTURE.md#L603-L607)
  - [ ] 14.2 Qualify endpoint access across OSes — [Architecture L609–L611](ARCHITECTURE.md#L609-L611)
  - [ ] 14.3 Validate bounded request and response framing — [Architecture L613–L615](ARCHITECTURE.md#L613-L615)
  - [ ] 14.4 Qualify read-only and generation scopes — [Architecture L617–L619](ARCHITECTURE.md#L617-L619)
  - [ ] 14.5 Qualify control and result permissions — [Architecture L621–L623](ARCHITECTURE.md#L621-L623)
  - [ ] 14.6 Verify simultaneous GUI/CLI ownership — [Architecture L625–L627](ARCHITECTURE.md#L625-L627)
  - [ ] 14.7 Validate CLI wait/watch and exit codes — [Architecture L629–L631](ARCHITECTURE.md#L629-L631)
  - [ ] 14.8 Harden paths, limits and idempotency — [Architecture L633–L635](ARCHITECTURE.md#L633-L635)
  - [ ] 14.9 Document language bindings and examples — [Architecture L637–L639](ARCHITECTURE.md#L637-L639)

### 15. MCP and explicit headless operation (P1)

- [ ] 15.0 MCP and explicit headless operation — [Architecture L641–L645](ARCHITECTURE.md#L641-L645)
  - [x] 15.1 Document MCP and headless entrypoints — baseline: README.md; docs/local-api.md — [Architecture L647–L651](ARCHITECTURE.md#L647-L651)
  - [ ] 15.2 Qualify MCP initialize and tool schemas — [Architecture L653–L655](ARCHITECTURE.md#L653-L655)
  - [ ] 15.3 Verify permissions propagate through MCP — [Architecture L657–L659](ARCHITECTURE.md#L657-L659)
  - [ ] 15.4 Test headless lifecycle — [Architecture L661–L663](ARCHITECTURE.md#L661-L663)
  - [ ] 15.5 Requalify real GUI/CLI/MCP generation — [Architecture L665–L667](ARCHITECTURE.md#L665-L667)
  - [ ] 15.6 Qualify host interoperability — [Architecture L669–L671](ARCHITECTURE.md#L669-L671)
  - [ ] 15.7 Consider subscriptions only after need — [Architecture L673–L675](ARCHITECTURE.md#L673-L675)

### 16. Performance measurement and evidence ledger (P0)

- [ ] 16.0 Performance measurement and evidence ledger — [Architecture L677–L681](ARCHITECTURE.md#L677-L681)
  - [x] 16.1 Record historical device suite — baseline: docs/runtime-priorities.md (2026-12-10 full device regression) — [Architecture L683–L687](ARCHITECTURE.md#L683-L687)
  - [ ] 16.2 Build controlled benchmark matrix — [Architecture L689–L691](ARCHITECTURE.md#L689-L691)
  - [ ] 16.3 Measure repeat distributions — [Architecture L693–L695](ARCHITECTURE.md#L693-L695)
  - [ ] 16.4 Measure host resource cost — [Architecture L697–L699](ARCHITECTURE.md#L697-L699)
  - [ ] 16.5 Measure device and transfer cost — [Architecture L701–L703](ARCHITECTURE.md#L701-L703)
  - [ ] 16.6 Measure CPU, I/O and stage attribution — [Architecture L705–L707](ARCHITECTURE.md#L705-L707)
  - [ ] 16.7 Measure desktop responsiveness — [Architecture L709–L711](ARCHITECTURE.md#L709-L711)
  - [ ] 16.8 Qualify audio quality independently — [Architecture L713–L715](ARCHITECTURE.md#L713-L715)
  - [ ] 16.9 Record and redact diagnostic bundles — [Architecture L717–L719](ARCHITECTURE.md#L717-L719)
  - [ ] 16.10 Turn evidence into policy only with review — [Architecture L721–L723](ARCHITECTURE.md#L721-L723)

### 17. Cross-platform acceleration and portability (P0)

- [ ] 17.0 Cross-platform acceleration and portability — [Architecture L725–L729](ARCHITECTURE.md#L725-L729)
  - [x] 17.1 Record current native CI baseline — baseline: https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49031753365 — [Architecture L731–L735](ARCHITECTURE.md#L731-L735)
  - [ ] 17.2 Qualify Linux physical CUDA — [Architecture L737–L739](ARCHITECTURE.md#L737-L739)
  - [ ] 17.3 Qualify Windows physical CUDA — [Architecture L741–L743](ARCHITECTURE.md#L741-L743)
  - [ ] 17.4 Qualify macOS CPU and MPS — [Architecture L745–L747](ARCHITECTURE.md#L745-L747)
  - [ ] 17.5 Qualify portable CPU route — [Architecture L749–L751](ARCHITECTURE.md#L749-L751)
  - [ ] 17.6 Evaluate AMD ROCm — [Architecture L753–L755](ARCHITECTURE.md#L753-L755)
  - [ ] 17.7 Evaluate Intel XPU and other accelerators — [Architecture L757–L759](ARCHITECTURE.md#L757-L759)
  - [ ] 17.8 Test host-probe portability — [Architecture L761–L763](ARCHITECTURE.md#L761-L763)
  - [ ] 17.9 Evaluate additional architecture targets — [Architecture L765–L767](ARCHITECTURE.md#L765-L767)

### 18. Build, compiled payload and CI (P0)

- [ ] 18.0 Build, compiled payload and CI — [Architecture L769–L773](ARCHITECTURE.md#L769-L773)
  - [ ] 18.1 Verify exact revision checkout — [Architecture L775–L777](ARCHITECTURE.md#L775-L777)
  - [ ] 18.2 Qualify native build matrix — [Architecture L779–L781](ARCHITECTURE.md#L779-L781)
  - [ ] 18.3 Qualify source Python tests — [Architecture L783–L785](ARCHITECTURE.md#L783-L785)
  - [ ] 18.4 Qualify compiled first-party backend — [Architecture L787–L789](ARCHITECTURE.md#L787-L789)
  - [ ] 18.5 Verify source vs compiled inference parity — [Architecture L791–L793](ARCHITECTURE.md#L791-L793)
  - [ ] 18.6 Resolve hosted installer/candidate failures — [Architecture L795–L797](ARCHITECTURE.md#L795-L797)
  - [ ] 18.7 Pin and inventory build inputs — [Architecture L799–L801](ARCHITECTURE.md#L799-L801)
  - [ ] 18.8 Add static and regression gates — [Architecture L803–L805](ARCHITECTURE.md#L803-L805)
  - [ ] 18.9 Keep CI and publication independent — [Architecture L807–L809](ARCHITECTURE.md#L807-L809)

### 19. Release integrity, signing and distribution (P0)

- [ ] 19.0 Release integrity, signing and distribution — [Architecture L811–L815](ARCHITECTURE.md#L811-L815)
  - [x] 19.1 Document unreleased version and gate — baseline: releases/release.json; AGENTS.md — [Architecture L817–L821](ARCHITECTURE.md#L817-L821)
  - [ ] 19.2 Collect complete immutable candidate — [Architecture L823–L825](ARCHITECTURE.md#L823-L825)
  - [ ] 19.3 Verify independent signing — [Architecture L827–L829](ARCHITECTURE.md#L827-L829)
  - [ ] 19.4 Qualify platform signing and notarization — [Architecture L831–L833](ARCHITECTURE.md#L831-L833)
  - [ ] 19.5 Qualify signed IFW feed and freshness — [Architecture L835–L837](ARCHITECTURE.md#L835-L837)
  - [ ] 19.6 Test release preflight — [Architecture L839–L841](ARCHITECTURE.md#L839-L841)
  - [ ] 19.7 Qualify package-manager channels separately — [Architecture L843–L845](ARCHITECTURE.md#L843-L845)
  - [ ] 19.8 Keep sandboxed formats deferred — [Architecture L847–L849](ARCHITECTURE.md#L847-L849)
  - [ ] 19.9 Optimize shared package storage — [Architecture L851–L853](ARCHITECTURE.md#L851-L853)
  - [ ] 19.10 Audit license and SBOM — [Architecture L855–L857](ARCHITECTURE.md#L855-L857)
  - [ ] 19.11 Require explicit publication authorization — [Architecture L859–L861](ARCHITECTURE.md#L859-L861)

### 20. Security, privacy and recovery (P0)

- [ ] 20.0 Security, privacy and recovery — [Architecture L863–L867](ARCHITECTURE.md#L863-L867)
  - [ ] 20.1 Threat-model external Python and ACE source — [Architecture L869–L871](ARCHITECTURE.md#L869-L871)
  - [ ] 20.2 Constrain file and subprocess ownership — [Architecture L873–L875](ARCHITECTURE.md#L873-L875)
  - [ ] 20.3 Validate untrusted model and media metadata — [Architecture L877–L879](ARCHITECTURE.md#L877-L879)
  - [ ] 20.4 Protect local automation endpoints — [Architecture L881–L883](ARCHITECTURE.md#L881-L883)
  - [ ] 20.5 Keep credentials and diagnostics private — [Architecture L885–L887](ARCHITECTURE.md#L885-L887)
  - [ ] 20.6 Fault-inject recovery boundaries — [Architecture L889–L891](ARCHITECTURE.md#L889-L891)
  - [ ] 20.7 Review dependency and update risks — [Architecture L893–L895](ARCHITECTURE.md#L893-L895)

### 21. Post-release product and engine roadmap (P2)

- [ ] 21.0 Post-release product and engine roadmap — [Architecture L897–L901](ARCHITECTURE.md#L897-L901)
  - [ ] 21.1 Define v0.1.x stability backlog — [Architecture L903–L905](ARCHITECTURE.md#L903-L905)
  - [ ] 21.2 Define future v0.2 scope — [Architecture L907–L909](ARCHITECTURE.md#L907-L909)
  - [ ] 21.3 Evaluate BF16/FP8/INT8/INT4 — [Architecture L911–L913](ARCHITECTURE.md#L911-L913)
  - [ ] 21.4 Evaluate native inference and alternative adapters — [Architecture L915–L917](ARCHITECTURE.md#L915-L917)
  - [ ] 21.5 Evaluate process isolation and bounded parallel work — [Architecture L919–L921](ARCHITECTURE.md#L919-L921)
  - [ ] 21.6 Evaluate advanced music/audio workflows — [Architecture L923–L925](ARCHITECTURE.md#L923-L925)
  - [ ] 21.7 Keep optional ecosystem integration — [Architecture L927–L929](ARCHITECTURE.md#L927-L929)
  - [ ] 21.8 Define beta/1.0 quality gates — [Architecture L931–L933](ARCHITECTURE.md#L931-L933)

### 22. Verification, governance and agent workflow (P0)

- [ ] 22.0 Verification, governance and agent workflow — [Architecture L935–L939](ARCHITECTURE.md#L935-L939)
  - [x] 22.1 Preserve product and owner rules — baseline: AGENTS.md; README.md — [Architecture L941–L945](ARCHITECTURE.md#L941-L945)
  - [ ] 22.2 Maintain exact architecture references — [Architecture L947–L949](ARCHITECTURE.md#L947-L949)
  - [ ] 22.3 Reconcile open issue and ledger sources — [Architecture L951–L953](ARCHITECTURE.md#L951-L953)
  - [ ] 22.4 Separate historical and current evidence — [Architecture L955–L957](ARCHITECTURE.md#L955-L957)
  - [ ] 22.5 Maintain fixed validation output root — [Architecture L959–L961](ARCHITECTURE.md#L959-L961)
  - [ ] 22.6 Enforce release feature freeze — [Architecture L963–L965](ARCHITECTURE.md#L963-L965)
  - [ ] 22.7 Maintain incremental commits and review — [Architecture L967–L969](ARCHITECTURE.md#L967-L969)
  - [ ] 22.8 End each development conversation with runtime priorities — [Architecture L971–L973](ARCHITECTURE.md#L971-L973)

## Issue coverage and evidence maintenance

GitHub returned zero open issues on 2026-12-13. Reconcile on each planning refresh; link new issue IDs to relevant leaves without renumbering. No issue mutation is implied.

Record new results in docs/runtime-priorities.md (measurements and open work), docs/release-readiness.md (exact release gates) and the relevant brief. Keep validation output under gpu-validation, with per-run subdirectories. Only evidence changes status.
