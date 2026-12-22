# AUTOMATION_TEST_PLAN.md -- E2E risk, control and test plan (FMEA + control plan + V-model)

_Rewritten 2026-10-09 (replaces the first version of this file, kept in git history). Scope: the whole chain from an agency's request in the Relinx CRM to the agency seeing a satisfactory video inside Relinx. Living document: every incident, test round or new finding adds/changes rows. Status words are honest: VERIFIED (date, how), Verified (fn) = function test only, Open, Exists, untested = code found but no contract test yet. The S/O/D ratings below are a **baseline proposed by Claude from project evidence and must be reviewed by Michele (and S by Relinx)**; they are not measured data._

## 0. How the three tools fit together
- **V-model (section 3)** gives the structure: what the system must do (requirements) on the left, the test level that proves each requirement on the right. Nothing is tested without a requirement; no requirement without a test.
- **FMEA (section 4)** says what can go wrong at each step of the E2E chain, how bad, how likely, how detectable, and what we already do. It decides WHERE the tests go and WHAT to fix first.
- **Control plan (section 5)** is the run-time version for production and for the pilot: what is measured, how often, with which limit, and what happens when it is out of limit.
Traceability: Requirement R -> FMEA rows F -> test T (catalogue in Appendix T) -> status.

## 1. End-to-end process map (what "E2E" means here)
| Step | What happens | Owner | Interface / evidence |
|---|---|---|---|
| P1 | Agency user asks for a video in the Relinx CRM (on demand, Italian) | Relinx | Relinx UI |
| P2 | Relinx builds the request: >=6 photos as signed URLs (3-day expiry), description, per-photo category, `external_ref`, `callback_url` + token | Relinx | `POST /v1/videos` |
| P3 | We authenticate (Bearer key), resolve agency, check 2/24h limit, check idempotency, answer `queued` at once | PVS | HTTP response |
| P4 | Background build: download photos, AI narration, captions, vision QC -> job stays `draft` | PVS | job state |
| P5 | Human review of scenes/narration, then start of generation | Operator | library / API |
| P6 | Generation: watermark, enhance, TTS, clips (Luma/fal/Veo), vision QC | PVS | pipeline |
| P7 | QC gate (`awaiting_approval`), operator approves or reworks (caps) | Operator | QC panel |
| P8 | Final assembly | PVS | final mp4 |
| P9 | Release by operator -> `completed` webhook (signed if secret set) | Operator/PVS | webhook |
| P10 | Relinx receives webhook and re-fetches status | Relinx | `GET /v1/videos/{id}` (exists) |
| P11 | Relinx fetches/streams the video and shows it in the CRM | Relinx/PVS | `video_url` -> `/v1/videos/{id}/download` (exists; auth/expiry to agree) |
| P12 | Agency watches: video is satisfactory (quality, voice, accuracy, logo) | Agency | feedback |
Cross-cutting (X): server/infra, restarts, disk, backups, provider balances and cost, notifications, operator availability, security/legal, test hygiene.

## 2. Requirements (left side of the V)
Targets marked (proposed) need agreement with Relinx; numbers are not facts.
| ID | Requirement | Target | FMEA | Test levels |
|---|---|---|---|---|
| R01 | Valid request accepted and acknowledged `queued` quickly | <= 5 s (proposed) | F01 F49 | Integration, System |
| R02 | One job per `external_ref`; retries never create or charge twice | 0 duplicates | F01 F50 | Integration, System |
| R03 | Photos are persisted at request time | 100% | F03 | Integration |
| R04 | Status of any job retrievable by partner with correct mapping | `GET /v1/videos/{id}` | F34 | Integration, Acceptance |
| R05 | Finished video retrievable by Relinx with partner auth, for an agreed time | >= 30 days (proposed) | F35 F36 F37 | Integration, Acceptance |
| R06 | Completion/failure webhook delivered, signed, retried | delivery >= 99% (proposed) | F32 F33 F31 | Integration, System |
| R07 | Turnaround request->completed | machine time <= 20 min; with human review <= 4 working hours (proposed; Relinx wants faster than ~1 day) | F10 F31 F44 | System, Acceptance |
| R08 | Video quality and accuracy accepted by the agency | >= 90% accepted without rework in pilot (proposed) | F07 F16 F18 F19 F38 | Acceptance |
| R09 | No job lost or silently wrong across restart/crash/rework | 0 | F09 F12 F25 F42 F48 | Component, System |
| R10 | Cost per video within ceiling, recorded once | ceiling TBD after ledger (backlog 57) | F14 F15 F20 F24 F47 | Component, System |
| R11 | Operator informed within minutes of any needs-human state, once | <= 5 min, 1 notification | F10 F23 F45 | Component, System |
| R12 | Capacity: expected daily volume handled without loss | >= 20 requests/day (Phase B), later 100+ | F21 F22 | System |
| R13 | Legal/privacy: processors documented, AI label agreed, HTTPS | before pilot | F06 F39 F40 | Review |
| R14 | Output playable in Relinx player | verified on their staging | F30 F37 | Acceptance |
| R15 | Test activity never contaminates production | 0 | F46 | System |

## 3. V-model test levels (right side of the V)
| Level | Verifies | Where / how | Entry | Exit |
|---|---|---|---|---|
| L1 Component | single functions (cost, recovery, rework policy, cascade, UI predicates) | free fakes, ast/real functions, `test_stageN.py`; commit only on ALL PASS | code written | ALL PASS |
| L2 Integration | our API against the partner contract (schema, auth, idempotency, status, webhook, download) | Phase A simulator [SIM] on a staging/fake-provider instance | L1 done; contract written | contract tests PASS |
| L3 System | whole pipeline under failure: restart, provider errors, rework, load, disk, backup restore | Phase A with fake providers, then small real runs (budget) | L2 done | all `ACT` rows have a PASS test |
| L4 Acceptance | real Relinx requests, real photos, human judgement of the result in Relinx | Phase 1 (30 listings, internal) -> Phase B (window, ~20 requests) -> GIAL pilot (5-10) | L3 done, go/no-go gate G3 | exit criteria G4 |
Companion documents: QUALITY_CRITERIA.md (what a finished video must satisfy, release rule) and RELINX_QUESTIONS.md (questions to agree with Relinx). Test already run (2026-10-08/09): L1 stages 1-4b (all PASS); L3 live: resume (A2), rework cap refusal + banner + Risolto (B2, B5, H1 push once). L2 and most of L3 still to do.

### Gates
- **G1 (before Phase A)**: simulator + fake-provider switch built (off by default, refuses to run in production); R04/R05 endpoints exist (confirmed 2026-10-09) and have a contract test.
- **G2 (before Phase 1 on real listings)**: every FMEA row with S>=9 has an owner and either a control or an accepted risk written here; HTTPS decision made; balances topped up; spend cap set.
- **G3 (before Phase B window)**: all `ACT` rows closed or accepted by Michele in writing; L2 contract tests PASS; restore test PASS; real partner key issued and tested; stop rule agreed.
- **G4 (before GIAL pilot)**: Phase B exit criteria met (section 6); open S>=8 items none; quality release rule in QUALITY_CRITERIA.md applied to every video.
- **G5 (go/no-go to paid / more agencies, early December)**: pilot KPIs and agency feedback reviewed.

## 4. FMEA
Scales (1-10). **S** severity: 10 = agency/Relinx cannot get or see the video, or legal/safety harm; 9 = misleading/unsafe content delivered or data/money lost at scale; 8 = failure invisible to us, relationship damage; 7 = visible delay/rework or large cost; 6 = noticeable but recoverable; <=5 = minor. **O** occurrence: 10 = nearly every job, 7 = weekly, 5 = monthly, 3 = rare, 1 = practically never (use real counts from the pilot as soon as available). **D** detection: 1 = automatic and certain before impact, 5 = operator would likely notice, 8-10 = found only by the agency or never. **RPN = S x O x D.** Level `ACT` = S>=9 or RPN>=100 (action mandatory before gate); `watch` = RPN 60-99; `ok` otherwise. Sorted by severity then RPN. 53 failure modes, 36 at level ACT.

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action / test | Status | Level |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F35 | P11 | Video cannot be opened from the CRM: download needs partner auth, link expiry/streaming/range unknown | Agency cannot watch the video in Relinx | video_url = https://api.propertyvideostudioai.com/v1/videos/{id}/download exists; how a browser/player authenticates and how long it lives is unknown | 10 | 4 | 5 | 200 | Download endpoint exists | Contract test with partner key and with Relinx's real player; agree URL lifetime and auth model (Q-B) | Exists, untested | ACT |
| F40 | X | Photos with people/plates/personal data sent to US providers without DPA | GDPR exposure | No DPA, no review | 9 | 4 | 8 | 288 | Relinx holds agency release (belief) | DPA/GDPR review, document processors | Open | ACT |
| F16 | P6 | AI video artifacts: warped walls, invented objects, people, bad camera move | Unusable or misleading video | Generative model limits | 9 | 5 | 6 | 270 | Vision QC (Florence caption diff = weak) + human QC gate | Agent-based QC; acceptance rubric; audit sample | Open | ACT |
| F41 | X | Server down or process dead (manual start, no uptime monitor) | All requests fail unnoticed | screen+start.sh, no watchdog | 9 | 4 | 7 | 252 | None | External uptime monitor + auto-restart (T-A7, T-H3). 2026-12-09 volume: service under systemd, to evaluate after the volume tests (T-V3 NOT RUN). | Open | ACT |
| F07 | P4 | AI narration invents or distorts facts (rooms, size, price, claims) | Misleading listing video seen by agency/buyers | LLM generation from description | 9 | 4 | 6 | 216 | Human review before generation | Automated fact check vs description (numbers, rooms); sample audit | Open | ACT |
| F34 | P10 | GET /v1/videos/{id} returns wrong state or fields (Relinx re-fetches status) | Relinx shows wrong state | Endpoint exists (grep 2026-10-09: GET /v1/videos/{id} and list); contract not tested | 9 | 3 | 4 | 108 | Endpoint + status mapping exist | Contract test: every internal state -> expected external state, incl. needs_operator/interrupted | Exists, untested | ACT |
| F46 | X | Test traffic pollutes production (zz_ jobs, fake-provider flag left on, test callbacks) | Wrong KPIs or fake videos delivered | Missing guard | 9 | 2 | 6 | 108 | Test naming convention | Fake flag refuses to run in production; KPI filter | Open | ACT |
| F43 | X | Secrets leaked (public repo) | Account takeover, spend | Commit mistake | 9 | 2 | 5 | 90 | .env gitignored | Periodic secret scan | Control exists | ACT |
| F42 | X | Job data lost (rm -rf on jobs/ happened 2026-07-16) | Videos/clips lost | Human/command error | 9 | 2 | 3 | 54 | Absolute rule, nightly backup 30d | Restore test T-G5. 2026-12-09 volume: backup off the server, to evaluate (NOT RUN). | Partly | ACT |
| F38 | P12 | Agency finds video unsatisfactory (quality, voice, framing, accuracy) | Pilot judged a failure | Quality variance, subjective | 8 | 5 | 9 | 360 | Human QC before release | Acceptance rubric, agency feedback form, audit sample | Open | ACT |
| F44 | X | Operator unavailable (solo operator, bus factor) | No reviews/approvals, SLA missed | One person | 8 | 5 | 5 | 200 | Notifications to phone | Handover tiers, remote operator Nov-Dec | Open | ACT |
| F32 | P9 | Webhook delivery fails (Relinx down/5xx/timeout); no retry policy | Relinx unaware of completion | No retry defined | 8 | 4 | 6 | 192 | Relinx re-fetches status (if API exists, see F34) | Retry with backoff + log of deliveries (T-E8) | Open | ACT |
| F39 | P12 | AI-generated label / watermark policy conflict | Legal or brand issue | No legal check yet | 8 | 3 | 8 | 192 | Watermark present | Legal check; per-partner label setting | Open | ACT |
| F21 | P6 | Disk fills (22MB clips, duplicate copies, many jobs) | Jobs fail, server unstable | No disk alert; duplicate clip names | 8 | 3 | 7 | 168 | Nightly backup only | Disk alert; naming cleanup (backlog 59). 2026-12-09 volume: T-V3 measures disk under 50/200 requests; retention-time table to evaluate (NOT RUN). | Open | ACT |
| F37 | P11 | Relinx re-host/embed fails (size, codec, headers, CORS) | Not playable in CRM | Player constraints unknown | 8 | 3 | 7 | 168 | None | Ask Relinx for player specs; test with their staging | Open | ACT |
| F31 | P9 | Operator forgets to release; completed webhook never fires | Relinx waits forever | Manual release gate, no UI button | 8 | 4 | 5 | 160 | None | Release SLA alert; button | Open | ACT |
| F47 | X | No global spend cap; runaway loop | Large unplanned cost | No cap | 8 | 3 | 6 | 144 | Per-job caps only | Daily/monthly spend cap + alert. 2026-12-09 volume: daily and monthly spend cap per partner, to evaluate after T-V1..T-V3 (NOT RUN). | Open | ACT |
| F09 | P4 | Background builder crashes silently | Job stuck `queued`/`draft` forever, Relinx waits | Unhandled error in BackgroundTasks | 8 | 3 | 4 | 96 | Failure webhooks at 3 paths; startup recovery | Watchdog: alert if queued/draft older than N min | Partly | watch |
| F28 | P8 | Assembly fails (ffmpeg/moviepy) | No final video | Corrupt clip, codec | 8 | 3 | 3 | 72 | Fallback in unified assembly; failure webhook | T-A, T-D with corrupt clip | Control exists | watch |
| F48 | P3-P4 | Partner job left `queued` by a restart before builder ran | Job lost | Background task not durable | 8 | 3 | 3 | 72 | Startup recovery: failed + webhook (fn-tested) | Live restart test T-A5 | Verified (fn) | watch |
| F04 | P3 | Partner key missing/deactivated/not issued for the real Relinx account | Every request rejected | Key management | 8 | 2 | 2 | 32 | Hashed keys, deactivation tested | Checklist before window: real key issued, tested | Open | ok |
| F11 | P5,P7 | Operator approves a bad scene/narration | Bad video delivered | Human error, fatigue at volume | 7 | 3 | 8 | 168 | QC panel shows flags | Review checklist; random second-look sample | Open | ACT |
| F14 | P6 | Provider credit/key exhausted mid-batch (Anthropic card, ElevenLabs renewal 13 Oct, fal, Luma) | Batch fails, several jobs stop | No balance monitoring | 7 | 4 | 6 | 168 | None | Balance alerts + pre-window top-up checklist | Open | ACT |
| F45 | X | Notification channel fails (ntfy/email) | Operator not informed | Third-party outage | 7 | 3 | 8 | 168 | Multi-topic best-effort (push verified) | Heartbeat/test ping daily; email count check | Partly | ACT |
| F52 | P4,P6 | A new language is enabled without its golden set or a native-level reviewer (language parameter exists, only Italian live) | Wrong voice/format/pronunciation reaches agencies | Language-general design, no per-language acceptance | 7 | 3 | 7 | 147 | Only Italian enabled | Rule: a language is supported only after golden set + native reviewer sign-off | Planned | ACT |
| F22 | P6 | Many simultaneous jobs exhaust CPU/RAM or provider rate limits | Slow/failed jobs | No confirmed queue/semaphore | 7 | 4 | 5 | 140 | Per-IP rate limiter only | Load test T-G1..G4; add concurrency limit. 2026-12-09 volume: T-V1 phase timing, T-V2 provider limits and 429s, T-V3 load 50/200 on the fake instance (NOT RUN); then a parallelism cap per partner. | Open | ACT |
| F29 | P8 | Audio/video desync or double padding | Voice cut/early | Two padding mechanisms (fixed) | 7 | 3 | 6 | 126 | Buffer tests (July) | One sentence per scene (backlog 54); sync check | Partly | ACT |
| F36 | P11 | Video URL expires, file moved or removed; slow download over http | Broken video later | Retention/backup/clean-up | 7 | 3 | 6 | 126 | Nightly backup | Retention rule + link check job | Open | ACT |
| F03 | P2-P4 | Signed photo URL (3-day expiry) expired before we download | Photos missing, job fails or uses wrong set | Queue delay, restart, retry days later | 7 | 3 | 5 | 105 | None documented; originals not all saved (backlog 49) | Persist photos at request time; test with expired URL [SIM] | Open | ACT |
| F18 | P6 | Wrong/missing agency logo or watermark (earlier black box; advertising other firms) | Brand problem for agency/Relinx | Logo config per agency | 7 | 3 | 5 | 105 | Logo normalisation; black-box fixed | Per-agency logo check in acceptance | Partly | ACT |
| F24 | P7 | Repeated reworks burn money | Cost overrun | Operator/automation loop | 7 | 4 | 3 | 84 | Caps per scene/rounds, needs_operator (verified live) | Cost cap value after ledger fix | Verified | watch |
| F25 | P7 | Rework interrupted looks like clean done | Old video delivered as new | Restart during rework | 7 | 3 | 3 | 63 | rework_in_progress marker + recovery (function-tested) | T-A4 live | Verified (fn) | watch |
| F19 | P6 | Voice not acceptable (news-anchor tone) | Agency dislikes video | Voice choice | 6 | 5 | 8 | 240 | Voice selectable | Voice acceptance in pilot; collect feedback | Open | ACT |
| F10 | P5 | Pre-generation review is a bottleneck or forgotten (release has no UI button) | Turnaround > 24h; Relinx wants faster | Single human, manual gate | 6 | 7 | 4 | 168 | Notification on new partner job | SLA timer + banner for draft jobs + release button; define turnaround target | Open | ACT |
| F53 | P5,P7,P12 | Single-reviewer bias or reviewer disagreement (Michele alone; criteria read differently) | Inconsistent releases, defects missed | Small team | 6 | 4 | 7 | 168 | Reviewers decided 2026-10-09: internal phase Michele + Relinx contact; pilot Michele + agency | Common rubric, calibration on 5 videos, record disagreements | Planned | ACT |
| F08 | P4 | Narration longer than scene durations / overflow | Audio cut or clip too long | Text length vs 5-9s clips | 6 | 5 | 5 | 150 | Duration from audio length; overflow warning not built (task 8) | Warning + test with long descriptions (T-D8) | Open | ACT |
| F51 | P6,P12 | AI label light grey is illegible on bright walls, or missing in some scenes | Label requirement not met; agency/legal issue | Light grey text-only English label over variable backgrounds (decision 2026-10-09) | 6 | 5 | 4 | 120 | None yet (watermark change not built) | No shadow (decision 2026-10-09: it could become a problem), so the contrast check on frames (Q31) is the only safeguard; test on bright and dark photos; if contrast fails, choose a darker grey or another position with Michele. O may need re-scoring (up) after the first real frames | Open | ACT |
| F13 | P6 | Provider timeout/failure (fal, Luma, Google TTS) | Scene missing | Provider outage | 6 | 6 | 3 | 108 | Cascade; scene marked failed; operator notified | T-C4 [SIM] | Control exists | ACT |
| F27 | P7 | Cap bypassed because scene ids regenerate | Cap does not protect | Non-standard ids; ensure_scene_ids | 6 | 3 | 6 | 108 | Round cap still applies | Test with real job ids (T-B12); count only non-empty requests (T-B11) | Open | ACT |
| F20 | P6-P7 | Cost per job above plan (cascade, resume pay twice, reworks, wrong constants) | Margin lost, no true cost known | Duplicated logic, FX/Luma constants (backlog 57) | 6 | 4 | 4 | 96 | Cost at QC gate (stage 3), rework caps (stage 4) | Ledger fix; cost per job KPI; T-F1..F5 | Partly | watch |
| F33 | P9 | Webhook unsigned (secret unset), replay or spoof | False completion/failure injected | WEBHOOK_SIGNING_SECRET unset | 6 | 2 | 8 | 96 | Callback token per request (Relinx side) | Set secret; agree verification with Relinx. 2026-12-13 (block 250): a secret PER PARTNER, created with every new partner (set_webhook_secret for an existing one); X-PVS-Timestamp + X-PVS-Signature v1 (HMAC of timestamp.body; replay refused by the partner after 5 min); partners without a secret (Relinx) unchanged | Open for Relinx (no secret, by choice); closed for new partners (test_partner_webhook PW21-PW29, fake e2e E5s) | watch |
| F49 | P2 | Relinx changes payload fields/values (contract drift) | Requests fail or mis-map | No contract tests; schema undocumented | 6 | 4 | 4 | 96 | None | Publish schema; contract tests in simulator | Open | watch |
| F12 | P6 | Server restart/crash mid-generation | Job interrupted, work/cost lost | Deploy, OOM, VPS reboot | 6 | 5 | 3 | 90 | Orphan recovery + Riprendi reuses valid work (verified live) | T-A1..A4; auto-restart (T-A7). 2026-12-09 volume: run the service under systemd (to evaluate after the volume tests); T-V3 checks the invariants under load (NOT RUN). | Verified | watch |
| F30 | P8 | Output orientation/format not what Relinx player expects | Black bars / unplayable | Portrait vs landscape, codec | 6 | 3 | 5 | 90 | output_format inherited | Test in Relinx player (T-E9) | Open | watch |
| F01 | P2-P3 | Relinx client times out and retries; each retry creates a new job | Duplicate jobs, double cost, rate limit eaten | Synchronous work in POST (happened live 2026-10-02: 4 retries) | 6 | 3 | 4 | 72 | Immediate `queued` return; idempotency on partner_id+external_ref (fixed) | T-E2 + [SIM] retry storm with timeouts | Fixed, retest | watch |
| F06 | P3,P9 | API domain/TLS not verified end to end; operator UI is still plain http on IP:8000 | Relinx blocks, tampering, expired certificate | Partner URLs already use api.propertyvideostudioai.com; certificate validity/renewal and http->https not checked; UI on IP | 6 | 3 | 3 | 54 | Domain in use for partner URLs | Check certificate + auto-renew + redirect; decide UI access (domain or VPN) | Partly | ok |
| F26 | P7 | UI shows wrong state (phantom 2nd scene saved; progress panel after refusal) | Operator confusion, paid generation of a bogus scene | UI state bugs (found live 2026-10-09) | 5 | 4 | 6 | 120 | None | Fix UI; test T-B12 | Open | ACT |
| F50 | P4 | Real listing from non-GIAL agency has unusual data (few rooms, long text, other language) | Failure or poor video | Data variability | 5 | 6 | 4 | 120 | Failure paths | Phase 1: 30 listings, 10 hard (T-D) | Planned | ACT |
| F17 | P6 | Photo category/order wrong (kitchen shown as bedroom) | Confusing video, wrong captions | Relinx category mapping, scene ordering | 5 | 4 | 5 | 100 | Per-photo category field | Contract test on categories | Open | ACT |
| F02 | P2 | Fewer than 6 usable photos / corrupt files | Job fails; agency gets nothing | Agency data quality | 5 | 5 | 3 | 75 | Clear 'not enough photos' error + failed webhook | T-D4, T-D9 on real Relinx data | Control exists | watch |
| F23 | P7 | QC flags nearly everything | No real automation, operator overloaded | Strict thresholds | 5 | 6 | 2 | 60 | Banner + counts | Track flag rate KPI | Control exists | watch |
| F15 | P6 | Luma rejects input (400/422) and we escalate to pricier model; or accepts then fails | Cost spike for a bad photo | Cascade design | 5 | 3 | 3 | 45 | No Veo/LTX after 400/422 (stage 4b, verified) | Luma accept-then-fail still cascades: gather data (T-C3) | Partly | ok |
| F05 | P3 | 2/24h per-agency limit blocks legitimate pilot/test traffic | 429s, Relinx UI shows errors | Pilot limit | 4 | 6 | 2 | 48 | Relinx handles 429 | Raise limit for test agency; test 429 path. 2026-12-09 volume: agency limit configurable per partner, to evaluate after the volume tests (NOT RUN). | Open | ok |
| F54 | P4,P7 | UI shows stale or duplicated scene cards when a job is opened (previous job's cards copied over the loaded values; two overlapping editJob() calls push into the same file list -> 9-12 cards for 6 scenes, repeated photos, wrong room labels) | Operator reviews and may save a wrong video; false alarms on good jobs | editJob() wrote shared global state; no sequence guard (found 2026-10-12) | 7 | 6 | 5 | 210 | Fix 69c3af2 (cards emptied) + this commit (sequence token, data built locally) | T-B12 + node race test (control reproduces 12 cards on old code, 6 on new); live re-check on Via Giulia v5 pending | Fixed, live check pending | ACT |
| F55 | P4 | Scraped photo URL truncated (".../image/<id>/", 404) or resolution upgrade returns 403 on GET | Job creation fails (422) or photo missing | Page reader output; CDN HEAD ok but GET 403 | 6 | 5 | 3 | 90 | Shared fetch with fallback to original URL, URL normalisation, selection_report (commits 0dcc5ad, 0bdd62d); tests 29+11 PASS | Real listings Via Giulia and Euclide created with 6 scenes in server log | Verified | watch |
| F56 | P4 | Page-read photo categories are unstable between readings (living 4 -> 1, exterior 0 -> 2) and sometimes wrong (kitchen as exterior) | Wrong rooms in the video, wrong captions/camera | Non-deterministic page reading | 6 | 8 | 6 | 288 | Selection report shows what was used; manual review | Superseded 2026-10-12 night by A+: interior labels kept, vision only on exterior/outdoor candidates (shared function); then re-run the same listings twice and compare | Built, not run live | ACT |
| F57 | P4,P5 | Narration length measured twice with different results (scraper 22.3 s vs UI 29.5 s) | UI message "video esteso a N s", planned scene count does not match audio | Two TTS/duration implementations (architecture discipline) | 5 | 8 | 4 | 160 | UI extends duration | Package 2: one shared implementation (decision pending) | Open | ACT |
| F58 | P4 | "&" (and similar characters) in agency names break TTS | Narration fails or mispronounced | Unsanitised text to TTS | 6 | 4 | 3 | 72 | Sanitiser, test_tts_sanitize 9 PASS | Keep test in suite | Verified | watch |
| F59 | P4,P7 | "Genera voiceover" calls draft/resync, which can overwrite server job data with the UI state | Good job data replaced by stale UI values | resync trusts the UI | 7 | 3 | 6 | 126 | UI cause fixed (F54); server-side guard postponed | Decide server guard after F54 live check | Open | ACT |
| F60 | P4 | Standard-video acceptance rule (>=5 usable photos AND >=4 environment types) rejects a listing a human would accept, or accepts a weak one | Lost video for a good listing, or a poor video produced | Rule is a proposal to be tested (Michele 2026-10-12); category labels still unstable (F56) | 5 | 4 | 4 | 80 | Rejection happens before narration/TTS cost; reason + counts stored in the job (failure_code, failure_reason, selection_report.acceptance) | Run the ~30 real listings (Phase 1), list every rejection and judge it; tune thresholds only on that evidence | Built, not run live | watch |
| F62 | P4 | New listing site (annunci.getrix.it) read by the generic page reader: photo paths missing, relative, thumbnails only, or wrong categories (no captions) | Job with 0 or low-quality photos, or wrong scene order | Site never tested; paths are relative; no captions | 5 | 5 | 3 | 75 | Domain allow-list (other sites still refused); URLs made absolute; _hd verified by HEAD; human review of scenes before any paid generation | Run the real page once and review the chosen photos (unit tests G1-G7 PASS) | Run live 2026-10-15: page reader returned 0 photos (FAILED); adapter not built by decision; handled by a one-off manual vision test | watch |
| F63 | P5 | Scene durations over-estimated: narration buffer counted twice (scene allowance + blank frames), extension given to the first scene | Longer/more expensive Luma video than needed, dead air at the end, pictures out of sync with the narration | Rule differed between narration.py, assembly and ui.html | 3 | 5 | 3 | 45 | One rule now in narration.py + assembly + ui.html; extra seconds on the last scene | test_narration_durations.py 13 PASS (sandbox); a real generation after the change is NOT yet run; URL workflow derivation (listing_scraper.py) still on the old inside-the-scenes model | Built, not run live | watch |
| F64 | P5 | Luma invents a person in a mirror (bathroom) | Unusable scene, repeated paid redo | Mirror was already in the photo, rule only forbade new mirrors | 3 | 4 | 4 | 48 | Mirror/reflection rule added to the single Luma rules constant | test_prompt_rules.py 5 PASS (source-level); NOT verified on a real clip | Built, not run live | watch |
| F65 | P5 | Narration not synchronised with the pictures / length unpredictable (Luma) | Sentence about a room spoken while another room is shown; silence or overrun at the end | Durations estimated, scenes extended, pauses fixed | 3 | 4 | 4 | 48 | plan_sentence_sync adds pauses so sentences start on scene cuts; scenes fixed at 5 s; overrun above 2 s is refused with a shorten message | test_narration_sync.py 22 PASS (sandbox; audio part with a pydub stand-in); NOT verified on a real generation | Built, not run live | watch |
| F66 | P5 | URL/Relinx narration built by a different mechanism than the manual one (whole-text TTS, buffers counted inside the scenes, band 24-28 s) | Automated videos with speech not aligned to the pictures, wasted seconds, last words cut by the safety trim | Duplicate implementation of the narration/duration logic (architecture discipline) | 3 | 4 | 4 | 48 | URL, Relinx and manual now share narration.synthesize_sentences/assemble_narration and the same constants (MAX_OVERFLOW_SECS, TOO_SHORT_THRESHOLD_SECS) | test_standard_3b 32 PASS, test_package1 26 PASS (sandbox, stand-in audio); NOT verified on a real URL job | Built, not run live | watch |
| F67 | P5 | Direct Luma refused (402 credits/budget) and the code switches silently to fal.ai Ray 2 / Veo | Unplanned cost (USD 2.00 per clip vs 1.20 direct; USD 20 invoice 2026-10-15), different quality, nobody informed | Silent fallback cascade; no balance check; no per-clip record of the model | 6 | 6 | 7 | 252 | Patch A: per-clip model sidecar, `fal_usage` in the job API, red UI banner, `FAL_FALLBACK_ENABLED` switch; Michele sets Luma auto-reload threshold/amount | test_clip_provenance 28 PASS, test_fake_video_cascade 13 PASS (sandbox); deployed f690d99; live 2026-10-22: real rework on direct Luma OK; banner on a real fallback NOT verified | Deployed, partly verified | ACT |
| F68 | P5 | Per-scene narration states something the listing does not support (number, feature, floor, price) | A false claim spoken in a video sent to customers | Claude writes the text; the fact check is a heuristic, not a proof; a photo's floor is unknown | 6 | 4 | 5 | 120 | scene_script fact check, 3 attempts (Patch D) then single-text fallback, `narration_mode` in the job; a person listens to the first real jobs | test_scene_script 75 PASS (sandbox, fake Claude/TTS); REAL TEST 2026-10-22 job 4374ebc4: script rejected twice on word counts (15-16 vs 14), single-text fallback used; Patch D (soft margin, 3 attempts) built, NOT deployed; deployed b5d2cdc | Deployed; real test FAILED on word limit, fix not deployed | ACT |
| F69 | P5 | Rework state, clip length or cost differ between the three rework paths (twin scene entries and a stale 'reject' in the library; rework clip 4-8 s vs 6-20 s; cost recorded in 4 copies) | Library shows a rejected scene that was already redone; a rework clip shorter than its voiceover; rework cost not matching what was spent | Three parallel copies of the same steps in api_server.py, fixed one at a time; status matched by scene_id while entries only have an index | 5 | 4 | 5 | 100 | ONE engine scene_rework.redo_scenes behind all rework entry points (api_server `_run_redo`), one clip-length rule, one cost record; rework budget and lock unchanged | test_scene_rework 65 PASS + 14 other suites (sandbox, fakes); api_server.py not importable in the sandbox (source/name check only); NOT run on a real rework; deployed 2041128 2026-10-22 (restart, no Traceback) | Deployed, not verified on a real rework | ACT |

**FMEA rules**: re-rate a row after each action (new O/D); add a row after every incident, bug or test failure; review the whole table at each gate and at the checkpoint; never delete a row, mark it closed with date and evidence.

## 5. Control plan (production and pilot)
| Process step | Characteristic | Spec / limit | Measure / detection | Frequency / sample | Reaction plan | Owner |
|---|---|---|---|---|---|---|
| P2-P3 | Ack time of `POST /v1/videos` | <= 5 s | server log | every request | investigate if p95 > 5 s | Tech |
| P3 | Duplicate external_ref | 0 new jobs | idempotency log | every request | check retry handling | Tech |
| P4 | Photos persisted | 100% on disk before queue ack | file count vs request | every job | fail job with clear reason | Tech |
| P4-P5 | Draft/queued age | < 30 min machine, < 4 h human (proposed) | job list age | continuous, alert | notify operator, escalate to Michele | Operator |
| P5 | Narration vs description | no invented number/room | checklist + automated check | 100% in pilot, sample later | edit or reject | Operator |
| P6 | Provider call outcome and model used | no Veo/LTX on 400/422 | log `model_used` | every clip | stop scene, needs_operator | Tech |
| P6 | Cost per job | <= ceiling (TBD) | cost_actual vs estimate | every job | stop rule: >2x estimate pauses requests | Michele |
| P6 | Provider balances | above 7 days of expected use | balance check / alert | daily | top up | Michele |
| P6 | Disk free | > 30% | df | daily + alert | clean/extend | Tech |
| P7 | QC flag rate | < 40% of scenes (proposed) | counts | per day | review thresholds | Tech |
| P7 | Rework per scene / rounds | <= 2 / <= 3 | rework_policy | every rework | needs_operator + one notification | Operator |
| P8 | Final video valid | ffprobe duration > 0, expected orientation | ffprobe | every job | rebuild assembly | Tech |
| P9 | Release lag | < 4 h after QC (proposed) | time between awaiting_approval/done and release | every job | alert operator | Operator |
| P9 | Webhook delivery | 2xx within retry window | delivery log | every event | retry, then alert | Tech |
| P10-P11 | Partner can fetch status and video | HTTP 200 with partner key | synthetic partner probe | every 15 min | alert, fix | Tech |
| P12 | Agency satisfaction | >= 90% accepted | rubric + feedback | every pilot video | analyse, adjust voice/tier/QC | Michele |
| X | App up | 99% in business hours | external monitor | every minute | auto-restart + page | Tech |
| X | Backups | last backup < 26 h, restore tested monthly | backup log + restore drill | daily/monthly | fix script | Tech |
| X | Daily summary | done / failed / needs human / spend | scheduled report | daily | review | Operator |
| X | Test hygiene | no zz_ job in KPIs, fake flag off | config check | before each window | block run | Tech |
Roles: **Operator** = person watching the library and notifications; **Tech** = can restart, read logs, deploy; **Michele** = decisions and spend. Until the remote operator exists all three are Michele.

## 6. Phases, schedule and exit criteria
- **Phase A (now to ~20 Oct)**: build simulator + fake-provider switch, run L2/L3; fix `ACT` rows; verify R04/R05.
- **Phase 1 (2nd half of October)**: ~30 real listings from >=6 agencies through the real channel, ~10 hard cases; internal only, not delivered to agencies; reviewers Michele + Relinx's contact (to confirm). Capture real O values for the FMEA.
- **Phase B (last week of October, one agreed session running the whole written protocol, plus one reserve date to re-run failures; dates agreed with the Relinx contact)**: ~20 requests sent by Relinx from the CRM with a separate test callback; real providers; hard spend cap decided in advance (expected EUR 350-400). Exit: >=95% of requests reach `completed`/`in_review` without a developer touching the server; 0 lost; 0 double-charged; every failure visible to the operator within 5 min; 0 duplicate jobs; every video shown correctly in Relinx's player (R14); acceptance rubric >= 90%.
- **GIAL pilot (end Oct/early Nov to end Nov)**: 5-10 videos, one review step kept by Michele, agency gives qualitative feedback by voice (Michele relays); weekly KPI review.
- **Checkpoint (early December)**: G5.
- **Stop rule** (any phase): a job above 2x its estimate, or the same failure 3 times -> pause new requests and decide.
**Leading indicators to watch daily**: needs-human count, draft/queued age, QC flag rate, rework rate, cost per job, failures per provider, webhook failures, notifications sent vs expected.

## 7. Open inputs needed to finish (ask list)
1. RESOLVED 2026-10-09 (grep on server): `GET /v1/videos/{id}`, `GET /v1/videos` and `GET /v1/videos/{id}/download` exist, and `video_url` uses https://api.propertyvideostudioai.com. Still open: contract tests (F34), and how a browser/player authenticates and how long the URL lives (F35, question Q-B to Relinx).
2. Relinx: how do they display the video (stream our URL, download and re-host, player/codec limits), URL lifetime they need, their webhook retry/timeouts, and what they consider "satisfactory".
3. Michele/Relinx: numeric targets: turnaround, cost ceiling per video, acceptable failure rate, volume per day.
4. Michele: review S and O ratings (section 4) and the acceptance rubric (voice, framing, accuracy, logo).
5. Who runs which tests on our side; who is the named contact at Relinx for Phase B.


## 8. Governance: keep the scores and the control plan alive (like status.md / backlog.md)
**Rule (requested 2026-10-09):** the FMEA, the test results and the control plan are updated on the same cadence as status.md and backlog.md, never "later".
- **Triggers for an update**: any code change in a risk area; every bug, incident or near miss; every test round; every Relinx/agency feedback item; every gate review. Update the linked FMEA rows (Status, and O/D re-rated with evidence), the test statuses, and the control-plan lines in the same commit that records the change.
- **Cadence**: quick pass at every deploy; full review at each gate (G1-G5) and weekly during Phase 1, Phase B and the pilot.
- **Scores to watch** (computed, not typed): total RPN; number of `ACT` rows still open; open rows with S>=9; tests by status per level (VERIFIED / Verified (fn) / TO-DO / KNOWN GAP / FAILED); requirement coverage (requirements with at least one VERIFIED test); first-pass release rate and Critical findings per 100 videos (from QUALITY_CRITERIA.md). Each review appends a dated line to the scoreboard below.
- **Implementation (to build, backlog 63)**: move FMEA rows and the test catalogue from the generator script into data files (CSV), generate this markdown and the scoreboard from them with one script, so there is a single source of truth; add the update rule to the project's standing instructions.
- **Rows are never deleted**: close with date and evidence.
**Scoreboard** (manual until the script exists)
| Date | Rows | ACT open | Total RPN | Tests VERIFIED / total | Note |
|---|---|---|---|---|---|
| 2026-10-09 | 53 | 36 | 7066 | see catalogue: 4 live + stages 1-4b function tests | baseline; ratings are proposals, not yet reviewed by Michele/Relinx |

## 9. Decision log
| Date | Decision | Where it lands |
|---|---|---|
| 2026-10-09 | Reviewers: internal phase with Relinx = Michele + Relinx's contact (Michele); pilot = Michele + the agency (GIAL) | QUALITY_CRITERIA.md section 7, F53, Q-F8 |
| 2026-10-09 | Agency feedback: qualitative, by voice, for the ~10 pilot videos; Michele reports to Claude; no feedback endpoint now | QUALITY_CRITERIA.md section 8, F38 |
| 2026-10-09 | Languages: language-general design, only Italian live; a language is supported after golden set + native reviewer | QUALITY_CRITERIA.md section 4, F52, backlog 62 |
| 2026-10-09 | Video marking: text-only "Generated with AI", light grey, NO shadow (revised 2026-10-09), same text style and position as today's watermark, ALWAYS in English (not localized, corrected 2026-10-09); no Property Video Studio logo (white label); agency logo comes through the API and stays separate and optional | QUALITY_CRITERIA.md Q30/Q31, F51, backlog 61 |
| 2026-10-09 | Relinx communication: short open-points list (webhook signing, video_url lifetime, agency logo field, privacy/DPA, test dates); quality spec sent for information; photos assumed high-res originals with reliable order/categories; Relinx contact is the test referent | RELINX_QUESTIONS.md, QUALITY_SPEC_FOR_RELINX.md, DPA_DRAFT.md |
| 2026-10-09 | FMEA/test scores and control plan updated regularly like status/backlog | section 8, backlog 63 |
| 2026-10-09 | Automating light-bug handling: evaluate after the pilot with real finding frequencies; auto-fix only deterministic, reversible, low-cost, check-verified defects, never content/facts/deploy/jobs data | backlog 64 |
| 2026-12-11 | Price list (Michele, commercial decision, recorded only): video of about 30 s (8-10 scenes, 720p + upscale), progressive tiers per month: 1-1,000 = 20 EUR ($24); 1,001-3,000 = 15 EUR ($18); 3,001-6,500 = 12 EUR ($14); above = 10 EUR ($12); the discount applies only to the videos above each threshold. Relinx: 10 EUR per video seems accepted, trials in progress | backlog DOC-2026-12-11a; F47 (cost per video vs daily cap) |
| 2026-12-16 | Strategy on three lines (Michele): [RES] residential, [HOSP] hospitality = priority from January 2027, [R&D] world model in the R&D session only with a budget ceiling; waves 1 (to 2027-01-06), 2 (January), 3 (February-March); time split RES/HOSP/R&D 50/30/20, 30/50/20, 20/60/20 | backlog DOC-2026-12-16a; status 2026-12-16 |
| 2026-12-16 | STOP CRITERION Krossbooking: if no call is scheduled by end of January 2027, move to other PMS (Hostaway, Guesty, Lodgify, Smoobu, to verify) | backlog DOC-2026-12-16a H5 |
| 2026-12-16 | STOP CRITERION residential: no custom development for a single partner without an agreed minimum volume | backlog DOC-2026-12-16a [RES] |
| 2026-12-16 | World model NO-GO criterion: interiors not presentable to a partner, or cost per world above about 5 EUR; W1 ceiling 50 EUR | backlog DOC-2026-12-16a W1-W4 |

## Appendix T -- test catalogue (system-level steps, kept from the first version; IDs are referenced above)
Status words as in the first version of this plan. New required tests derived from the FMEA that are not in this catalogue yet: partner status endpoint contract (F34), partner video fetch with partner auth and in Relinx's real player (F35), expired photo URL (F03), webhook retry/replay/signature (F32/F33), Relinx-player playback (F37), balance-exhausted mid-batch (F14), concurrent jobs (F22), disk-low behaviour (F21), spend cap (F47), fake-flag-in-production guard (F46), narration fact check (F07), uptime/auto-restart (F41).

### A. Restart / crash
- **T-A1** Restart while a job is `running` before QC -> job becomes `interrupted` (or `done` if its final video is valid), never stays `running`. VERIFIED 2026-10-08 (fake + live). 
- **T-A2** `interrupted` job + "Riprendi" reuses valid enhanced images, audio and clips; only missing parts are generated and paid. VERIFIED live 2026-10-08/09 (resume -> QC panel -> approval -> final video).
- **T-A3** Restart while `awaiting_approval` -> still `awaiting_approval`, QC panel intact. TO-DO (live).
- **T-A4** Restart during a rework -> old valid video kept, `rework_incomplete` + `needs_operator`, round given back, banner. VERIFIED by function test 2026-10-09 (25/25); live TO-DO.
- **T-A5** Restart of a job with `callback_url` that cannot be recovered -> status `failed` and signed webhook sent once. VERIFIED by function test 2026-10-08; live TO-DO.
- **T-A6** Kill -9 of the server during `job_meta.json` write -> file is old-complete or new-complete, never truncated (atomic write). TO-DO [SIM].
- **T-A7** Server reboot (VPS) -> service comes back by itself. KNOWN GAP: start is manual (`./start.sh`, screen). Decide: systemd unit or watchdog.

### B. Rework
- **T-B1** Same scene a 3rd time -> refused 429, no provider call, `needs_operator`. Function test VERIFIED 2026-10-09. Live: refusal via rounds cap VERIFIED 2026-10-09; per-scene cap with real scene ids TO-DO.
- **T-B2** 4th rework round on a job -> refused. VERIFIED live 2026-10-09 (message shown, banner 🛠, "Risolto" dialog).
- **T-B3** Cost cap (PVS_REWORK_MAX_COST_EUR) -> refused when spend >= cap. Function test VERIFIED; value TO-DO after ledger fix (backlog 57).
- **T-B4** Refusal notifies the operator exactly once, even if retried. Function test VERIFIED; live push+email count TO-DO (check at the next refusal).
- **T-B5** "Risolto" / reset clears counts and flag and is recorded in `rework_budget_resets`. VERIFIED live 2026-10-09.
- **T-B6** Rework while the job is locked by another operation -> 409, nothing started. TO-DO.
- **T-B7** Scene whose regeneration fails -> `rework_failed_scenes`, `needs_operator`, one notification, job not shown as clean success. Function test VERIFIED 2026-10-09; live TO-DO.
- **T-B8** Two sequential reworks of the same scene -> second sees counters of the first. Function test VERIFIED; live TO-DO.
- **T-B9** Cap reached in the middle of a batch (several scenes) -> whole request refused, nothing half-done. Function test VERIFIED.
- **T-B10** Interruption during a QC-triggered redo (approve path) -> same as A4. TO-DO.
- **T-B11** Request with zero valid scene ids must NOT count as a round. KNOWN GAP (found live 2026-10-09: a no-op request consumed a round). Expected FAIL until fixed (backlog 59).
- **T-B12** Rework request carries the real scene ids of a real job (not regenerated ids). TO-DO with a real job.

### C. Providers
- **T-C1** Luma HTTP 400/422 -> same-price fal Luma retry, then scene fails; NO Veo/LTX. VERIFIED 2026-10-09 (fake, server).
- **T-C2** Luma transient error (500/timeout) -> full cascade preserved. VERIFIED 2026-10-09 (fake, server).
- **T-C3** Luma accepts, later `state=failed` -> must not silently escalate to a pricier model. KNOWN GAP (need real data: bad input or content block?).
- **T-C4** fal down / timeout -> bounded wait, scene fails cleanly, operator informed. TO-DO [SIM].
- **T-C5** Provider credit exhausted (Luma/fal/Google TTS) -> clear error, job `failed` or paused, one notification, no retry storm. TO-DO.
- **T-C6** Daily spend cap / low-balance alert. KNOWN GAP (not built).
- **T-C7** TTS provider fallback (Google -> ElevenLabs) works and is costed once. TO-DO.

### D. Photos and listings (Phase 1 with Relinx data, ~30 listings)
- **T-D1** Normal listing (8-12 photos) -> done. 2. Few photos (1-3). 3. Many photos (>20) -> selection/limit behaves. 4. Corrupt / non-image file -> skipped with reason, job continues. 5. Portrait and mixed orientation. 6. Duplicate photos. 7. Photos with watermark/logo. 8. Very long and very short description. 9. Missing fields (no price, no rooms). 10. Non-Italian text. 11. URL scraper listings (idealista/casa.it extraction is unreliable: record the failure rate). Each: I1-I4 + visual quality check by a human (pass/fail + note).

### E. Partner API (Relinx)
- **T-E1** Create job with `external_ref` -> `queued/processing`. 2. Same `external_ref` again -> returns existing non-failed job, no second job, no second cost. 3. Re-request after `failed` -> new job allowed. 4. Status mapping: `awaiting_approval` -> `in_review`; `needs_operator`/`interrupted` stay `processing` (never `failed`). 5. Bad auth / bad payload -> clean 4xx. 6. Rate limit (2 per 24h per agency): raise for the test agency, confirm the limit returns a clear error elsewhere. 7. Signed webhook: signature verifies with `WEBHOOK_SIGNING_SECRET`; replay of an old payload is detectable. 8. Webhook receiver down (500/timeout) -> retry policy. KNOWN GAP: define it. 9. Video URL delivered stays valid for the agreed time. TO-DO. [SIM] for 1-8.

### F. Costs
- **T-F1** Cost recorded at the QC gate (not only at the end). Function test VERIFIED 2026-10-09; live TO-DO on the next real QC-gated job. 2. Rework cost added once per rework. 3. Resume does not double-count clips already paid. 4. Sum of job costs vs provider invoices within an agreed tolerance (needs ledger/FX/Luma constants fixed: backlog 57). 5. Cascade cost visible (which model really ran).

### G. Queue and load
- **T-G1** 5 simultaneous requests -> all finish or queue; none lost. [SIM] 2. 20 requests in a day (Phase B volume). 3. Disk: free space check and alert before it fills (jobs ~100s of MB each). 4. RAM/CPU during 3 parallel jobs. 5. Restore test: restore one job from /var/backups/pvs_jobs/ into a scratch folder and open it. TO-DO.

- **T-V1..T-V4 (2026-12-09, volume capacity, target 1,000-3,200 videos per month; scoping only, all NOT RUN; backlog "2026-12-09 Capacità a volume")**
  - **T-V1** Phase timing: each job records the duration of each phase (intake, narration, Luma clips, upscale, assembly, QC, operator wait). Report on 20 real jobs: videos per hour possible with 2 in parallel. NOT RUN. 2026-12-11 (block 239): recording BUILT (status_log.note_phase in the 3 progress callbacks, kpi_stats.phase_times, `kpi_stats.py JOBS_DIR --phases`; test_kpi_stats K44-K56, fake_partner_e2e 11/11); draft preparation stays one block, Luma + upscale one phase "clip". Report on 20 real jobs: NOT RUN.
  - **T-V2** Provider limits: 360p clips, cost estimate first and Michele's ok; Luma/fal parallelism 2 -> 4 -> 8, then Topaz, TTS and Claude; record the real limits and the 429 answers. NOT RUN.
  - **T-V3** Load with the Relinx simulator on the fake providers (never in production): 50 and 200 requests; check the four invariants (no job lost, no double cost, final state correct and visible, operator informed once), CPU, RAM and disk. NOT RUN.
  - **T-V4** Operator minutes per video on 20 jobs (approval, review, delivery). NOT RUN.

### H. Operator and observability
- **T-H1** Needs-human cases notify once (push + email) and show in the library banner with the reason. Banner/row VERIFIED live 2026-10-09; push/email count TO-DO. 2. Operator can resolve from the library ("Risolto", "Riprendi", QC panel) without a terminal. VERIFIED for these three. 3. External uptime monitor + alert when the app is down. KNOWN GAP. 4. Daily summary (jobs done / failed / needing a human / spend). KNOWN GAP. 5. Logs reachable by the remote operator without full server access. KNOWN GAP.






Scores for F54-F59 added 2026-10-12 are proposals until reviewed by Michele. Tests still not run live: F54 live re-check; F56 repeatability test.

Update 2026-10-12 (3B): F02 (fewer than 6 usable photos) now has a stricter, earlier control (acceptance rule before narration); its test status stays 'not run live' until the Phase 1 listings have been run. F60 added (proposal scores).

Update 2026-10-12 (evening): F56 mitigation built (vision classification of every photo in the URL workflow, 22 unit tests PASS); the row stays Open/ACT until a repeatability run on real listings shows stable categories. Test status: unit tests PASS, real-listing repeatability not run.

Update 2026-10-12 (evening, later): F56 evidence: on 9 photos labelled by Michele page-read categories 3/9, vision v1 6/9, v2 7/9. Row stays Open/ACT: sample too small, repeatability not run.

Update 2026-10-12 (night): F56 mitigation changed from whole-listing vision (C) to A+ (vision only for exterior/outdoor candidates, URL and Relinx). Evidence: A/B/C single runs on 5 listings, C lost facade/balcony on 2 listings. Test status: test_vision_classify 30 PASS (unit), live review on the 5 listings and repeatability NOT run. Row stays ACT.

Update 2026-10-15: F62 added (proposal scores) for annunci.getrix.it support; unit tests G1-G7 PASS, live run on the real page not done.

Update 2026-10-15 (afternoon): F62 re-scored from live evidence (0 photos), F63 and F64 added (proposal scores S/O/D to be reviewed by Michele). Tests added: test_narration_durations.py (13 PASS, sandbox), test_prompt_rules.py (5 PASS, sandbox). No real generation run since these changes.
Update 2026-10-15 (evening): F65 added (narration/picture sync for Luma), proposal scores S3/O4/D4 to be reviewed by Michele. Test added: test_narration_sync.py (22 PASS, sandbox, pydub stand-in for the audio part). Not run on a real generation.
Update 2026-10-15 (late night): F67 added (silent fal fallback, scores S6/O6/D7 = proposal for Michele to review; the real cost was seen: USD 20 invoice). Tests added: test_clip_provenance.py (28 PASS), test_fake_video_cascade V5-V8, test_prompt_rules R6-R7 (sandbox only). Backlog 74-78. Not deployed, not run live.
Update 2026-10-15 (night): F66 added (URL/Relinx narration on the shared code), proposal scores S3/O4/D4 to be reviewed by Michele. Tests updated/added in test_standard_3b.py and test_package1.py (sandbox only). A real URL job with the new code is still to be run; it is the pass criterion for F65 and F66.
Update 2026-10-22: F67 deployed and partly verified live (real rework on direct Luma); F68 added (per-scene narration claims), proposal scores S6/O4/D5 for Michele to review. Test added: test_scene_script.py (74 PASS, sandbox). Not run with a real Claude script or on a real job: the pass criterion for F68 (and still for F65/F66).

Update 2026-10-22 (late morning): F68 deployed (b5d2cdc, server restarted, no error in the log), still NOT verified on a real job. F69 added (three rework copies drifted: stale status, clip length, cost), proposal scores S5/O4/D5 for Michele to review; Patch C built, test_scene_rework.py 65 PASS (sandbox, fakes), NOT deployed, NOT run on a real rework. Scoreboard in section 8 not recomputed (manual, last 2026-10-09).

Update 2026-10-22 (midday): F69 deployed (2041128), still NOT verified on a real rework. F68 real test on job 4374ebc4 FAILED to use the per-scene script (word counts 15-16 vs limit 14, twice, no fact error) -> single-text fallback worked as designed (invariant: no job lost). Patch D built (soft margin 2, 3 attempts), test_scene_script 75 PASS, NOT deployed. Scoreboard in section 8 not recomputed.

Update 2026-10-22 (11:10): Patch D deployed (5443fa0); second real test a7e7ef2b still fell back to single_text (spoken split gave 5 sentences, not 6): F68 real test still FAILED, fallback worked (no job lost). Patch E built (stop added, sentence named, sentences logged), test_scene_script 78 PASS, NOT deployed.

Update 2026-10-22 (11:20): Patch E deployed (befc2ae); third real test, draft 32245700: F68 first real PASS on the main criterion (`narration_mode == per_scene`, 6 sentences, no fallback). Sync not yet clean (sentence 2 spills 2.21 s; tighten pass invisible in the log). Patch F (log only) built, NOT deployed. F68 stays open until a listening check and a clean sync.

Update 2026-10-22 (11:30): Patch F deployed (20ca01d); fourth real test c75f022c per_scene; tighten rewrite rejected by the fact check (lost 'in vendita'): fact check worked as designed (invariant: no false claim spoken). Patch G (tighten prompt keeps mandatory words), test_scene_script 79 PASS, NOT deployed. F68 still open.

Update 2026-10-22 (11:40): Patch G deployed (21572d8); fifth real test 6e3d0d40 per_scene; tighten rewrite rejected only because an unflagged sentence was shortened (fact check not involved). Patch H (allow shortening) was built in a sandbox, NEVER deployed and is now WITHDRAWN (superseded by the sentence-driven timeline, backlog 82; production code stays at 21572d8 for scene_script). New observation for F68: text/image misalignment by one scene when a sentence spills > ~2.5 s (kitchen text over bedroom clip): to be handled in the requirements review.

Update 2026-10-23: new row F70 (voice/picture sync drift): hypothesis that the old 5 s grid ignores the 0.5 s cross-fade (voice late up to 2.5 s at scene 6). Calculation covered by test_scene_timing 36 PASS (sandbox, stub audio); NOT run on a real finished video, status: not run. Patch I is calculation only; wiring is Patch J.

Update 2026-10-23 (Patch J): F70 (voice/picture sync) now has a calculation (scene_timing.plan_from_anchors, cross-fade aware) and a word-timing method; sandbox test_anchor_timeline 73 PASS (stub audio, real Whisper output as fixture). Server-side checks still NOT RUN: (1) moviepy MultiplySpeed(final_duration) on a synthetic clip; (2) faster-whisper inside the job flow; (3) one real job with PVS_ANCHORED_TIMELINE=1 watched and listened to (rooms on screen when named, no flash at the cuts, speeds 0.8-1.25). New risk row F71: speech recogniser missing/failing or text not matching the audio -> automatic fallback to the previous modes (covered by E9, E11, E12, E17; S2 O2 D1 accepted until the real test).
Update 2026-10-23 (Patch J server results + Patch K): moviepy MultiplySpeed check on the server = PASS (exact durations, output file 6.250 s). Faster-whisper inside the job flow and the real watched/listened job: still NOT RUN (first real draft 312b283b fell back before the recogniser step because the text was rejected; fallback itself worked, 0 Luma cost). F71 gets a second cause: text rejected twice (length/adjective/anchor) or timing impossible -> fallback (covered by E7, E8, E10; now E7b, E10b, C14b, C14c, C18 for Patch K). test_anchor_timeline 79 PASS in sandbox. Test isolation finding (server, 2026-10-23 14:43): with PVS_ANCHORED_TIMELINE=1 in the server .env, test_scene_script failed (KeyError script_fallback_reason) because it did not clear the flag; first fix was in the wrong place (flag removed BEFORE importing listing_scraper, whose load_dotenv() put it back from the .env) and failed again on the server; fixed by removing the flag AFTER the import and reproduced/verified in the sandbox with a real .env containing PVS_ANCHORED_TIMELINE=1 (lesson: a sandbox without .env hides this class of bug); the failed apply was rolled back by the block, nothing was committed.
Update 2026-10-23 (afternoon/evening, Patch L deployed 128ac4d, Patch M built): two drafts fell back to per_scene (first room at 11.5 s) - invariant "no job lost" held (drafts exist, 0 Luma cost); faster-whisper DID run inside the job flow (first evidence for F71). New row F72 (proposal S4 O5 D2, RPN 40, not ACT): draft creation lasts minutes inside one HTTP request -> browser "Load failed" while the server finishes (operator misinformed; risk of duplicate drafts and paying Claude/TTS twice - it happened, then happened AGAIN after Patch L because the listing read + vision + acceptance (~3 min) were still in the request: lesson = measure the part you leave synchronous). Control: Patch M = preparation tickets in memory, whole pipeline in the background, job created only at the end (a refused listing leaves no job/folder). L1 text-level timing check: first real evidence = it rejected two texts without paying voice (9.6 s / 9.2 s tail after the last room). Tests (sandbox): test_url_draft_background 32 PASS (state machine, wiring order, undefined names, page script node --check), test_anchor_timeline 89 PASS (G1-G10 incl. the real rejected text), test_standard_3b / test_vision_classify updated to look at the worker. NOT run: the real fastapi endpoint after Patch M, a real draft after Patch M, restart during preparation. Scoreboard in section 8 not recomputed.
Update 2026-10-23 (evening, Patch M deployed 0fa06b8, Patch N built): F72 evidence - Patch M tickets: PASS on the first real draft (6cb22349: 1 job, 0 jobs for the 2 rejected texts, no 'Load failed' reported). F70 still FAIL: anchored not achieved (real voice rejected a text the estimate had passed). Patch N (stricter estimate + measured retries not starved) tested in sandbox only (test_anchor_timeline H1-H8, 97/97); real-listing result NOT RUN. Lesson: a retry budget shared between a free check and a paid measurement lets the free check starve the paid one - give each its own counter.
Update 2026-10-23 (night, Patch N deployed, Patch O built): F70 still FAIL on the real draft d0492ebb (anchored not achieved with 5 named rooms; 7 Claude calls, 2 voiced). Invariants held: no job lost (draft exists), no extra jobs, 0 Luma cost. Patch O (max 3 highlights) tested in sandbox only (test_anchor_timeline C1/E3/I1-I5, 102/102); real-listing result NOT RUN.
Update 2026-10-24 (Patch Q built): F70 approach changed to 3 voice blocks fitted to the 5 s clips. Sandbox: test_block_narration 33/33, test_anchor_timeline 102/102. Real audio (pydub/atempo) test and real-listing result: NOT RUN. Rollback commit 86e51ff.
Update 2026-10-24 (evening): Patch Q deployed 5c085eb; draft 41ae5a44 = first non-fallback draft, F70 sync still FAIL by Michele's review (topics out of order inside blocks). Incident: test_batch_redo.py (real job, about USD 2.8) was run by mistake inside a test loop: control: live-API tests (test_batch_redo, test_luma) are excluded from loops. Patch R tested in sandbox only (test_block_narration 49/49); real-listing result NOT RUN.

Update 2026-10-25 (afternoon): Patch R2 deployed 14a6e4f (19 safe suites PASS on the server). First real draft dd4d2b79: R2 sync NOT demonstrated - fallback to per_scene after 6 attempts (false room keyword, closing block slightly too long, feedback lost after a non-JSON reply). F70 (sync) stays FAIL/not demonstrated. Patch R3 in sandbox only (59/59). Real-listing behaviour of R2/R3 = NOT RUN until a draft with narration_mode anchored/blocks exists.

Update 2026-10-25 (evening): Patch R3 deployed 01475ca (19 safe suites PASS on the server, test_block_narration 59/59). Draft 633d3f36: block narration accepted, word check 3/3 rooms inside their window (evidence: job_meta timeline.word_check). F70 (sync as seen in the assembled video) remains NOT RUN until a video is generated and watched by Michele.

Update 2026-10-25 (night): Michele reviewed the zero-cost sync preview of draft 633d3f36: sync OK by eye (F70 sync: PASS on one draft by human review; automatic audio-vs-cut check not built yet; battery of drafts not run). Test plan levels A-F approved (see backlog item 83 update). Patch R4 in sandbox only (test_block_narration 62/62, test_sync_preview 9/9); real effect of the longer last block NOT RUN.

Update 2026-10-25 (night): clip QC with Claude built in the sandbox (test_clip_qc.py 24/24, fixtures from the real defects of job 41ae5a44). Real behaviour NOT RUN: no real Claude answer yet; false-positive/false-negative rate on real clips NOT measured; QC cost accounting NOT done. Planned: qc_validate.py on 41ae5a44, bd3f0f77, 83ca6568 (read-only).

- 2026-10-25 R5: new test_block_robustness.py (R1-R5, simulation of plausible texts, slow ~90 s) PASS in sandbox; test_block_narration E1-E8 PASS (70/70). Evidence level: simulation + replay of real logged sentence lengths. Real-draft test: not run. FMEA row "block narration falls back to per_scene (last block too long)": occurrence confirmed twice in real drafts (R2, d6ca1445); control = joint planner + last-sentence budget; S/O/D proposal to be reviewed with Michele after the real draft.
- Level B URL battery (supplied by Michele 2026-10-25, immobiliare.it/annunci/): 133345168, 130120864, 129258124, 132923242, 132055134, 132223370, 133381578, 132195874, 129644228, 133605094, 127250417, 128111304, 131335508, 132273018, 133826132. Not run yet.

- 2026-10-25 Patch X: test_clip_qc E1-E10 PASS (34/34, unit). Cost rows: QC cost now real usage in the job total; estimate constant is an ESTIMATE. Real validation of prompt v2 / models on labelled clips: not run. QC FMEA row "QC misses a real defect": occurrence CONFIRMED (41ae5a44 s3 missed by QC v1, 2026-10-25); control = prompt v2 + model comparison + labelled set; S/O/D proposal to be reviewed.

## 2026-10-25 - Patch Y tests (units)
- test_tts_sanitize U1-U10: PASS in the sandbox (19/19); not yet run on the server. Real-draft check (no pause after the unit, "metri quadri" in the opening): not run.

- 2026-10-25 (late) CORRECTION: fixtures A6/B1 of test_clip_qc were described as "real defects of 41ae5a44"; scene 3 is not a defect (mirror reflection). They are synthetic unit fixtures only, renamed. Real QC measurement on corrected labels: Haiku 4.5 1 false reject + 2 false flags of 8 clean clips; Sonnet 5.5 0 false rejects + 3 false flags; both found the 2 real defects (flag/reject); Haiku 5.5 invalid answers (token limit). Z1/Z2 added (PASS in sandbox). Re-run after Patch Z: not run.

- 2026-10-25 (late) Patch AA: test_clip_qc E11 PASS in the sandbox (37/37); real-job behaviour of the Sonnet QC: not run.

- 2026-10-26 Patch AB: test_camera_candidates C1-C8 PASS (8/8) in the sandbox; end-to-end camera_test_clips --go with fake providers OK; real Luma clips / real review: not run. FMEA note: narration grammar error "garantono" in a delivered script = new gap (no language check), proposal in backlog; severity for a customer-facing video: high, detection today: none (Michele's ear).

- 2026-10-26 Patch AC: test_italian_check 19/19, test_block_narration F0-F4 PASS (75/75), test_scene_script O24-O27 PASS (83/83) in the sandbox. NOT RUN: the checker on real Italian narrations (false-positive rate unknown), and a real draft after deploy. FMEA: new row "grammar/spelling error in a delivered script" - detection was none (Michele's ear), now an automatic check with fail-open behaviour (a failed check does not block); residual risk: errors the model does not recognise, paths not covered (see status.md).


#### 2026-10-26 (sera) - Patch AD: Italian check now finds unknown words with a dictionary (replaces the detection of Patch AC)
- MEASURED on the server with real texts (blocks 114-118): the whole-text proofreader of Patch AC did NOT find "garantono" in draft 7ff8ec4b, with Haiku 4.5 (also proposed a wrong "contatta"->"contattare" on c4cbba23) and with Sonnet 5.5 (no error reported on any of 10 texts). Cause 1: the parser rejected a reply that showed two JSON blocks (checked=False on 7ff8ec4b). Cause 2 (the real one): asking a model to find a typo in a fluent text does not work.
- Fix: pyspellchecker (Italian, 120k words, new line in requirements.txt) lists the words it does not know (7ff8ec4b: abitativa, contatta, dotazioni, garantono, immobiliare, saba, terrazzato; 4-8 per text, mostly noise); words of the listing / address / agency name and 1-2 letter words are dropped; Claude (same Haiku call, max_tokens 600) judges ONLY those named words. No unknown word = no Claude call. After a fix the re-check asks only about words not already judged fine. Parser now takes the LAST {"errors": [...]} object. Without the package installed it falls back to the old whole-text proofreading (logged).
- Limits: a typo that is itself a real word, and grammar (agreement, missing verb), are not found. Example NOT solved: the closing of 7ff8ec4b "Un giardino terrazzato di 60 metri quadri, contatta Gallo Immobiliare" is a sentence fragment; no spelling check sees it.
- Tests (sandbox): test_italian_check 30/30 (D1-D11 new), all narration suites also PASS with a fake dictionary that flags every word (worst case). NOT RUN: the new detection on real texts (validator block), a real draft after deploy.
#### 2026-10-26 (sera, block 128 on the server): the prompt rule of Patch AE did NOT stop "contatta" -> "contatti" on c4cbba23 (a correct word changed by the model). Michele: "contatta" is fine. Patch AF: (1) deterministic guard in italian_check._inflection_only: a correction that only swaps the final vowel or adds / removes a 2-3 letter ending is ignored (choice of form, not a typo); real typos and a missing accent still corrected (tests D13/D14); (2) blocks mode: the SAVED narration_text now shows the closing as its own sentence ("..., contatta X." -> "... . Contatta X."), as the voice already received it since Patch R4 - only the returned string changes, timeline blocks / audio / sync unchanged (tests C4, C20). NOT changed: the single-text and per-scene-script paths still keep the comma in the closing and send no extra pause (changing the sentence count there would move the sentence-to-scene sync; to decide with Michele). NOT re-measured on the server yet.

#### 2026-10-26 (sera) - Patch AG: ONE camera-movement table (camera_plan.py) + the approved camera movements become the defaults
- Michele chose full consolidation (option A). ROLLBACK POINT: commit 6485919 (deployed, restarted 18:35). Touches the main generation path (movement chosen for every scene), so verified with a real flow test (photo -> analysis -> scene -> Luma prompt, fake providers, zero cost) and not only unit tests.
- FOUND: the table existed in FOUR copies, already drifted: video_generation.SPACE_DEFAULT_MOVEMENT, vision_analysis._MOVEMENT_MAP (the one every URL draft really used: it overrides the scraper's after the photo analysis), listing_scraper._CATEGORY_TO_POV_MOVEMENT (outdoor = walk_toward) and the mirror in ui.html. Drift: "medium" was walk_in_gentle in video_generation/ui.html but walk_in_explore in vision_analysis. Also the scraper's fallback "gentle_arc" is not a real movement (the July 10 bug again).
- NOW: camera_plan.py holds SPACE_DEFAULT_MOVEMENT, ROOM_MOVEMENT, CATEGORY_MOVEMENT and movement_for(space, depth, room). The four users read it (same object, not a copy); ui.html keeps a mirror checked by test_camera_plan.py (T4); every movement named is checked against the UI list (T6) and the Luma prompt tokens (T7); a unit test lists the exact differences from before (D1-D4) and a source scan fails if a literal space->movement table reappears (N1).
- BEHAVIOUR CHANGES (the only ones): facade (room building_exterior, scraper category exterior, UI space "outdoor") -> approach_facade; garden / pool / other exterior / balcony / terrace (scraper category outdoor, UI space "elevated") -> outward_view; medium interiors -> walk_in_explore everywhere (the value URL jobs already got; the manual UI used walk_in_gentle - Michele to say if he wants gentle back); scraper fallback gentle_arc -> walk_in_explore. UI: two new options with Italian labels; reveal_pullback stays selectable but is labelled "sconsigliato" (it is a REVERSE dolly and invented a street in job 83ca6568).
- Drafts already created keep the movements they were created with (stored per scene at draft time): b13657de etc. need a NEW draft to get the new movements.
- NOT DONE: mirror recognition (reflective_surface) in the photo analysis and the large-mirror movement (separate package); the Florence fallback (no room known) gives "approach_facade" for any outdoor photo; vision_analysis._SPACE_CAMERA is a different, legacy concept (camera hints) and was left alone; eco-tier tables (_KLING/_VEO/depth_renderer) have no entry for the two new movements and fall back safely (.get with walk_in_explore / safe default).
- Tests (sandbox): test_camera_plan 20/20 (new), test_room_recognition 31/31 (4 expected values updated), test_camera_candidates 8/8 (C4 updated); all other suites unchanged and PASS, with and without the dictionary. NOT RUN: on the server, a new draft + one real generation (needs Michele's OK, about USD 7.2 + Sonnet QC about EUR 0.06).

### 2026-10-26 Patch AH
- Tests: test_preview_proxy (P1-P11 ffmpeg, W1-W7 wiring) 18/18 PASS sandbox; test_clip_qc A10-A16 PASS (44/44). Server smoke test (Range request, light < full, download = original size) NOT RUN.
- FMEA proposals (not reviewed by Michele): QC false reject of good clip (S3, O3, D2) mitigated by possible_person->flag; preview cache failure (S2, O2, D2) fail-open to original; download must stay original (S8, O1, D2) covered by W2/W5.

## 2026-10-27 update (scores are proposals, not reviewed by the user)
- Test T-D2 draft_check golden set: harness built, unit tests 17/17 PASS, first live run: 3 of 4 listings without FAIL, villa failed once on transient download (evidence: log line draft preparation failed, All 6 selected photos failed to download). Full golden run after the retry fix: NOT RUN yet.
- FMEA row photo download failure kills the draft: S=8 O=5 D=3 RPN=120 ACT before; control: retry rounds in download_selected_photos plus test_download_retry.py 5/5 PASS; proposed after fix O=2 RPN=48, to be confirmed by a golden run under load.
- FMEA row sample drift of judgment calls (no temperature set): proposed S=6 O=6 D=5 RPN=180 ACT, control temperature=0 approved, NOT implemented.
- Scoreboard not re-counted in this update.

- 2026-10-27 F51 AI label: label built (proposal: O stays 5), contrast test on real frames NOT RUN. Preview on a bright wall shows low contrast; no shadow by decision, so the contrast check Q31 remains the only safeguard.

2026-10-27 test_tts_cost.py: 9/9 PASS (output seen). Scoreboard and FMEA rows not re-counted yet; cost row proposal only, pending your review.

2026-10-27 test_infra_cost.py: 5/5 PASS (output seen). FMEA cost row and scoreboard not re-counted; scores are proposals pending review.

2026-10-27 test_foreground_risk.py: 10/10 PASS (output seen). Live check on the failing photo: flag fired 2 of 2. FMEA row for Luma hallucination and scoreboard not re-counted; scores are proposals pending review.

2026-10-28 test_label_first.py 5/5 PASS and test_draft_check.py 17/17 PASS (outputs seen). C7 downgraded FAIL to WARN by the label-first rule. New open failure: vuoto C3 voice 24.96 s. Scoreboard and FMEA rows not re-counted; scores are proposals pending review.


## 2026-10-28 — test status additions
- L1-L5 (label-first hall check): PASS 5/5, mocked, 2026-10-28.
- U1-U15 (scope gate: photo rule, furnished rule, push message, measure-only switch): PASS 15/15, mocked vision answers, 2026-10-28.
- Real evidence: vuoto draft with stairs fix = 1/1 without FAIL (EUR 0.10); same listing before the measure-only switch was rejected as unfurnished (living and bedrooms 2 of 2 empty).
- Not run: paid video on an empty listing; villa and loft golden tests (URLs needed); concurrency and reporting tests.
- Scores remain proposals until reviewed by the user.


## 2026-10-28 — scene facts test status
- test_scene_facts.py F1-F6, F4b-F4d, W1-W4, D1-D2, S1: PASS 16/16 (mocked vision).
- Real evidence: golden set of 4 in draft with PVS_SCENE_FACTS=1: 4/4 without FAIL, all anchored, voice 27.4-30.4 s.
- Not run: paid video on an empty listing; repeated runs for variance; villa/loft golden tests with new URLs.
- Scores remain proposals until reviewed by the user.


## 2026-10-28 (later) — status additions
- test_scene_facts V1, V2 (state and quality words), F4e (place names and materials): PASS, total 19/19, mocked. Real evidence: vuoto draft eed70d53 (27.9 s, anchored, no FAIL).
- Not run: partner error paths on the fake instance (T-C4, T-C5, T-B7, T-D4, T-E), repeated runs for variance, paid video on an empty listing.
- Scores remain proposals until reviewed by the user.

## 2026-10-28 (sera) — aggiunte di stato (i punteggi restano proposte)
- test_data_dir 5/5 e test_relinx_loader 14/14: PASS (funzioni pure; il flusso HTTP e' stato provato davvero su annunci reali ma non in un test automatico).
- test_fake_video_cascade 13/13 PASS ora che il test imposta FAL_FALLBACK_ENABLED da solo (prima 7/13 sul server per il .env).
- Evidenza reale dal video cc33f8af: due clip fallite scartate in silenzio e voce oltre la fine del video. Righe FMEA PROPOSTE, da rivedere con Michele: P9a clip fallita scartata senza fermo (S8 O4 D8 RPN 256, ACT); P9b timeout Luma abbandona generazione fatturata (S6 O5 D6 RPN 180, ACT); P9c esterno non riconosciuto con approach_facade (S5 O5 D6 RPN 150, ACT). Controlli: P1, P2, P3 nel backlog.
- Invarianti colpite: stato finale corretto e visibile; costo contato (generazioni perse).
- Not run: percorsi di errore partner sull'istanza fake; ripetizioni; video completi su altre 2 bozze.

## 2026-10-28 (sera, dopo BJ) — stato dei test P1-P4 (punteggi = proposte)
- PASS (test con risposte finte): test_failed_clips 20/20 (P9a), test_luma_wait 19/19 (P9b), test_outdoor_rules 14/14 (P9c e prompt P4). Nessuna evidenza reale: i test non sono video veri.
- Righe FMEA P9a/P9b/P9c: restano ACT finche' un video reale non e' passato; O (occorrenza) non riabbassata senza prova. Controllo P9a: fermo visibile + guardia all'assemblaggio + 400 all'approvazione. Controllo P9b: attesa 900 s + registro .lost.json + costo del rework. Controllo P9c: movimento minimo + prima facciata sola.
- Not run: video reale a pagamento dopo le correzioni; prova dell'errore 400 di /approve via HTTP vera (testata solo sulla funzione).


## BK — 2026-10-29 — aggiunte di stato (i punteggi restano proposte, da rivedere con Michele)
- Aree di rischio toccate: rework (stato job, costo), qualita' foto, percorso partner. Verifica: test elencati nell'entry BK di status.md (output reale del server). NON verificato con provider reali.
- F69 (tre percorsi di rework diversi): ulteriore allineamento, il Rifai ora prepara la foto come la prima generazione (test F0-F11 di test_scene_rework). Stato: verificato per funzione, non dal vivo.
- Righe FMEA PROPOSTE: P10a "Rifai produce un'immagine diversa dalla prima generazione (flag del job ignorati, niente rimozione watermark)" S5 O6 D7 RPN 210 ACT, controllo enhance_flags + test F1-F11; P10b "foto pulite del partner passate dalla rimozione watermark" S6 O9 D5 RPN 270 ACT, controllo remove_watermark=False nel percorso partner (test R2, R4); P10c "foto rotte o miniature accettate (4x2 px, 486 px)" S5 O4 D5 RPN 100 ACT, controllo soglia 800 px (test U1-U6, D3-D6); P10d "foto sfocata, a blocchi o con watermark sul soggetto accettata" S6 O6 D7 RPN 252 ACT, controllo parziale: criteri nel ranking + verdetto in sola misura (non calibrato, scarto spento).
- Invarianti colpite: stato finale corretto e visibile (il Rifai riproduce la preparazione della prima generazione); costo contato (un Rifai non rifa piu' l'upscale se il job lo aveva spento).
- Not run: nessuna prova con provider reali; nessuna prova di carico; ripetizioni dell'A/B albero.


## BL — 2026-10-29 (pomeriggio) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10d aggiornata: foto sfocata, a blocchi o con watermark sul soggetto non viene piu' scelta: il filtro e' nella selezione e attivo di default (test Q7-Q15, S1-S5 di test_photo_filters). Stato: verificato per funzione con giudice finto; NON calibrato su foto reali.
- Riga PROPOSTA P10e "foto buona giudicata cattiva dal giudice (falso positivo): meno candidate o job fallito per qualita'" S6 O4 D6 RPN 144 ACT; controllo: interruttore PVS_QUALITY_ENFORCE=0, calibrazione sulle foto dei job passati (in attesa di OK di spesa), motivo nel gap/selection_report.
- Riga PROPOSTA P10f "il cliente riceve solo 'failed' senza motivo" S5 O6 D4 RPN 120 ACT; controllo: campo motivo nell'API (in attesa di decisione).
- Invarianti: nessun job perso (un job rifiutato per qualita' fallisce in modo visibile con motivo, operatore avvisato dal flusso gia' esistente); operatore informato una volta.
- Not run: nessuna prova con provider reali.


## BM — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10f aggiornata: il cliente riceve ora codice e frase del motivo (test P1-P16 di test_partner_failure). Verificato per funzione e sorgente; mai provato con un fallimento reale ne' con il webhook. Punteggi da rivedere.
- P10e (falso positivo del giudice): strumento di calibrazione pronto e testato con giudice finto (test C1-C10); non lanciato, quindi il rischio resta aperto.
- Nuova riga PROPOSTA P10g "upscale acceso senza motivo: costo e artefatti su ogni foto da scraping/partner" S4 O6 D6 RPN 144 ACT; controllo: PVS_UPSCALE_DEFAULT, prova GIAL con upscale spento (non eseguita).
- Invarianti: nessun job perso; operatore informato una volta (invariato); stato finale visibile anche al partner (motivo).
- Not run: nessuna prova con provider reali.


## BN — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10e (falso positivo del giudice) CONFERMATO dalla calibrazione: 78 di 101 foto giudicate "watermark", cioe' il rischio era reale. Mitigazione: watermark tolto dai motivi di scarto e scarto in sola misura (PVS_QUALITY_ENFORCE=0). Rischio residuo: soft/blocky non verificato (prova di controllo non ancora eseguita). Punteggi da rivedere: O sale (osservato), D scende (rilevato dalla calibrazione).
- P10d (foto sfocata o a blocchi accettata) resta aperta: nessun test con foto cattive vere finora.
- Not run: prova di controllo con foto peggiorate; nessuna prova con provider reali sul giudice con le nuove parole.


## BO — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10d (foto sfocata o a blocchi accettata): CONFERMATA dalla prova di controllo (12/18 riconosciute, il giudice nominava il marchio al posto del difetto). Mitigazione in prova: risposta in due parole separate. Stato: test con giudice finto (Q1b, Q1c, Q6, Q8b); nessun dato reale sul nuovo prompt. Punteggi da rivedere: O osservata alta.
- Not run: prova di controllo con il nuovo prompt.


## BP — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10d (foto sfocata o a blocchi accettata): mitigazione parziale misurata, 14 su 18 copie peggiorate riconosciute (12 prima), 0 falsi allarmi su 6; sotto la soglia proposta di 16 su 18, quindi lo scarto resta spento. Rischio residuo aperto. Punteggi da rivedere.
- Not run: confronto con altri modelli.


## BQ — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10d: un confronto reale tra modelli ha mostrato un secondo difetto di processo (formato di risposta non adatto a modelli che ragionano); correzione con riga ANSWER testata solo con client finto (Q1b-Q1f). Rischio residuo aperto; scarto spento.
- Not run: corsa reale con la riga ANSWER.


## BR — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10d (foto sfocata o a blocchi accettata): mitigazione migliorata, due giudici (Haiku 4.5 + Haiku 5.5) con 18/18 calcolato a mano sui verdetti delle due corse e 0/6 falsi allarmi; test E1-E11 (regole dei due giudici) e K1-K9 (costo per modello). Resta aperto: prova con il codice reale a due modelli e campione piccolo. Scarto ancora spento.
- Costo (architettura): il conteggio del costo Claude ora distingue i modelli (K1-K9); possibile duplicato in vision_analysis.py da verificare (voce di backlog BR).
- Not run: corsa reale con il codice a due modelli.


## BS — 2026-10-29 (sera) — aggiunte di stato (punteggi proposti, da rivedere con Michele)
- P10d (foto sfocata o a blocchi accettata): osservata ancora UNA copia a blocchi (q3, 5f44c77a) accettata da entrambi i modelli: rischio reale. Mitigazione aggiunta: controllo gratuito sui pixel (test B1-B10, Z1-Z3). Non tarato sulle foto vere. Rischio residuo aperto; scarto spento.
- P10e (falso positivo): l'unico "falso allarme" della prova era una foto davvero sfocata (verificato da Michele): 0 su 6; su 101 foto vere i "soft" sono 12 (da verificare a occhio).
- Not run: --blockiness sulle foto vere; prova di controllo con il terzo voto.


## 2026-10-29 (BT) - Blockiness limit 2.5 (p14)
- Test B4/B4b (test_photo_filters 74/74): default sits between real max 1.436 and damaged min 3.246. Status: PASS (sandbox + server run below). Control test with real Claude after the change: not run.
- test_photo_filters.py RESULT: ALL PASS (74/74)
test_calibrate_quality.py RESULT: ALL PASS (23/23)
test_partner_failure.py RESULT: ALL PASS (20/20)
test_claude_cost_models.py RESULT: ALL PASS (10/10)
test_upscale_default.py RESULT: ALL PASS (15/15)


## 2026-10-29 (BU) - Judge crop at video scale (p15)
- B5/B5b (test_photo_filters 76/76): scale rule and crop size. Status PASS in sandbox. test_photo_filters.py RESULT: ALL PASS (76/76)
test_calibrate_quality.py RESULT: ALL PASS (23/23)
test_partner_failure.py RESULT: ALL PASS (20/20)
test_claude_cost_models.py RESULT: ALL PASS (10/10)
test_upscale_default.py RESULT: ALL PASS (15/15)
test_selection_report.py RESULT: ALL PASS (29/29)
test_vision_classify.py RESULT: ALL PASS (36/36)
- Real-photo check after the fix: not run yet (rerun on 64 photos).


## 2026-10-30 (BW) - Autonomous queue + live dashboard: proposed FMEA rows, tests and checks (scores are PROPOSALS, not reviewed by Michele; all tests NOT RUN)
Proposed FMEA rows (ID, step, failure mode, S/O/D, RPN, level):
- Q1 P6 queue manager loses or duplicates a job across a restart/crash: S9 O3 D4 = 108 ACT. Control: queue state persisted with the job, re-read at start; invariant "no job lost, no double cost".
- Q2 P6 parallelism above what Luma/fal accept: failed clips, billed attempts: S7 O5 D5 = 175 ACT. Control: configurable ceiling, back-off on rate-limit answers, limits measured by test.
- Q3 P6 approval level wrongly set (L2 by mistake) so spend starts unreviewed: S8 O3 D4 = 96. Control: default L0, level change logged and shown on the dashboard.
- Q4 P6 spend threshold overshot because parallel jobs check the cap at the same time: S8 O4 D6 = 192 ACT. Control: reserve the estimated cost before starting a job; pause and ask for approval, never error.
- Q5 P7 QC misses a hallucination in autonomous mode and the video is delivered: S9 O5 D8 = 360 ACT. Control: rework within limits, risk flag to customer, escalation to Michele; stays the top open risk (backlog item 11).
- Q6 P7 automatic rework loops and spends repeatedly: S7 O4 D5 = 140 ACT. Control: max attempts and max cost per job, then escalate.
- Q7 P11 dashboard shows a stale or wrong state, Michele misses an escalation: S8 O3 D6 = 144 ACT. Control: state taken from the single job record, "last update" shown, a heartbeat that raises its own alert.
- Q8 P11 notification flood or one missed notification: S7 O4 D5 = 140 ACT. Control: one notification per event, grouped, acknowledgement kept.
- Q9 all infrastructure degrades unnoticed (disk full, memory, service down, backup stale, certificate or provider balance expiring): S8 O4 D6 = 192 ACT. Control: scheduled checks below.
- Q10 all provider or model changes behaviour silently (judge verdicts, narration, clip quality) or a model ID is retired: S7 O4 D7 = 196 ACT. Control: weekly judge calibration control test (about EUR 0.05), model availability probe.
- Q11 all settings changed from the dashboard by someone without the right: S8 O3 D5 = 120 ACT. Control: stronger access key before go-live, changes logged.
Proposed tests (Appendix T, section G/H), all NOT RUN: T-G6 queue order and no loss across a restart; T-G7 concurrency ceiling respected with fake providers; T-G8 threshold reached -> queue pauses, resumes after approval, partner sees no error; T-G9 approval levels L0/L1/L2 behave as defined; T-G10 dashboard shows every job state within a few seconds and each action button works; T-G11 rework limit and escalation; T-G12 infrastructure and model checks raise a notification when a check is forced to fail.
Proposed control-plan additions (maintenance inside the automation): disk and memory, services alive, backup_jobs.sh freshness, certificate expiry, provider balances (Luma, fal, Anthropic, ElevenLabs), model availability probe, judge calibration control test, stuck-job watchdog.
Invariants for every test: no job lost, no double cost, final state correct and visible, operator informed once.


## 2026-10-30 (BX) - Partner limit as a setting (p18)
- test_partner_rate_limit: default, valid and invalid values, endpoint uses the setting, one reader of the env value, pilot tool one agency. test_partner_rate_limit.py RESULT: ALL PASS (10/10)
test_partner_failure.py RESULT: ALL PASS (20/20)
test_upscale_default.py RESULT: ALL PASS (15/15)
test_relinx_loader.py 
test_photo_filters.py RESULT: ALL PASS (76/76)
- FMEA note (proposal, not reviewed): a pilot with a lifted limit removes the protection against a partner loop; the per-job and daily spend limits of the queue project are the replacement control. Not built yet.


## 2026-10-30 (BY) - Video library tests
- test_video_library: finds only finished jobs with a file, groups by agency name, dry run writes nothing, copy is byte-identical, jobs/ untouched, second run copies nothing and keeps the review, publish gives a random-name https link, no delete or move call. test_video_library.py RESULT: ALL PASS (13/13)
- Not run on real data yet.


## 2026-10-30 — Luma end-frame ("director") experiment: risk rows and tests (PROPOSALS, scores not reviewed)
- Proposed FMEA rows: Q12 Luma invents or animates elements absent from the photo when only a start frame is given (ghost curtain scene 1, second tap scene 4 of job 91056c3e): S8 O5 D5 RPN 200 ACT; control: end frame + geometry gate + clip QC (NOT in production). Q13 end frame invents content or differs in colour/light from the start frame: S8 O4 D4 RPN 128 ACT; control: generate from the real start frame, global colour match, Claude QC + geometric check. Q14 end frame too similar (static clip) or sideways (slide): S5 O5 D4 RPN 100 ACT; control: geometry gate (thresholds proposed). Q15 dependency on image-generation providers (fal queue, model availability) and per-image cost: S5 O3 D3 RPN 45.
- Tests: T-H1 validation batch (6 scenes of listing 1312 + a second listing, criteria fixed beforehand): NOT RUN. T-H2 director flow with simulated model answers (sandbox only: scale too low, sideways drift, pass): PASS in sandbox, NOT run on the server. T-H3 geometry measurement on synthetic zoom/shift images (sandbox): PASS; on real pairs: 6 measured, indicator only (global similarity model, inlier share 37-60%).
- Real evidence so far (n=1 per scene): clips with the director end frame: scene 1 steady motion (last/first second 1.07), scene 4 still accelerating (2.42); Michele's eye: videos fine, no ghost curtain or second tap reported. Not proven reliable.
- Invariants touched: final state correct and visible; no double cost (each retry of a still is a paid call: cap 3 attempts).
- Scores remain proposals until reviewed by the user; scoreboard totals NOT recomputed here.


## 2026-10-30 (evening) — End-frame experiment: results and what they do and do not show (PROPOSALS, scores not reviewed)
- Tests: T-H1 validation batch: NOT RUN. T-H4 bake-off of five image generators (30 single attempts, scenes 1 and 4 of job 91056c3e): RUN, uni-1 2/6, nb2 1/6, kontext 0/6, qwen 0/6, depth 0/6; thresholds are proposals. T-H5 full director loop, 6 rounds (nb2, uni-1, uni-1): scene 1 3/3, scene 4 2/3; n too small to claim a rate. T-H6 two Luma clips from loop frames: both judged worse by Michele (zig-zag; door and radiator deformed near the end), n=1 each, so Luma variance is not separated from frame quality. T-H7 incoherence metric (global alignment residual + optical flow) as a predictor: FAIL as a gate, does not separate the two good clips from the two bad ones.
- Row Q13 (end frame invents objects / colour mismatch): evidence says the Claude check does not see deformation of edge objects (door, radiator); S/O/D not re-scored here. Q12 (ghost animation) remains open: no clip test of the curtain scene with the new frames was reported by Michele.
- New proposed row Q16: end frame that passes every check still yields a clip with zig-zag path or deformed objects (S6 O4 D6 = 144, ACT, proposal). Control proposed: evaluate the PRODUCED CLIP (flow-based speed/path profile plus Claude on key frames), regenerate up to 3 times, then cautious movement and a report flag. Not built.
- Invariants: no double cost (cap attempts and per-scene spend), operator informed once (flag in report).
- Scores remain proposals until reviewed by the user; scoreboard totals NOT recomputed here.


## 2026-11-02 — Lean set-up decision and clip evaluator: tests and rows (PROPOSALS, scores not reviewed)
- T-H8 Next Scene LoRA as end-frame generator (6 attempts): FAIL, scale 1.0, no forward move. T-H9 clip evaluator first run (12 clips, 6 key frames): content check caught 1 of 4 defects known by eye (ghost curtain: yes; second tap, zig-zag, door/radiator deformation: no); motion metric separates acceleration (originals 3.46-7.59, end-frame clips 1.35-1.9, one 3.98) but not zig-zag. T-H9b the same with 12 frames and an inventory prompt: NOT RUN. No thresholds adopted yet.
- Row Q16 (a clip with a defect passes every automatic check): the first evaluator run would have passed 3 of 4 known-defective clips on content: ACT stays open, proposal S6 O4 D7 = 168. Control proposed: clip evaluation + regeneration cap + cautious movement + report flag; not built. Q12-Q15 unchanged (end frame parked, flag off).
- Invariants: no double cost (cap attempts and spend per scene before enabling regeneration), operator informed once (report flag).
- Scores remain proposals until reviewed by the user; scoreboard totals NOT recomputed here.


## 2026-11-02 (evening) — Clip evaluator, 12 frames: ground truth vs Michele's eye (PROPOSALS, scores not reviewed)
- T-H9b RUN (12 key frames + object inventory, 6 clips): correct 2, missed 2 (second tap; door/radiator deformation), false alarm 1 (object hidden behind a chair by parallax), not verified 1. Precision/recall cannot be claimed on n=6. T-H10 evaluator in shadow mode on real jobs: NOT RUN (not built).
- Row Q16 stays open (proposal S6 O4 D7 = 168, ACT): a defective clip can still pass the content check; the physical rule on edges is untested on the server. New proposed row Q17: false alarm from occlusion (S3 O5 D3 = 45): triggers an unnecessary regeneration (cost) if the evaluator is given authority. Control: shadow mode first, measure, then act.
- Scores remain proposals until reviewed by the user; scoreboard totals NOT recomputed here.


## 2026-11-02 (late morning) — Retention by disk capacity, positive prompt as standard: tests (PROPOSALS, scores not reviewed)
- T-RET1..T-RET12 test_retention_policy.py: 12/12 PASS in the sandbox (policy only; nothing is deleted by the test). NOT run on the server. NOT run: a real cleanup on the server with the disk above the high-water mark.
- T-DV1..T-DV24 test_described_view.py: 24/24 PASS in the sandbox with a faked Claude. NOT run: a real Luma clip with the new prompt, outdoor/elevated wording, the real cost of the description.
- Existing suite in the sandbox: the same 10 test files fail before and after (modules missing in the sandbox: test_batch_redo, test_download_retry, test_draft_check, test_end_frame, test_extract_truncation, test_foreground_risk, test_furnished_check, test_label_first, test_luma, test_scene_facts). To be run on the server after the deploy.
- New failure modes (proposals, S/O/D not reviewed): FM-RET: the automatic cleanup deletes a job that was still needed (S9, O3, D4 = 108, ACT; control: keep flag, 14-day floor, only above 80%, nightly backup); FM-DV: the described last view contains something that is not in the photo and Luma reproduces it (S5, O4, D6 = 120, ACT; control: clip QC, PVS_POSITIVE_PROMPT=0). Scores remain proposals until reviewed; scoreboard totals NOT recomputed here.


## 2026-11-02 (late morning) — Positive prompt + described last view: tests (PROPOSALS, scores not reviewed)
- T-H11 positive rules + Claude description of the expected last view, Luma ray-3.2 1080p, production clip QC as judge, n=2 per scene, job 91056c3e: scene 4 pass, pass (baseline flag: second tap); scene 1 flag, reject (baseline reject: ghost curtain). Human check of the 4 clips by Michele: NOT YET RECORDED. T-H12 same plus a positive straight movement token on scene 1: NOT RUN.
- Row Q12 (ghost animation / invented elements) stays open (S8 O5 D5 = 200, ACT, proposal): the bathroom improved in 2/2, the living room did not (0/2 pass), and the judge is the imperfect production QC; no rate can be claimed from n=2.
- Scores remain proposals until reviewed by the user; scoreboard totals NOT recomputed here.


## 2026-11-02 (14:36) — p25 deployed; live-test incident
- T-DV and T-RET suites PASS on the server (12/12, 24/24). Still NOT run: a real clip with the new prompt; a real cleanup above the 80% mark; the keep button in the library (UI wiring checked by source only).
- Incident IN-1: test_batch_redo.py (live integration test against production) was run by mistake in a verification block: 3 real Luma clips, about EUR 3.3 (estimate), job a49a2b7d left in awaiting_approval. Control added: live tests only with the operator's explicit OK (proposal; scores not reviewed).

## 2026-11-03 - p27-p39: risk rows, tests and status (PROPOSALS, scores not reviewed by Michele; "not run" stays "not run")

**New / changed FMEA rows (proposals)**
| Row | Failure mode | S | O | D | RPN | Level | Control / test |
|---|---|---|---|---|---|---|---|
| F-DIR1 | Director picks a forward target at one side of the photo -> Luma turns the camera and invents what lies beyond (job 3fcff5a9 scene 2) | 7 | 5 | 4 | 140 | ACT | p37 retargets to the centre; MD71-MD75 PASS (sandbox + server). NOT run on a new real clip. |
| F-DIR2 | High viewpoint looking down is pushed forward like a ground view (scene 5 of 3fcff5a9) | 6 | 4 | 4 | 96 | open | p38 (aerial prompt + director prompt); AF12, MD76 PASS (source-text level). NOT run on a real clip. |
| F-PHOTO1 | Illustrations / renders animated into cartoons (job 50472245 scenes 0-1) | 8 | 4 | 3 | 96 | open | p35 photo-source filter, cap 60 photos; AF1-AF12 PASS. NOT run on a real listing with renders. |
| F-NARR1 | Narration generic / no place named / light repeated (de90cbaf, 1337, 1189, 1252) | 5 | 6 | 3 | 90 | open | p36 + p37; NP1-NP10 PASS (prompt text and validator). Real evidence: three drafts after p36 name the place and use concrete facts; light limit (p37) NOT yet seen on a real draft. |
| F-FEAS1 | Empty rooms without labels produce an unusable video; or arrangement judged "empty" by mistake blocks a good listing | 6 | 5 | 5 | 150 | ACT | p39 unlabeled_empty_rooms + photo_audit; F1-F10 PASS. NOT run on a real listing: false-positive rate unknown. Accepted until the pilot data (2026-11-03). |
| F-SEC1 | Secret (API keys) committed by git add -A (the .env.bak_limit near-miss) | 9 | 3 | 2 | 54 | ACT (S>=9) | GitHub push protection blocked it (evidence: GH013 on 2026-11-03); .gitignore .env.bak*; staging guard in every commit block; NO secret was published. |
| F-OPS1 | An integration test run by mistake against the live instance spends money (test_batch_redo, second time, ~3.4 EUR, job 10e6e3b5) | 4 | 4 | 3 | 48 | open | Rule: never in generic verification blocks (backlog 2026-11-02). Still not protected in code: proposal to move it to the test instance or require a confirmation. |
| F-REWORK2 | Reworked clip accepted without QC | 7 | 3 | 3 | 63 | open | p33 gate. RQ1-RQ11 PASS on source text; NOT run on a real rework (the three jobs parked at QC were first generations). |

**Test status (sandbox = fakes; server = output seen)**
- test_movement_director MD1-MD76: PASS (server output seen up to p38). test_narration_place NP1-NP10: PASS (server). test_aerial_filter AF1-AF12: PASS (server). test_feasibility F1-F10: PASS (server, 2026-11-03). test_gial_rename GR1-GR5: PASS (server). test_scene_script 85/85, test_block_narration 75/75, test_rework_qc RQ1-RQ11, test_furnished_check 15/15, test_selection_report 29/29, test_photo_filters 76/76, test_standard_3b 32/32, test_partner_failure 20/20: PASS on the server after p39.
- FAIL / not run: test_anchor_direction C4/C5 FAIL on the server (PVS_DIRECTOR=1 in .env, needs the variable cleared inside the test); test_foreground_risk gave no output; test_batch_redo must NOT be run (live integration); photo_quality_probe NOT run; real end-to-end of p33-p39 on a listing NOT run yet (drafts block 396 pending).
- Real-listing evidence so far: three GIAL videos generated with p29-p36 (afa4c2e7 and 3fcff5a9 parked at the first-generation QC, c6b0bfd6 done without rework). The invariant "no job lost" held; costs were measured per job in the app (see status.md); the invariant "operator informed once" is NOT evidenced for the new QC parking.

**Scoreboard**: not recomputed (manual). Open ACT rows added today: F-DIR1, F-FEAS1, F-SEC1 (the last one controlled).

## 2026-11-04 - Prompt Luma, misura di velocita', analisi prompt (PROPOSALS, scores not reviewed by Michele; "not run" stays "not run")
- Nuovi test automatici, tutti PASS in locale e sul server: `test_prompt_ab.py` (T1-T25b), `test_clip_speed_probe.py` (P1-P3), `test_movement_director.py` (MD77-MD79: near-target standard, `PVS_DIRECTOR_NEAR=0` = vecchio), `test_described_view.py` (DV-NM1/NM2, DV-N1/N2).
- Rischio nuovo: "outlier di velocita' non rilevato prima del cliente". Controllo: misura di velocita' (AUC 0,96-0,98 sulle etichette di Michele a 360p). Stato: misurata a posteriori, NON ancora agganciata alla pipeline; soglie non calibrate su 1080p. Test 1080p: not run.
- Rischio nuovo: cambio di default sul percorso principale (B+N). Punto di ritorno `d6ecccf`. Test end-to-end a 1080p con annunci completi: not run.

## 2026-11-04 - Scene risk registry and clip-prompt findings (scores are PROPOSALS, not reviewed by Michele)

**FMEA rows (proposed):**
- Q5 (existing, QC misses a hallucination and the video is delivered, S9 O5 D8 = 360, ACT): new evidence: rotation, "backward" and invented rooms recur on the same scenes with any prompt, so the cause is partly scene-level and random. Control added: scene risk registry (shadow mode, records only; it does not reduce O or D until it is used). Keep 360 until a detector and registry are proven on real jobs.
- R1 registry write breaks a job: S8 O2 D3 = 48. Control: record() never raises, every hook in try/except. Test S7, S13.
- R2 registry polluted by test or fake data: S3 O4 D3 = 36 (happened once on 2026-11-04). Control: no recording from test_*.py or fake providers; the polluted file was moved to /tmp. Tests S6, S15b.
- R3 detector false alarms cause unnecessary rework cost: S4 O5 D3 = 60 (about 40% on labelled clips). Control: rework budget limits; no auto-rework on the detector.
- R4 registry biases selection (avoided scenes stop being observed): S5 O4 D6 = 120 ACT when selector use is built. Control to decide: exploration share. Accepted for now: nothing reads the registry.

**Tests:**
- PASS (output seen on the server 2026-11-04 22:26): test_scene_risk S1-S16 plus S15b, FAILS: 0; test_rework_qc 11; test_clip_qc 44; test_scene_rework 77 (run locally, same result expected on the server after the pull).
- NOT RUN: a real production job end to end with B+N1+NEAR+EYE and the registry hooks; behaviour of the first-generation hook with a real QC "failed" clip; restart under load; the systemd "activating" state.
- Four invariants (no job lost, no double cost, final state correct and visible, operator informed once): the registry adds no cost and no state; verified only by the unit tests above.

## 2026-11-05 - Clip acceptance standard (shadow mode) and validation (scores are PROPOSALS, not reviewed by Michele)

**FMEA rows (proposed):**
- Q5 (existing, QC misses a hallucination, S9 O5 D8 = 360, ACT): new control in shadow mode (standard v0). In-sample it would reject 74% of bad clips at 12.5% false rejects. Do NOT lower O or D until the validation batch and a real enforced run exist. Keep 360.
- S1 shadow hook breaks the existing QC or a job: S8 O2 D3 = 48. Control: hook in try/except inside analyse_output, evaluate() never raises, kill switch PVS_STANDARD_SHADOW=0, verdict code untouched. Tests S7, S17.
- S2 judge cost not under control (a second Claude call per clip): S4 O4 D3 = 48. Control: usage merged into the job's claude_usage; measure the real cost per clip (NOT measured yet).
- S3 false rejects once enforced (good clips rejected, retries cost money): S5 O4 D4 = 80 (in-sample 12.5%). Control: validation criteria before activation, one retry cap, 12 EUR per video cap. Not active yet.
- S4 tracking lost, geometry silently not measured: S4 O4 D3 = 48. Control: recorded as geo_ok false and counted in summary(); never a reject alone. Test S8.
- S5 shadow data polluted by tests or fake providers: S3 O3 D3 = 27. Control: never evaluated from test_*.py or with PVS_FAKE_PROVIDERS=1. Test S14.

**Tests:**
- PASS (output seen on the server 2026-11-05 about 15:45): test_clip_standard S1-S18 FAILS 0; test_exp_rotation FAILS 0; test_rework_qc ALL PASS; test_exp_validate FAILS 0 (V1-V7). The "could not evaluate missing.mp4" line is the expected message of test S7.
- NOT RUN / UNKNOWN: a real production job end to end with the shadow hook (no `standard_shadow` seen in a real job yet); the validation batch result (running); enforcement and retry (not built); the rework path producing standard_shadow (same function, not observed).
- Four invariants (no job lost, no double cost, final state correct and visible, operator informed once): the shadow adds one Claude call per clip (cost counted in claude_usage, amount not yet measured), no state, no verdict. Verified only by the unit tests above.
- Scoreboard in section 8 not recomputed (manual).

## 2026-11-05 evening - FMEA/test updates (scores are PROPOSALS, not reviewed by Michele)
- NEW row A1 "Auto-rework spends money twice / loops": S6 O3 D3 -> RPN 54. Control: one per scene (auto_reworked), rework budget (rework_policy), still-reject -> operator. Tests A1-A15 PASS (unit + source wiring); real-job test NOT RUN.
- NEW row A2 "Auto-rework bypasses a pending review": S7 O2 D3 -> RPN 42. Control: plan() refuses if any flagged/failed/non-measured reject. Test A4-A7 PASS.
- NEW row A3 "Duplicate regeneration of an already-done listing (credit waste)": S5 O5 D2 -> RPN 50 (occurred: ~17.4 EUR). Control: gial_start duplicate guard. test_gial_start S10-S13 PASS.
- NEW row A4 "Test depends on .env (false FAIL)": S2 O3 D2. Control: tests set switches explicitly. test_standard_enforce E1 PASS after fix (ed5960f).
- Q-rows: judge-based false reject 17.9% / recall 52% (validation, 360p) -> judge not enforced; ACT row for undetected content hallucinations (S7, D8) - accepted risk until second view/3D, to be dated by Michele.
- Four invariants for A1: no job lost (PASS unit), no double cost (not run on real job), final state correct/visible (not run), operator informed once (not run).
- Scoreboard: tests added today 15 + 4 (gial) PASS, 0 FAIL; real-job tests of auto-rework NOT RUN.

## 2026-11-06 - Automation rows and tests (scores are PROPOSALS, not reviewed by Michele; "not run" stays "not run")
- NEW A5 "Flag auto-approval lets a real defect reach the client": S6 O4 D5 -> RPN 120 (ACT). Control: all-or-none, minor only, no person words, space_matches, review list + notification, delivery stays manual. Tests B1-B19 (test_auto_rework) PASS (unit). Real-job: approvals seen on the test instance; no production job yet.
- NEW A6 "Auto-start spends over the cap or restarts a done listing": S6 O3 D3 -> 54. Control: 24 h cap, MAX_ACTIVE, NOT_BEFORE, duplicate guard. Tests S1-S24 PASS (server, 2026-11-06). Production run NOT RUN (switch off).
- NEW A7 "Server restarted while a job generates": S6 O4 D4 -> 96. OCCURRED 2026-11-06 (1336). Control: resume-interrupted (only missing scenes paid); deploy blocks now stop when /operator/status shows active > 0. Live restart test T-A5 for partner jobs still open.
- NEW A8 "Automatic release delivers a video without approval": S8 O2 D3 -> 48. Control: default manual; auto release only with no pending scenes. Test S22-S24 PASS (unit); real run NOT RUN.
- NEW A9 "Updated file not on the server / older upload": S4 O5 D2 -> 40. OCCURRED twice 2026-11-06. Control: size check + grep + tests in the deploy block.
- NEW A10 "Test-instance cost shown at 1080p price": S2 O6 D2 -> 24 (reporting only). Open.
- Test added today: test_accept_renders.py R1-R11 PASS (server 2026-11-06 15:00); listing_url null bug found by the real 1327 run (R11 asserted the code, not null input) and fixed in 1b69b37.
- Scoreboard today: tests PASS on the server: test_accept_renders, test_auto_start, test_auto_rework, test_selection_report 29/29, test_aerial_filter, test_photo_filters 76/76; real-job tests of auto-start in production and automatic release: NOT RUN.

## 2026-11-08 - FMEA rows (PROPOSALS, scores to be reviewed by Michele) and test status
| Failure mode | S | O | D | RPN | Level | Control / test |
|---|---|---|---|---|---|---|
| Finished listing produced again (duplicate cost) | 5 | 6 | 3 | 90 | watch | registry guard, test_listing_registry, test_gial_start (PASS on server); fixed today, 7 prod jobs without number not covered |
| Narration per_scene misalignment not caught | 6 | 6 | 8 | 288 | ACT open | no test, no gate yet |
| Too fast clip not caught by QC | 6 | 6 | 7 | 252 | ACT open | probe measured, not wired |
| Unexplained re-approval after rework | 5 | 4 | 8 | 160 | ACT open | needs event history |
Test status: PASS (server): vision classify, selection report, photo filters, label first, listing registry, gial_start. NOT RUN: label mismatch on a real partner payload; any 1080p test of the new vision; dashboard visual check on a tablet.

## 2026-11-09 Pace fix and review UI - risk rows (PROPOSALS: S/O/D not reviewed by Michele; scoreboard NOT recalculated)
| id | failure | S | O | D | RPN | level | control | test status |
|---|---|---|---|---|---|---|---|---|
| PF1 | pace slows a clip the operator rates giusto | 4 | 7 | 5 | 140 | ACT | limit 26, test instance only, marker keeps the original | label set exists (23); no automatic test |
| PF2 | mci render makes generation slow | 5 | 4 | 3 | 60 | - | render_secs in the marker | 89-117 s measured; full-job run NOT run |
| PF3 | pace skipped when the Claude QC fails | 6 | 2 | 6 | 72 | - | pace moved before the QC (2026-11-09) | P14 PASS (structure); live path PASS once |
| PF4 | QC misses a human figure / mirror person after rework | 8 | 5 | 8 | 320 | ACT | none yet (backlog 1) | no test written |
| PF5 | operator choices lost by the 15 s refresh | 6 | 8 | 3 | 144 | ACT | refresh paused while a review form is open | manual check NOT run |
Tests: test_clip_pace.py 24 checks, 0 FAILS on the server; real-clip end to end (analyse_output) PASS twice; calibration of the speed signals recorded in status.md.

## 2026-11-11 - aggiunte di stato (punteggi = PROPOSTE, non rivisti da Michele; il riepilogo totale NON e' stato ricalcolato)
### Riga FMEA nuova: errore temporaneo del provider durante una clip (caso 1101, fal 502 al caricamento)
Effetto: clip mancante, job fermo in awaiting_approval fino all'operatore. Prima: S=6 O=6 D=3 RPN=108 (ACT, proposta). Controlli ora: 3 ripetizioni del caricamento, un solo rework automatico per scena (auto_reworked), budget del rework, avviso unico se non basta. Dopo (proposta): S=6 O=3 D=3 RPN=54. Il nuovo O vale solo se si conferma su un job reale.
### Riga FMEA nuova: frase su uno spazio diverso da quello mostrato (caso 1334, piano interrato sul bagno)
Prima: S=5 O=5 D=6 RPN=150 (ACT, proposta). Controllo ora: elenco SERVICE_SPACE_KEYWORDS nel validatore dei blocchi + regola nel prompt. Dopo (proposta): S=5 O=3 D=3 RPN=45; lacuna nota: spazi non in elenco, fatti visivi sbagliati (es. "camera con balcone" non visibile).
### Stato dei test (non arrotondato)
PASS: test_auto_rework (incluse A5-A5e), test_upload_retry U1-U3, test_service_spaces S1-S12, test_scene_rework 77/77, test_rework_qc, test_scene_script 85/85, test_voice_priority, test_no_inference, test_scene_facts_rooms, test_scene_facts 19/19. NOT RUN: prova reale con un job che fallisce davvero la clip; prova a scala (campione di narrazione: 1 per annuncio su 1334 e 1101). Falliti gia' prima: test_anchor_direction (2), test_data_dir (1), test_exp_motion_cal (1), test_clip_qc, test_end_frame E16.
### Quattro invarianti (controllo per queste modifiche)
Nessun job perso: il job resta in awaiting_approval se il rework non basta. Nessun doppio costo: il caricamento ripetuto non costa su Luma, un solo rework per scena. Stato finale corretto e visibile: verificato solo con test unitari. Operatore avvisato una volta: invariato, non riprovato su un caso reale.

## 2026-11-11 (sera) - aggiunte di stato (punteggi = PROPOSTE non riviste da Michele; riepilogo totale NON ricalcolato)
### Riga FMEA nuova: consegna al partner di un video non 1080p (360p per errore)
S=9 (ACT per regola S>=9), O=3, D=2, RPN=54 (proposta). Controllo nominato: release_job, unico punto di rilascio (manuale e automatico), rifiuta 409 su istanza a 1080p; force=1 solo a mano; avviso una volta. Test: D1-D5 PASS; prova dal vivo su 4b11d6d7 (copia 360p in produzione) = HTTP 409, released=None, nessun webhook nel log (1 job). NOT RUN: rilascio positivo di un vero 1080p dopo la modifica; percorso force=1; ricezione dell'avviso (da Michele).
### Riga FMEA nuova: job duplicato per lo stesso annuncio (precedente: 1186 e 1280 generati due volte, circa 17 EUR)
S=6 O=5 D=3 RPN=90 prima (proposta); dopo: guardia unica nel registro per le bozze (strumenti interni). Residuo: API partner senza guardia (NOT BUILT), bozze doppie gia' esistenti. Test: G1-G8 PASS (test_dup_guard), W1-W5 PASS (vista Relinx), prova sui dati veri (1336 bloccato, 1101 e 1334 no).
### Narrazione: batteria viva (narration_battery.py)
8 annunci Relinx su 12 elaborati, TOTALE FAIL 0; 4 saltati senza foto (1019, 1328, 1033, 1346). Una rigenerazione per annuncio: non e' una misura di frequenza. Il controllo non vede i fatti visivi sbagliati.
### Invarianti (queste modifiche)
Nessun job perso: la consolidazione copia e non cancella. Nessun doppio costo: guardia e blocco; copie con segno keep. Stato corretto e visibile: delivery_blocked impostato, 409 con messaggio. Operatore avvisato una volta: implementato, NON verificato.

## 2026-11-12 (notte) - stato dei test (verificato con output)
- PASS: test_outdoor_facts O1-O5; test_scene_facts 20/20 (W2 aggiornato, W2b); test_relinx_fulltext L1-L3; test_fake_upload_fault U1-U4; test_upload_fault_clip K1-K3; test_repeat_places P1-P5; test_block_narration 75/75.
- Non provato: recupero automatico del rework dopo clip mancante su un job intero (solo test unitari A5); guasti di Claude, controllo qualita', timeout e voce Google (non simulabile con fake_providers).
- FMEA: nessuna riga ri-valutata in questa sessione; i punteggi S/O/D restano proposte. Righe da rivedere: clip mancante dopo errore di caricamento, testo tagliato nel simulatore, ripetizioni nella voce.

## 2026-11-13 - stato dei test (verificato con output; punteggi FMEA = PROPOSTE non riviste; riepilogo NON ricalcolato)
- PASS (output visto): test_movement_director 90 PASS (MDX1-MDX4 fascia 0.42-0.58); test_release_rule RR1-RR17; test_auto_start S23 aggiornato; py_compile e node --check nel deploy; deploy produzione 7/7 con variabili del processo stampate.
- PASS parziale: foto alternativa end-to-end sul test con primo rifiuto FORZATO (accuratezza QC non provata); avviso "pronto da rilasciare" una volta sul test; target del divano: 5 piani + 1 clip QC pass (campione 1).
- NOT RUN: prova generale in produzione (callback, 429, notifiche); consegna del motivo di rifiuto a Relinx per bozza non idonea; scadenza URL firmati.
- Righe a rischio toccate (stessa-commit rule): rework/foto alternativa, rilascio/consegna, costo (tetto 100 EUR, 2 job), avvio automatico. Controllo: rollback 2c50bad, rilascio manuale, NOT_BEFORE. Da ri-punteggiare con Michele alla prossima revisione.

## 2026-11-16 - stato dei test (verificato con output; punteggi FMEA = PROPOSTE non riviste da Michele; riepilogo NON ricalcolato)
- PASS (output visto): test_rework_safety RS1-RS20 (give_back, crash -> stato di prima, evento nel log, 50 eventi max, cablaggio), test_partner_messages PM1-PM16 (tre codici, italiano, nessun testo tecnico al partner, lingua, endpoint Rifiuta cablato), test_partner_failure 20/20 aggiornato, test_spoken_name SN1-SN8, rilanciati test_auto_start, test_release_rule, test_partner_payload, test_partner_rate_limit.
- PASS dal vivo in produzione (prod_dryrun.py): chiave sbagliata 401; annuncio non idoneo -> failed + webhook con input_not_suitable e messaggio italiano; annuncio 1359 -> avvio automatico, done non rilasciato, nessun webhook prima del rilascio.
- NOT RUN: errore in prima generazione con webhook; endpoint e pulsante Rifiuta; riprova automatica di una scena senza clip su errore vero; rilascio -> webhook completed con video_url; limite partner 429 dal vivo.
- Righe a rischio toccate (stessa-commit rule): rework (conteggio tentativi, crash), riassemblaggio, webhook/feedback al partner, consegna (Rifiuta), narrazione (nome agenzia). Controlli: rollback dc3e83a, rilascio manuale, keep=True su ogni rifiuto, nessun file cancellato. Invarianti: nessun job perso (crash -> stato di prima), nessun doppio costo (tentativo non contato = niente doppio conteggio, riprove limitate a 2), stato finale corretto e visibile (rework_events in dashboard), operatore avvisato una volta (flag needs_operator).

## 2026-11-17 (evening) - render false positives, overlay discard, anchored revoice, director/static plan: rows and test status (PROPOSALS, scores not reviewed by Michele)
Same-commit rule: docs-only commit; the code commits are 955f509, 3ba6a21, 6b1cdeb, 0ad9203, 1d3b1ec. Scoreboard (total RPN, counts) NOT recomputed tonight: stated here rather than invented.
Proposed FMEA rows (S/O/D, RPN, level; ACT = S>=9 or RPN>=100):
- R-RENDER False "render" verdict discards a real photo (cause found: Haiku 4.5). S7 O4 D5 = 140 ACT. Control: Sonnet 5.5 classification + second look (1280 px) on interiors; PVS_VISION_MODEL=legacy rolls back. Tests: test_vision_model ALL PASS, test_render_banner ALL PASS (code); replay job 4bb3675e PASS on the test instance (6 categories). NOT RUN live: true-render positive example, photo 8 emptyroom, cost per listing.
- R-OVERLAY Watermark/agency logo left in a partner job reaches Luma (hallucination, clash with our logo). S6 O3 D5 = 90. Control: discard in partner jobs via the quality judge (reject_overlay). Test: test_overlay_reject ALL PASS (code). NOT RUN on a real photo.
- R-ANCHOR Anchored narration overwritten or voided (endpoint /narration sets timeline None; narration.mp3 is the only audio track of URL jobs). S8 O3 D6 = 144 ACT. Control: POST /narration/revoice-anchored (1d3b1ec), previous voice and video kept on failure. Tests: test_revoice 8/8 (fake TTS), test_block_narration 75/75, test_anchor_timeline 102/102 (sandbox); live: fd52a881 done, aligned voice accepted by Michele by ear. OPEN: guard/redirect for "Rigenera narrazione" on anchored jobs; room-word check on the final audio not run; planner logic duplicated with _block_narration (architecture debt).
- R-DIRJSON Director answer is invalid JSON (unclosed last string) -> safe_plan static. S7 O5 D6 = 210 ACT. Control: NONE yet (planned: repair the closing quote, retry once). Test: not written, NOT RUN. Seen on 2 of 6 scenes of fd52a881.
- R-STATIC Static plan uses the subtle_rotate token (micro-parallax 10 degrees) and Luma renders a slight rotation with hallucination. S7 O5 D5 = 175 ACT. Control: NONE yet (planned: locked-off wording; 3-variant comparison, about 3.3 EUR, needs Michele's OK). Test NOT RUN. Luma contact call in a couple of days.
- R-ROOMS Core rooms missing after photo discards (no automatic guard). S7 O4 D7 = 196 ACT. Control: NONE yet (planned: automatic notification, no manual stop). NOT RUN.
- R-DUPE Same logic duplicated (revoice vs _block_narration). S4 O4 D6 = 96 (accepted for now, date 2026-11-17).
Incident log: 2026-11-17 20:07-20:30 wrong advice ("Rigenera narrazione" on an anchored job), then moving narration.mp3 left the video without voice for minutes. Four invariants: no job lost OK; no double cost: the voice was paid more than once (the narration regeneration, then the revoice; the audio-only run skipped every scene, so no TTS); final state correct and visible: fixed by revoice; operator informed once: not applicable (manual session).
Test status additions: test_render_banner, test_overlay_reject, test_vision_model, test_revoice = ALL PASS (code level); test_vision_classify and test_photo_filters pinned to PVS_VISION_MODEL=legacy; everything else regression 0 FAIL in the sandbox. Live tests NOT RUN: corridor rule, banner, watermark discard, portrait refusal (failure_code unsupported_format), agency_text_removed, error webhook, logo on a Relinx video, trim on a new job.

## 2026-11-19 (morning) - director repair, Aoede default, room guard: rows and test status (PROPOSALS, scores not reviewed by Michele)
Same-commit rule: docs-only commit; code commits aaffca2, 31b8c41, 3f52a5e, ae684f1. Scoreboard NOT recomputed (stated rather than invented).
- R-DIRJSON (was 210 ACT): control now exists at code level (repair of the unclosed string + one retry, aaffca2). Tests MDJ1-MDJ9 ALL PASS (sandbox, fake answers). NOT RUN on a real job. Proposed re-score: D6 -> D4 only after one live job shows `repaired_json` or `retried` in the director history. Until then the score stays 210.
- R-ROOMS (was 196 ACT): control now exists (ae684f1): advisory in new-job alert, release notice and operator page, never blocks. Tests RG1-RG8 PASS (sandbox and server). NOT RUN live. It detects, it does not prevent: residual risk is a missing room released by a distracted operator. Proposed D7 -> D4 after one live job. Accepted limitation: studio flats can trigger it falsely.
- New R-VOICE Default voice rejected by the partner (Relinx called the previous one artificial). Control: PVS_DEFAULT_VOICE knob, Aoede set 2026-11-19; test_default_voice 7/7; live revoice of fd52a881 OK. Partner feedback on Aoede NOT received. S5 O5 D4 = 100 ACT (proposal).
- R-HIGHLIGHTS-SCOPE (feature stopped): patch exists, 14 tests pass in the sandbox, NOT deployed, requirements unconfirmed. No risk row until it is released.
- R-STATIC (175 ACT) unchanged: no control yet; the 3-variant test needs Michele's OK (about 3.3 EUR).
Test status: test_room_guard RG1-RG8 PASS; test_movement_director MDJ1-MDJ9 PASS; test_default_voice 7/7 PASS. The Wed 18/11 Relinx test is recorded as "went well" per Michele, without evidence attached: not counted as a PASS.
Invariants for the room guard: no job lost OK (it never changes state); no double cost OK; final state visible OK (dashboard row); operator informed once per event (two notices exist: new job and ready to release, by design).

## 2026-11-19 (10:15) - rilascio 9 (459fffa): rows and test status (PROPOSALS)
- R-ANCHOR (was 144 ACT): two paths that voided or skipped the aligned narration are closed in code: /narration refuses finished anchored jobs, redo-audio-only routes them to the revoice. Tests AR1-AR8 PASS (server). NOT RUN live (Marino). Proposed D6 -> D4 only after the live check. Score stays 144 until then.
- Test status: test_anchored_routes AR1-AR8 PASS. Live: NOT RUN.
- Architecture check: the aligned-narration decision now lives in two small helpers (_narration_regen_block, _audio_only_route) and one revoice implementation (run_revoice_anchored), used by both entry points. Known remaining duplicate: revoice_blocks (listing_scraper) repeats part of _block_narration (R-DUPE, accepted).

## 2026-11-19 (14:45) - rilascio 10 (0bb4d54): test status (PROPOSALS)
- test_scene_numbers SN1-SN4 PASS (server). Live/browser: NOT RUN. Nessun rischio nuovo: solo testi.
- Fornitore (nuova riga proposta) R-LUMA-DEP: dipendenza da un solo motore video (nessun altro modello nell'API, nessun seed, 21-29% di clip con difetti nei test, impegno enterprise non disponibile al nostro stadio). S8 O7 D4 = 224 ACT (proposal). Controlli esistenti: rilevamento e rifiuto, rework automatico, revisione manuale prima del rilascio. Controlli da valutare: filtro 360p (da misurare), ripiego manuale con altri modelli (da chiarire). Non rivisto da Michele.
- QC testi 500/600: verificato nel codice del server, non con un job reale.

## 2026-11-19 - risultati e righe proposte
Eseguiti oggi: RG1-RG12 PASS, AR1-AR8 PASS, SN1-SN4 PASS (server). Pronunce: 8 su 8 PASS (funzione vera, entrambi gli ordini). Istanza di test: logo da API PASS, agenzia per partner PASS, agency_text_removed PASS.
Restano "not run": generation_failed, Rifiuta con webhook, completed con video_url su Relinx, firma URL logo reale, foto (corridoio, banner, watermark, verticali, render, bande).
Righe FMEA PROPOSTE (S/O/D non riviste da Michele): nome agenzia pronunciato male S4 O6 D7 RPN 168 ACT (controllo: pronuncia validata per agenzia + notifica, da costruire); logo mancante su nuova agenzia S3 O4 D5 RPN 60 (controllo: avviso); esito webhook non registrato S5 O4 D8 RPN 160 ACT (controllo: salvare l'esito, da costruire). Ri-punteggio completo FMEA e cruscotto: NON fatto oggi.

## 2026-11-19 sera: workflow nuova agenzia e pronunce IPA (proposte, non ancora riviste da Michele)

Test eseguiti con evidenza: AW1-AW24 (test_agency_workflow) 24/24 PASS e IP1-IP8 (test_ipa_pronunciation) 8/8 PASS sul server; prova dal vivo T1b/T2 sull'istanza di test: nuova agenzia creata non validata, una notifica (mail e push), scheda nei dati, Ascolta HTTP 200, Conferma validata. Test NON eseguiti: blocco rilascio automatico su video finito di agenzia non validata (solo AW18 sul codice); logo da URL firmato reale; scheda a schermo.

Proposta di riga FMEA (S/O/D da rivedere con Michele): "pronuncia del nome agenzia sbagliata o non validata in un video consegnato". Gravita' 6 (video presentabile ma nome storpiato davanti all'agenzia), occorrenza 5 (nomi stranieri e sigle, visto con THRINAKIE e BUILDINGCASE), rilevabilita' 4 (scheda di validazione + blocco rilascio + ascolto, ma blocco non provato dal vivo) = RPN 120 = livello ACT. Controllo: scheda "Nuove agenzie da validare", rilascio fermo fino alla conferma, regola IPA nel file globale. Test collegati: AW1-AW24, IP1-IP8, T2 (live). Test mancante: rilascio fermo su video finito.
Invarianti: nessun job perso (la notifica non blocca mai il job), nessun doppio costo (Ascolta costa pochi centesimi di voce, una notifica per agenzia), stato finale visibile (scheda + etichetta "agenzia da validare" sulla riga del job), operatore informato una volta (setup_notified).
Rischio nuovo introdotto: la patch IPA tocca il percorso voce di ogni video; mitigato da IP7 (SSML end to end), non ancora provato su un video completo in produzione.
Test vecchi che falliscono gia' prima: test_tts_sanitize G3/E1/U10, test_selection_report C1/C3 (stato "FAIL noto", non arrotondato a PASS).

## 2026-11-20 - incidente 401 e difetto del prompt dei blocchi (proposte, S/O/D NON riviste da Michele)

Test eseguiti con evidenza: PL1-PL7 (test_partner_auth_log) PASS in sandbox; sul server verificato il comportamento reale (un 401 scrive la riga [PartnerAuth], K2 e V3). R6 di test_partner_rate_limit rotto da una mia modifica a relinx_pilot_check.py e riparato in 0a7ad63. PH (test_prompt_placeholders) 11/11 in sandbox e sul server (F1 e V3), 8/11 sul codice precedente; U10 PASS. Test vecchi ancora FAIL noti: G3, E1, C1, C3 (non arrotondati a PASS).
NON eseguito: un video completo con la nuova narrazione (voce e clip); un invio reale di Relinx con la chiave valida; notifica dopo 401 ripetuti (non esiste).
Righe FMEA proposte: (1) "401 sul percorso partner per chiave non valida lato partner": S7 O5 D6 RPN 210 ACT; controlli: log [PartnerAuth] (fatto), notifica dopo 401 ripetuti (da costruire), registro consegne chiavi e canale sicuro (da costruire); test: PL1-PL7. (2) "chiave partner non recuperabile o consegnata senza traccia": S6 O6 D8 RPN 288 ACT; controlli: registro consegne e rotazione (da costruire). (3) "prompt di narrazione con segnaposto non sostituito, regole mancanti": prima della correzione S5 O10 D8 RPN 400 ACT (presente dal 12/11 al 20/11, non rilevato per 8 giorni); dopo correzione e test PH: S5 O2 D2 RPN 20; controllo: test_prompt_placeholders nel giro dei test.
Invarianti per l'incidente 401: nessun job perso (un 401 non crea job), nessun doppio costo, stato finale visibile (il CRM mostrava l'errore, noi non vedevamo nulla: da qui il log), operatore informato una volta (non ancora: serve la notifica).
Scoreboard (ACT aperte, RPN totale, test PASS/FAIL/non eseguiti): non ricalcolato oggi, da rifare alla prossima revisione; non arrotondato.

## 2026-11-20 pomeriggio - avviso 401 e webhook con tentativi (proposte, S/O/D NON riviste da Michele)

Test eseguiti con evidenza (output dei comandi): PA1-PA14 (test_partner_auth_alert) 14/14 sul server (T-3); PW1-PW20 (test_partner_webhook) 20/20 sul server (W-7); regressione: nessun FAIL nei test partner, failed_clips, fake_providers, prompt, agency_workflow sul server; suite completa in sandbox identica prima e dopo. Dal vivo: avviso 401 con mail inviata (V4).
NON eseguito: fallimento reale di webhook in produzione; ripresa dopo riavvio con consegna pendente; mail "webhook non consegnato"; ricezione della push 401; RK1-RK11 solo in sandbox (rotazione non applicata).
FMEA aggiornate (proposte): (1) "401 sul percorso partner": con il controllo "avviso dopo 401" costruito, D da 6 a 3: S7 O5 D3 RPN 105, resta ACT (RPN>=100); controlli: log [PartnerAuth], avviso unico, registro consegne chiavi e canale sicuro (da costruire). (2) "webhook di consegna non arriva al partner" (nuova): prima S6 O5 D8 RPN 240 ACT (un solo tentativo, esito nel log, nessun avviso); dopo f088cce S6 O3 D3 RPN 54 (4 tentativi, esito salvato, avviso); da provare dal vivo. (3) "chiave partner non recuperabile": invariata S6 O6 D8 RPN 288 ACT; la rotazione e' pronta ma non applicata.
Invarianti per il webhook: nessun job perso (il webhook non cambia mai lo stato del video), nessun doppio costo (nessun costo), stato finale visibile (job["webhook_delivery"]), operatore informato una volta (un avviso solo se falliscono tutti i tentativi).
Scoreboard: non ricalcolato, da rifare alla prossima revisione; non arrotondato.


<!-- agg-2026-11-20 -->
### 2026-11-20 - Test aggiunti e risultati (prova = output incollato da Michele il 20/11, salvo dove scritto)
| Test | Cosa verifica | Esito |
|---|---|---|
| test_stuck_jobs SJ1-SJ13 | monitor job fermi | 13/13 PASS |
| test_fake_google_tts G1-G7 | voce Google finta | 7/7 PASS |
| fake_failure_paths T3, T2 | foto insufficienti, rifiuto operatore | PASS |
| fake_failure_paths T1 | tutte le clip falliscono | giudizio: rischio accettato 2026-11-20 |
| fake_webhook_fail W1-W9 | webhook non raggiungibile + riavvio | 10/10 PASS |
| fake_idempotency I1-I4 | richieste ripetute, doppioni, nuovo tentativo dopo fallimento | 10/10 PASS |
| fake_partial_clips P1-P2 | clip in parte fallite, rifacimento delle sole mancanti | 11 PASS / 1 FAIL (P1e = difetto del test, vedi sopra) |
| test_operator_inbox OI1-OI17, CAP1-CAP5 | casella dashboard, un solo punto di scrittura, avviso tetto una volta | 23/23 PASS (eseguito nella mia copia e sul server) |
| test_exp_res_compare R1-R11 | strumento test 360p, tetto di spesa rigido | 11/11 PASS (server) |
| Prova dal vivo casella | sezione presente, nessun errore | visto; avviso reale in produzione NON ancora visto |
| Test 360p contro 1080p | scene rischiose a 360p lo sono anche a 1080p | AVVIATO, esito non noto |

Quattro invarianti (nessun job perso, nessun doppio costo, stato finale corretto e visibile, operatore avvisato una volta): rispettate nei test sopra, con due eccezioni note: clip mancanti (due mail, accettato) e tutte le clip fallite (job in attesa, accettato). FMEA: righe da rivalutare con Michele (webhook non consegnato, richiesta ripetuta, tetto di spesa senza avviso, job fermi, clip in parte fallite); i punteggi qui NON sono stati cambiati.

### 2026-11-23 - Test aggiunti e risultati (prova = output incollato da Michele il 23/11, salvo dove scritto)
| Test | Cosa verifica | Esito |
|---|---|---|
| test_luma_credits L1-L22 | saldo Luma, un solo lettore, banner, avviso, manutenzione, simulatore | FAILS 0 (server) |
| test_heartbeat_watchdog W1-W17 | soglia 30 minuti, ripetizione 6 ore, azzeramento, invio fallito, file rotti, un solo lettore | FAILS 0 (server) |
| test_exp_res_safe S1-S10 | selezione scene sicure, una per ambiente, costo 10,32 USD | PASS in sandbox, NON lanciato sul server |
| Prova dal vivo saldo Luma | lettura reale e riga del cruscotto | visto (17.779 crediti) |
| Prova dal vivo watchdog | decisione "ok" con invio finto, nessun file di stato | visto; mail reale con manutenzione ferma NON vista |
| Prova dal vivo banner con Luma sotto soglia | banner con saldo basso | NON visto (solo test) |
| Giro scene sicure | falsi allarmi del controllo di rotazione, coerenza 360p/1080p | AVVIATO, esito non noto |

Quattro invarianti: nessuna novita' rispetto al 20/11 per job persi o doppio costo; informare l'operatore una volta: il watchdog ripete al massimo ogni 6 ore (una mail per periodo), il saldo Luma avvisa dentro i controlli gia esistenti. FMEA: proposte da rivalutare con Michele - manutenzione ferma senza accorgersene (O era alto, ora con rilevamento: D in calo), credito Luma esaurito a meta' lavoro (mitigato da ricarica automatica e allarme a 8.000 crediti); i punteggi qui NON sono stati cambiati.

<!-- DOC-2026-11-24 -->
### 2026-11-24 - Test aggiunti e risultati (prova = output incollato da Michele, salvo dove scritto)
| Test | Cosa verifica | Esito |
|---|---|---|
| Estensione giudice 1: patch compila, S29-S41 | prompt identico con interruttore spento (S37), lettura tollerante solo acceso (S41) | PASS |
| Estensione giudice 2: suite esistenti | test_standard_3b 32/32, test_clip_qc 44/44, test_clip_pace | PASS; test_standard_enforce E3 FAIL preesistente |
| Estensione giudice 3: prova reale 2 clip | risposte leggibili, verdetti informativi | PASS strutturale; prova v2 20/20 leggibili (campione piccolo) |
| Estensione giudice 4: dopo il deploy | valori PVS_*, EXTRA assente | PASS (output 23/11) |
| Estensione giudice 5: primo job vero | eventi shadow senza campi extra | NON ESEGUITO |
| Estensione giudice 6: confronto prima/dopo | all'accensione | NON ESEGUITO |
| Backup 24/11 | snap piccola, riga Backup verde, Disco aggiornato | PASS (151 MB; cruscotto 09:32) |
| Ripristino da copia snap | recupero reale | NON ESEGUITO |
| Log 401 del 19/11 | prova che l'errore fosse lato Relinx | NON VERIFICABILE (log assente) |

Quattro invarianti: nessun job perso, nessun doppio costo, stato finale visibile, operatore avvisato una volta: nessuna novita' rispetto al 23/11; le modifiche sono in sola misura.

<!-- DOC-2026-11-24b -->
### 2026-11-24 (09:56) - Test e prove (prova = output incollato da Michele, salvo dove scritto)
| Test | Cosa verifica | Esito |
|---|---|---|
| test_standard_enforce E1-E9 + E3a | enforcement solo con i due interruttori; E3a: ENFORCE=1 da solo non boccia | FAILS 0 (server e sandbox) |
| test_clip_standard S1-S41 | giudice e domande extra | FAILS 0 (server) |
| Deploy 24/11 cb9c25b | valori nel processo vivo, EXTRA=1, ARRIVAL=0, release manual | PASS |
| Misura tempi clip | pausa massima tra clip per sessione (53 sessioni) | eseguita; nessun blocco vero; 19,7 minuti non spiegati |
| Tempo Luma caso peggiore | durata di una singola clip | NON misurato direttamente |
| Estensione giudice passo 5 e 6 | primo job vero senza campi extra; confronto prima/dopo | NON ESEGUITI (conto alla rovescia in corso) |

<!-- DOC-2026-11-24d -->
### 2026-11-24 (10:30) - Test aggiunti
| Test | Cosa verifica | Esito |
|---|---|---|
| test_open_job_url L1-L7 | /?job=ID apre il job con editJob, ID ostile rifiutato, link nel cruscotto e pulsante nell'app | PASS (server) |
| Click dal vivo cruscotto-app | apertura reale di un job dal cruscotto, pulsante Cruscotto, link con login | NON ESEGUITO |
| test_deploy_rollback R1-R8 | punto di ritorno dal commit registrato, ripiego segnalato, stop senza punto, commit sconosciuto, uguale a HEAD, scrittura solo a fine deploy | PASS (server) |
| Scrittura di /root/pvs_last_deployed_hash.txt a fine deploy | primo deploy reale con lo script nuovo | NON ESEGUITO |

<!-- DOC-2026-11-24e -->
### 2026-11-24 (pomeriggio) - Test aggiunti
| Test | Cosa verifica | Esito |
|---|---|---|
| test_open_job_url L8-L9 | anteprime mancanti segnalate; SESSION_KEY dichiarata prima dell'uso | PASS (server) |
| Link dal cruscotto con la patch d999966 | avviso "Apro il job", anteprime, nessun errore rosso | NON ESEGUITO |
| e2e finto A1 chiave sbagliata, A2 una foto | 401; rifiuto con messaggio italiano | PASS (istanza finta, 24/11) |
| e2e finto B accettazione con etichette | 20 foto, job accettato | PASS (istanza finta) |
| e2e finto B generazione, QC, nessun webhook prima del rilascio, webhook dopo | done in circa 7 min, 6/6 pass, 0 webhook prima, completed con link dopo | PASS (istanza finta; non prova la qualita' dei video) |
| Avvio automatico finto, rifiuto bozza non idonea | C2 e C10 respinti, job in draft, avviso all'operatore | PASS (istanza finta) |
| Avvio automatico finto, avvio da solo | il job parte senza Genera | NON ESEGUITO (serve un finto piu' fedele) |
| Isolamento istanza finta: avviso in outbox, nessuna mail | email catturata, ntfy bloccato; Michele non ha ricevuto nulla | PASS |

<!-- DOC-2026-11-24f -->
### 2026-11-24 (sera) - Test indicatori KPI e fascia sul cruscotto
Stato per test, senza arrotondare. "Server" = output incollato da Michele; "ambiente di prova" = mio ambiente, non prova di produzione.
| Test | Cosa verifica | Esito | Dove |
|---|---|---|---|
| test_kpi_stats K1-K24 | calcoli KPI, finestre 24h/7d/30d, liste, endpoint presenti, note_status prima della scrittura atomica del job | PASS (FAILS 0) | ambiente di prova e server |
| test_kpi_page P1-P13 | pagina KPI, percorso a clic, funzioni pure testate con node | PASS | ambiente di prova e server (versione sha a9c5292f85) |
| test_kpi_page P14-P15 | fascia: 7 tessere, testo con caratteri speciali, selettori, aggiornamento 60 s, finestra ricordata | PASS | ambiente di prova (sha afaafac47a); sul server c'e' la versione vecchia senza P14-P15 reali: ripetere il pull |
| test_health_kpi HK1, HK2, HK2b | 31 giorni di storia, passo 15 minuti, campi aggiuntivi p/m/s | PASS | ambiente di prova; sul server non rilanciato in questa sessione |
| test_open_job_url L1-L9 | link cruscotto-app (3 link) | PASS | server (e ambiente di prova) |
| Prova nel browser con dati finti (Playwright) | fascia sulla home, clic tessera, indietro, link diretti | PASS | ambiente di prova, dati finti |
| Istanza finta, Michele | pagina Indicatori, endpoint con dati veri, clic | PASS ("Ok for now"; il numero di righe non cambia perche' ci sono pochi job) | porta 8001 |
| Produzione, Michele | fascia con grafici a 30 giorni | PASS ("Grafici ok") | porta 8000, 24/11 sera |
| Scrittura /root/pvs_last_deployed_hash.txt a fine deploy | file aggiornato a cb8457b | PASS | produzione, output di Michele |
| Avvio automatico "avvia da solo" | bozza Relinx idonea avviata dal ciclo | PASS | solo istanza finta (job e0fc98ec) |
| Tempo di generazione con dati veri | registrazione orari su job nuovo | NON ESEGUITO | serve un job reale dopo il deploy |
| Job fermi con un caso vero | tessera e dettaglio con job fermo | NON ESEGUITO | nessun job fermo |
| Memoria e job fermi nel tempo | campioni ogni 15 minuti in produzione | PARZIALE | un solo campione visto (disco 17,9%, memoria 6,1%); storico da verificare domani |
| Prova dal vivo patch link d999966 | avviso "Apro il job", anteprime | NON ESEGUITO | da Michele |
- **Rischio (FMEA)**: la modifica di _save_job (registro degli stati) tocca il percorso dello stato del job; il controllo K (static) verifica che note_status venga chiamato prima della scrittura atomica, ma **le righe FMEA di stato del job non sono state ri-valutate in questo aggiornamento**: da fare e da far rivedere a Michele (punteggi = proposta). Nessun job perso o costo doppio osservato; nessuna prova di carico.
- Quattro invarianti: nessun job perso e nessun costo doppio: nessuna evidenza di violazione, non provati con test specifico sul registro; stato finale visibile: sì per la fascia; operatore informato una volta: non toccato.

<!-- DOC-2026-11-24g -->
### 2026-11-24 (notte) - Test del ciclo di apprendimento (fase 1)
| Test | Cosa verifica | Esito | Dove |
|---|---|---|---|
| test_learning_loop L1, L1b | divisione per job, deterministica, circa 30% tenuto da parte | PASS | sandbox |
| L2 | un segnale piantato (soggiorno + ancora generica) viene trovato e regge sul 30% | PASS | sandbox, dati sintetici |
| L3 | senza schema reale il 30% non conferma regole (6 giri, al massimo 1 falsa) | PASS | sandbox, dati sintetici |
| L4 | un falso schema forte sul 70% e assente sul 30% risulta "DOES NOT HOLD" | PASS | sandbox |
| L5, L6 | pochi dati = nessuna regola; pochi dati nel 30% = mai "HOLDS" | PASS | sandbox |
| L7, L7b, L7c | unione dei registri e delle etichette; etichetta non misurabile = None, non indovinata | PASS | sandbox |
| L8 | righe rotte e file mancanti non fanno eccezioni | PASS | sandbox |
| L9 | narrazione: righe costruite, motivi non salvati dichiarati e non inventati | PASS | sandbox |
| L10 | l'esecuzione crea solo learning_report.json; jobs/ intatto | PASS | sandbox |
| L11 | nessun modulo di produzione importa learning_loop | PASS | sandbox |
| L12 | jobs/_test_scratch non e' letto come job | PASS | sandbox |
| Esecuzione su dati veri del server | rapporto con numeri reali, campi di scena trovati | NON ESEGUITO | server |
| Fase 2 (registrazione), fase 3 (in ombra), fase 4 (applicazione) | | NON ESEGUITI | |
- Limite dei test: sono dati sintetici costruiti da me; provano il metodo (divisione, soglie), non che esista un segnale vero nei dati reali.
- FMEA: nessuna riga aggiornata in questa voce. Q5 (allucinazione non vista, S9 O5 D8 = 360, ACT) resta 360: il ciclo non ha ancora ridotto O ne' D. Proposta di nuova riga di prevenzione: "scena a rischio inviata a Luma senza che nessuna regola appresa la escluda", da valutare con Michele quando ci saranno dati.
- Test sul 360p contro 1080p (log incollati 24/11): nessuna etichetta umana, nessun risultato; letture automatiche di rotazione in disaccordo tra risoluzioni su due scene (pochi clip).

<!-- DOC-2026-11-25j -->
## DOC-2026-11-25j - Test fasi 2-4 ciclo di apprendimento
| Test | Cosa | Stato |
|---|---|---|
| test_narration_log N1-N16 | motivi di rifiuto, campi scena, nessuna fuga nel partner API | PASS (sandbox e server) |
| test_learning_apply A1-A24 | ombra, interruttore, scadenza, solo movimento, ritorno, export | PASS (sandbox e server) |
| test_learning_loop (L10 aggiornato) | sola lettura, due file scritti | PASS (sandbox e server) |
| prova end-to-end istanza finta con fasi 2-4 | job completo con codice nuovo | NON ESEGUITO |
| fase 4 su job vero | applicazione movimento e ritorno | NON ESEGUITO |
Righe FMEA non ri-valutate (da proporre a Michele).

<!-- DOC-2026-11-25k -->
- 2026-11-25 prova istanza finta con codice fasi 2-4: job 76365d06 done, QC 6/6, narration_rejections presente: PASS (flusso, non qualita'). Job vero in produzione col codice nuovo: NON ESEGUITO. learning_loop.py su dati reali dopo refactor: gira, 0 regole che reggono.

<!-- DOC-2026-11-25p -->
## DOC-2026-11-25p - Test ciclo di apprendimento, stato a fine implementazione
| Test | Cosa | Stato |
|---|---|---|
| test_learning_cycle C1-C12 | decisioni, applicazione automatica, ritorno, avvisi (notificatore finto) | PASS (sandbox e server) |
| test_learning_apply A1-A28, test_learning_loop L1-L13, test_learning_replay R1-R8, test_learning_seed S1-S13, test_narration_log N1-N16 | componenti | PASS (sandbox e server) |
| Giro reale del ciclo nel cron di produzione (versione precedente) | 102 scene, 0 regole, nessun errore | PASS (1 giro; versione attuale: primo giro 26/11) |
| Istanza finta con codice attuale, job 85a36151 | done, QC 6/6, nessun learn_*, 0 Traceback | PASS (flusso, non qualita') |
| Avvisi con mail e push veri; regola applicata in generazione; job vero col codice nuovo | | NON ESEGUITO |

## 2026-11-30 (DOC-2026-11-30f) - P11: fake instance as pvsdev (branch, test tooling only)
Changed: `start_fake.sh`, `fake_failure_paths.py` (the other three fake scripts inherit its paths; `fake_webhook_fail.py` restarts `start_fake.sh`). No production module changed. Evidence: command output of 2026-11-30, register blocks 70-80.
| Test | What | Result |
|---|---|---|
| T1 | `/health` says `fake_providers:true` | PASS |
| T2 | port 8001 listens on 127.0.0.1 only | PASS |
| T3 | refuses the default jobs/ folder of the copy, and a start without its own data folder | PASS (both refused) |
| T4 | `/operator/status` without key 403, with key 200 (only this endpoint checked; previews, downloads, /v1 are exempt by design) | PASS |
| T5 | manual job, 6 synthetic photos, no logo, no voice: done, 1920x1080, 27.5 s, 6 fake Luma calls | first run FAIL (error in the one-off test script: wrong file name, Kling tier); corrected, rerun PASS |
| T6 fake_failure_paths | T3 and T2 all PASS; T1 (every clip fails) 4 checks FAIL: the job stays awaiting_approval (T1 = risk accepted 2026-11-20) | 17 PASS / 4 FAIL |
| T6 fake_partial_clips | P1e FAIL = known defect of the test (2026-11-20), same 11/1 result | 11 PASS / 1 FAIL |
| T6 fake_idempotency | I1-I4 | 10/10 PASS |
| T6 fake_webhook_fail | W1-W9 with a restart in the middle | 10/10 PASS |
| T7 | production commit, process (pid, start time) and HTTP 200 unchanged; no pvsdev-owned file and nothing writable for pvsdev under /var/www | PASS |
| T8 | with no variables: same jobs/state folders, 0.0.0.0, port 8001; the log moves (approved). Variable defaults evaluated; NOT started as root | PASS (defaults only) |
| T9 | bash -n, py_compile PASS; test_data_dir 4/5: D3 FAIL, identical before the change | PASS / 4 of 5 |
| T10 | 71 package versions identical to the production venv, pip check clean | PASS |
| Word-timing checks (Whisper) | model not installed, download blocked (HF_HUB_OFFLINE=1) | NOT RUN |
| Partner logo download | not captured by the fake (urllib), no logos used | NOT RUN |
- First T6 run: 17/4, 8/4, 8/2 with LUMA_DIRECT, FAL_FALLBACK_ENABLED and mail login missing. INVALID as evidence (no direct Luma call, no mail; some PASS were empty). Settings added outside the repo, code unchanged, all rerun.
- Outbound connections: sampled every 0.5 s during T6 and the first T5 (0.2 s on the T5 rerun): none seen. Short connections can be missed, so this is not a proof of none.
- FMEA: F46 (test traffic pollutes production) has one more control, a separate user that cannot write to production. Open gap: agency_logo via urllib. S/O/D NOT re-scored (Michele reviews).

## 2026-12-01 (DOC-2026-12-01c) - stop during the first generation is saved (job state; NOT deployed)
Change: one line in `run_pipeline` (`_save_job` in the stop branch). New scenario: `fake_stop_resume.py` (fake instance, zero cost). Same final script and settings for both columns; "Before" = the same code without that line.
| Test | What | Before | After |
|---|---|---|---|
| S1a, S1c | stop before the first clip stops the job; no clip call | PASS | PASS |
| S1b | job_meta.json says `stopped` | FAIL (`running`) | PASS |
| S2a | still `stopped` after a restart | FAIL (`interrupted`) | PASS |
| S2b | no recovery mail after the restart | FAIL (1 mail) | PASS |
| S3a-S3c | resume: done with a video, `cancel_requested` gone, as many clip calls as scenes | PASS | PASS |
| S4a, S4c | stop while a clip is generated: `stopped` on disk; same state and clips after a restart | FAIL | PASS |
| S4b, S4d-S4f | one call per clip kept; resume reaches done, pays only the missing clips, does not rewrite the ready ones (same bytes and file time) | PASS | PASS |
| S5 | a job never stopped | PASS | PASS |
| S6 | restart while a job is running: `interrupted` and one recovery mail (positive control for S2b) | PASS | PASS |
- Totals: 11 PASS / 5 FAIL before, 16 PASS / 0 FAIL after, no Traceback in the log after the last restart. The first versions of the script (15 checks: 11/4 with a weak S2b, then 10/5 before and 15/0 after) were replaced after the independent review. Clip calls now include the fal image-to-video fallbacks; each restart must change the process on port 8001.
- Regression, run on the same app code: test_rework_safety, test_clip_id_binding, test_clip_provenance, test_auto_start, test_release_rule, test_stuck_jobs, test_retention_policy: exit 0. test_data_dir 4/5 (D3, known before).
- Shown only for these manual jobs with fake providers: no job lost, no extra clip call on resume, `stopped` still there after a restart.
- Behaviour that changes ONCE `stopped` HAS BEEN SAVED: no recovery mail or inbox entry at restart; the stuck-job check (45 minutes) no longer sees the job; it is not in the pending list. The library still shows "Riprendi".
- Retention: `interrupted` and `stopped` are both unprotected, but the restart recovery also saves the job, which restarts its 14-day idle clock. A saved `stopped` skips that, so it can become deletable EARLIER, only if the disk is above the threshold and the job has no "keep". Not changed here.
- KNOWN, not solved: a save by `/stop` (second click, or a slow first one) that overlaps the pipeline's save can leave `running` on disk; a restart then gives `interrupted`, as today. S1-S6 do not force this.
- NOT RUN: production, real providers, the "Riprendi" button in a browser, stop on a partner job, a restart during photo or voice work after a stop (the job becomes `interrupted`, as before), stop during the last clip (not read by the loop, as before).
- FMEA: F12 and F42 were not changed and no row was added or re-scored. PROPOSED rows for Michele and Opus, without scores: (1) a partner job is stopped, the partner keeps seeing `processing` and nobody is told; (2) overlapping saves restore an old state; (3) a stopped job becomes deletable earlier when the disk is full.

## 2026-12-01 (DOC-2026-12-01e) - what the partner sees, and stopped jobs in the waiting list (NOT deployed)
Change: `_map_internal_status_to_partner_status` (api_server.py) and `isPendingApproval` (ui.html). Test tools: one shared wait, `relinx_pilot_check.partner_wait_over`, also used by `prod_post_payload.py` and `prod_dryrun.py`; `exp_volume.py` reads the old and the new log text. No webhook change.
Partner states: `completed` = done and released; `failed` = failed; `processing` = everything else. `in_review` is no longer sent.
| Test | What | Before | After |
|---|---|---|---|
| test_partner_states PS1-PS10 | every internal state, video link, waiting rule of the tools (first version) | 8 FAIL (PS6-PS8 could not run) | PASS |
| test_partner_states PS9 (stronger), PS11, PS12; test_pending_list.js PL6 | added after the independent review: the tools really call the shared wait; the three answers use the one mapping with `released`; counter, groups and banner use the one list rule | not run before | PASS |
| Deliberate defects (scratch copy, one at a time) | the pilot tool with its own wait; a repeated request without `released`; the library counter without the rule | undetected by the first tests (reviewer) | each one FAILS a check (PS9, PS11, PL6) |
| test_pending_list.js PL0-PL5 | stopped is in the library's waiting list, the other states are unchanged | PL1 FAIL | PASS |
| test_partner_failure (P7, P8: new expectation), test_exp_volume (V1: both log formats) | | old expectations: PASS | PASS |
| test_partner_payload, _rate_limit, _messages, _webhook, test_narration_log, test_release_rule, test_rework_safety | regression | not run before | exit 0 |
| fake_failure_paths T3, T2 | fake instance | not run before | 15 PASS / 0 FAIL |
| LV1 | 23 partner jobs on the fake instance asked through GET /v1/videos/{id}: 8 draft, 3 done not released and 1 awaiting_approval = processing; 11 failed = failed | not run before | PASS |
| LV2 | a finished video: processing; after the release (with `force`) completed with a link, and the download works | not run before | PASS |
- PS9 first failed after the change because the test also read comments. It now checks only the code.
- KNOWN DEFECT in the delivery control, existed before, NOT fixed (reproduced on the fake instance). Details stay out of the public repo until the fix. Register block 100, point 1.
- SUPERSEDED by this section: in T-E1 step 4, `awaiting_approval -> in_review` is now `processing`; in the Phase B exit rule `in_review` no longer exists. Open: Michele decides whether that rule counts only `completed` or also internal states ready for review.
- After the review only the test tools, the tests and the documents changed; api_server.py and ui.html are as reviewed. LV1, LV2, T2 and T3 ran on that same app code, before the review. The later changes were not reviewed again.
- NOT RUN: production, a real Relinx request, how Relinx's system reacts without `in_review`, `stopped`, `interrupted`, `queued`, `preparing` and `running` through the live API (covered by PS1 only), GET by external_ref and a repeated request with the new states, the list in a browser, the three test tools against a real server.
- OPEN: a released job that goes back to review becomes `processing` again (as before, not `completed`, but `in_review` then). Relinx must be told BEFORE the release. Time limits for a long `processing` are in the backlog.
- The operator dashboard counts waiting jobs with its own rule (scenes to decide or `needs_operator`): it shows neither `interrupted` nor `stopped` as waiting. Not changed.
- FMEA: PS1-PS4, PS11, LV1 and LV2 are PROPOSED as tests for F34 (its row above is unchanged). PROPOSED new rows, without scores: (1) the delivery control defect above; (2) a released job that is reworked becomes `completed` again without a new release; (3) GET by external_ref can answer with the old failed job. Michele and Opus review them.

## 2026-12-01 (DOC-2026-12-01f) - the agreed partner states are back (SUPERSEDES the partner-state part of DOC-2026-12-01e)
The mapping is again the one agreed with Relinx on 2026-09-30, with `in_review`, identical to production. T-E1 step 4 and the Phase B exit rule above are valid again as written. The waiting-list part (PL0-PL6) stays.
PS1-PS12, the new P7/P8 and V1 expectations, and the LV1/LV2 states of DOC-2026-12-01e belong to the removed change. They are not evidence for the current code.
| Test | What | Result |
|---|---|---|
| test_partner_states PS1-PS3 (rewritten) | all internal states give the agreed partner state; the link appears only with `completed` | PASS |
| test_partner_states PS4-PS6 (rewritten) | the tools share one wait that ends with in_review, completed or failed; the three answers use the one mapping | PASS |
| test_partner_failure (original P7, P8), test_exp_volume (original V1), test_pending_list.js PL0-PL6 | | PASS |
| test_partner_payload, _rate_limit, _messages, _webhook, test_narration_log, test_release_rule, test_rework_safety, test_relinx_loader | regression | exit 0 |
| Four deliberate defects (scratch copy, one at a time) | `in_review` removed for drafts; unreleased `done` = completed; wait without in_review; a tool with its own wait | each one FAILS a check |
- Control plan: PS1 must pass before any merge that touches `api_server.py`. A change to what Relinx sees needs Michele's decision and Relinx's agreement BEFORE the code.
- NOT RUN after the change: fake instance, production, browser, the tools on a real server. The rewritten tools and tests were not independently reviewed.
- FMEA: no row changed. PS1-PS3 replace the PS/LV tests proposed for F34 in DOC-2026-12-01e. Its other proposals stay open. Opus's opinion on the Phase B rule is in the backlog: the rule is unchanged until Michele decides.

## 2026-12-01 (DOC-2026-12-01g) - Phase B exit rule (decision by Michele)
Success = a video `completed` within the agreed time. Failed, expired or stuck in review count against. This replaces "completed/in_review" in the Phase B exit rule and in DOC-2026-12-01f; its other conditions stay. **The time is not set yet, so the rule cannot be applied.** No test or FMEA row changes.

## 2026-12-01 (DOC-2026-12-01h) - one alert when a partner job is stopped (NOT merged, NOT deployed)
Change: in the stop branch of `run_pipeline` (api_server.py), after the save, `_notify_operator` is called only when `source == "relinx"`. Nothing changes for the partner. LETTURA J, register block 107.
| Test | What | Before | After |
|---|---|---|---|
| test_stop_alert SA0-SA4 | the real branch: stopped, saved, then one alert; only partner jobs; text | 3 FAIL (SA1, SA2, SA4) | PASS |
| test_stop_alert: SA1-SA3 stronger, SA5, SA6 | added after the independent review: the branch returns, wrong argument names, scene number, the real `_notify_operator` with a failing sender, one place in the app | not run before | PASS |
| fake_failure_paths T4 | partner job stopped and resumed twice, then finished: one mail per stop, no webhook; after the first stop the partner sees `processing` without failure fields | 2 PASS / 3 FAIL | 5 PASS / 0 FAIL |
| fake_stop_resume S1-S6, with the new S1d | a manual job sends no stop alert; stop and resume as before | not run before with S1d | 17 PASS / 0 FAIL |
| fake_failure_paths T3, T2 | other partner paths | not run before on this change | 15 PASS / 0 FAIL |
| test_partner_states, _failure, _payload, _messages, _webhook, test_release_rule, test_rework_safety, test_narration_log, test_operator_inbox, test_pending_list.js | regression | not run before on this change | exit 0 |
- Deliberate defects: the reviewer tried 12 in a copy, and 4 survived the first tests. Each of those 4 now stops the test (SA1/SA3/SA5 for no `return`, a crash for the wrong argument name, SA2, SA6 for an alert with the same text in `/stop`). A fifth defect, an alert for every job, fails SA3.
- T4 is not in the default run of `fake_failure_paths.py`: run it explicitly, also as the positive control for S1d. It counts mails, not pushes.
- PARTLY SUPERSEDED: DOC-2026-12-01c lists "stop on a partner job" as NOT RUN. T4 now covers it on the fake instance, without a restart between stop and resume. Of its proposed FMEA row (1), "nobody is told" no longer applies; the partner still sees `processing` with no time limit. No FMEA row added or re-scored.
- Control plan: SA0-SA6 and T4 before any merge that touches the stop branch or `_notify_operator`.
- LIMITS: delivery is best-effort (a restart during sending can lose the alert, with no retry). The inbox entry stays open after a resume. A draft stopped earlier stops again before its first clip (existed before), and a partner job then sends an alert. "Le clip gia' pronte restano" is true at the stop, but the disk clean-up can still delete a job without `keep` after 14 idle days.
- NOT RUN: production, real mail or push, browser, overlapping saves, the full first-generation path with a failing alert (SA5 covers the branch only). The stronger tests were not reviewed again.

## 2026-12-01 (DOC-2026-12-01i) - Phase B exit rule: the time (answer by Michele)
The time, from the request to `completed`: **1 working day** when the flow is fully automatic and Michele is not in the loop, otherwise **2-3 days**. Claude's reading, to be corrected by Michele if wrong: the limit that counts is 3 working days, with 2 as the target. SUPERSEDES "the time is not set yet" in DOC-2026-12-01g. Relinx must agree to the time before it is promised to them. The pass threshold and the other conditions do not change.
- Operator pages, players, downloads and any future operator access must also be tested on a phone. NOT RUN.

## 2026-12-01 (DOC-2026-12-01j) - the operator key check uses the router's path (NOT merged, NOT deployed)
Change: one line in `auth_middleware` (api_server.py): `request.scope["path"]` instead of `request.url.path`, which is rebuilt with the Host header. Register blocks 110-111.
| Test | What | Before | After |
|---|---|---|---|
| test_auth_path AP0-AP6 | the real middleware on the 80 routes declared in the app (dummy answers): 66 closed, 14 open, 18 Host values, right and wrong key, strange paths | AP2 (1122 cases), AP4, AP5 FAIL | PASS |
| Fake instance, raw requests | altered Host, no key: 12 reads, and 4 commands on a missing job | 12 x 200, 4 x 404 (function reached) | all 403 |
| Fake instance, controls | with the key; pages; /v1 without a partner key | 200 and 404; 200; 401 | the same |
| fake_failure_paths T3, T2 | partner paths | not run before on this change | 15 PASS / 0 FAIL |
| 13 related Python tests; test_pending_list.js | regression | not run before on this change | exit 0; 0 failures |
- test_preview_proxy is 24/25: M5 also fails on main.
- Control plan: test_auth_path before any merge that touches the middleware, adds a route, or updates FastAPI, Starlette or uvicorn.
- LIMITS: the open-path list is unchanged. The requirement "every operator function needs the key, however the request is written" is NOT complete: the remaining cases are in separate work (LETTURA K). The test replaces every route parameter with `1`, and does not test the built-in docs pages or CORS preflight; the reviewer probed those two.
- FMEA: PROPOSED row without a score: an operator function is reached without the key. No row changed.
- NOT RUN: production, real browsers, iPad and phone.

## 2026-12-01 (DOC-2026-12-01k) - release 8e5c29b
- `test_auth_path.py` AP0-AP6 PASS on main 8e5c29b before the release. DEPLOYED (SUPERSEDES "NOT merged, NOT deployed" in DOC-2026-12-01j and in the entries for PRs 3, 5 and 7).
- NOT run in production: altered Host requests, a real stop with its resume, a real partner alert. NOT run: real browsers, iPad and phone.

## 2026-12-01 (DOC-2026-12-01l) - videos, clips and photos need the key or a one-hour link (NOT merged, NOT deployed)
Change: `auth_middleware` accepts the key or a valid link (`_media_link_ok`) for exactly five GET/HEAD paths; the broad exemptions are gone. New: `POST /media-links`, `media_links.js` (shared by the three pages). `/v1/` does not change. Register blocks 113-114.
| Test | What | Result |
|---|---|---|
| test_media_links.py ML0-ML27 | link rules (real expiry, one file, GET/HEAD, changed values, restart), exact list of open paths, altered Host also with another file's link, encoded line ends, commands without the key (dummy handlers), page wiring | 37 PASS |
| test_auth_path.py AP0-AP6 | the real middleware on all declared routes, now 72 closed | 7 PASS |
| test_media_links.js MJ, CR, PG | shared script on a fake page; the real clip_review loop; the scripts of the three pages | 94 PASS |
| Deliberate defects by the author | server, script and pages | 118 tried, 118 caught (chosen with knowledge of the tests) |
| fake_media_links FM1-FM12 | fake instance, real files, Range, restart | 12 PASS / 0 FAIL |
| Altered Host on the fake instance | reads, and commands on a missing job | all 403 |
| fake_failure_paths | regression, same server code | 17 PASS / 4 FAIL (T1, risk accepted 2026-11-20) |
- test_preview_proxy W3-W5 updated to the new rule; M5 also fails on main, as do test_data_dir D3 and test_batch_redo (no `.env` for pvsdev).
- Control plan: test_media_links.py, test_auth_path.py and test_media_links.js before any merge that touches the middleware, a media route or one of the three pages. SUPERSEDES "previews, downloads exempt by design" for the operator routes; `/v1/` keeps its partner key.
- FMEA: the PROPOSED row of DOC-2026-12-01j (an operator function reached without the key) now also covers these paths; no score, no other row changed. PROPOSED row, no score: after a rework the operator sees the old version and approves it (detection: MJ36, MJ47-MJ49, MJ67; not proven with a real browser cache).
- NOT RUN, to do on iPad AND phone after the release (Michele; reload every open page first):
  1. Job list: "Guarda" plays and "Scarica" downloads.
  2. "Dettagli": photos and clips open, and a clip can be moved forward.
  3. `/clip-review` with at least 3 clips: the next one loads without a tap.
  4. After more than one hour on an open page: "Scarica" and a video still work, without the password.
- LIMITS: the fake page has no real preload, cache, autoplay or bfcache rules. After a restart "Scarica" can fail for up to about a minute with the page open; a "Guarda" tab does not renew itself. Working links appear in the access log for up to one hour, and anyone with a link can use it until it expires. A new element for the same clip after a rework can still show the old browser copy (existed before).

## 2026-12-01 (DOC-2026-12-01m) - release 152dbe1, and the partner download only after the release (second part NOT merged, NOT deployed)
- Release 152dbe1 (temporary links): DEPLOYED (SUPERSEDES "NOT merged, NOT deployed" in DOC-2026-12-01l). Production, normal requests without the key, direct and over HTTPS: the five media routes answer 403. The 4 checks on iPad AND phone are NOT RUN on this version; the one-hour check starts after the release.

Partner download: `download_video_for_partner` uses the rule that gives the link (`_partner_status_payload`: done AND released), otherwise 400 "Video not ready". Register block 116.
| Test | What | Before | After |
|---|---|---|---|
| test_partner_download.py PD1-PD13 | the real routes on made-up jobs: release, all states, same rule as the link, duplicates, other partner, missing file, source and query, list of /v1 routes, who sends `completed`; the real `release_job` calls the save before it tells the partner | first version: PD2 (twice), PD3, PD4, PD5 and PD7 FAIL | 15 PASS |
| Fake instance, fake partner key | finished and not released; then release and download | 2 of 2 downloaded (earlier run) | 4 of 4 refused; released: 200, same file as the operator's |
| 14 related Python tests | regression, on the same app code | not run before on this change | exit 0 |
| Deliberate defects | reviewer's 29, author's 13 | 19 of 29, 13 of 13 | 29 of 29, 13 of 13 (the added checks know these defects; not reviewed) |
- P11 and F35: the download now also needs the release. The F35 score does not change: Relinx's real player and the link lifetime are still untested. PROPOSED row, no score: a partner gets a video before the release (detection: PD2-PD5, PD9-PD12).
- Control plan: test_partner_download.py before any merge that touches `/v1/`, `release_job` or the partner webhook. Any new `/v1/` route must be checked against this rule (PD11).
- LIMITS: the key check is a stand-in in this test. PD8 checks the call order, not a failed write to disk. Not solved: rework after the release, and the choice of the job by external_ref.
- PROPOSED row, no score: the operator presses stop during a rework, which goes on (seen in production on 2026-12-01, 1.113 EUR recorded). No test yet.
- NOT RUN: production and Relinx.

## 2026-12-02 (DOC-2026-12-02a) - release 7b1d2e0; stop during a rework (NOT merged, NOT deployed)
- Release 7b1d2e0 (partner download only after the release): DEPLOYED (SUPERSEDES "second part NOT merged, NOT deployed" in DOC-2026-12-01m). Register block 120. The rule itself is NOT RUN in production (it needs a partner key).
- Michele's checks on 152dbe1 (iPad, page open overnight): links, "Guarda" and "Scarica" still work after more than one hour. Phone: NOT RUN.

Stop during a rework (register blocks 118 and 122). `stop_job` refuses when nothing runs and on a partner video already released; `scene_rework.redo_scenes` checks `deps.should_stop()` before each scene; `_run_redo` skips retries, the alternative photo and the reassembly after a stop and parks the job with `_park_after_rework_stop` (awaiting_approval); an old request is cleared where a new spending operation is asked (`_clear_old_stop`, six endpoints).
| Test | What | Old code | New code |
|---|---|---|---|
| test_rework_stop.py RW0-RW49 | the real redo_scenes, stop_job, _run_redo, the park and its review list, with stand-ins; added scene, voice only, stop during a retry, approved scenes, moved or removed scenes, old review lists, partner mapping; wiring of the six endpoints and of the page | crashes (missing rule) | 65 PASS / 0 FAIL (RW0-RW51) |
| fake_rework_stop.py R0-R5 | fake instance, 3-scene rework, stop while clip 1 is made, then a new rework | 8 PASS / 7 FAIL (3 clips paid, video rebuilt, nothing given back) | 15 PASS / 0 FAIL (before and after the review fixes) |
| all other test_*.py except test_batch_redo (spends) | regression | 6 fail (test_data_dir, test_end_frame, test_exp_motion_cal, test_luma_credits, test_luma, test_preview_proxy) | the same 6 fail, all others exit 0; test_failed_clips needed `_clear_old_stop` in its namespace (20/20) |
- FMEA: the PROPOSED row of DOC-2026-12-01m (stop during a rework goes on) gets its detection: RW13-RW28 and R2. No score, no other row changed. PROPOSED row, no score: an old saved stop stops the next operation (detection: RW29-RW30, R4). PROPOSED row, no score: after a stop the operator is told "all passed" and assembles rejected or missing clips (detection: RW20, RW36-RW38).
- Control plan: test_rework_stop.py before any merge that touches `stop_job`, `_run_redo`, `scene_rework.redo_scenes`, `_rework_qc_gate` or the six endpoints that start spending; fake_rework_stop.py after any change to the rework runner.
- LIMITS: a clip already sent to the provider cannot be cancelled (it finishes and is paid). A partner video already released is NOT stopped (until v1/v2 is agreed with Relinx). A stop that arrives during the QC of the redone clips lets a QC park happen as usual (no alternative photo, no reassembly). Known gap (same as the existing no-clip path): if the park after a stop itself crashed, the crash park would give the attempts back again; a restart in the short window between the round give-back and the park can give the round back twice. Not run: production, a real provider, a real browser, a restart during a stopped rework, the operator page (it has no stop button), a stop during the alternative-photo preparation.
- Third review (new sub-agent): APPROVE WITH NOTES. Fixed: a scene that already passed the QC in the same rework is not listed again (RW51); a legacy scene list without ids keeps its positions (RW50). Not fixed, pre-existing: after a reorder ui.html showQcReview can show another scene's caption or QC text (it reads `scenes[].index` and `qc_results[].scene`); the clip, the decision and `/approve` use the right position. The fake run was NOT repeated after these two small changes (unit tests only).

## 2026-12-02 (DOC-2026-12-02b) - time per step and release time (NOT merged, NOT deployed)
- Change: `release_job` saves `released_at`; the automatic release saves `released_by` "auto"; `kpi_stats.step_times` splits a job's time into preparation, waiting to start, generation, operator review and waiting for release, with automatic and manual totals. The partner sees no new field (`_partner_status_payload` and the webhook build their answers field by field; K39).
- Tests: test_kpi_stats K25-K43 PASS; fake_partner_e2e 11/11; prod_post_payload --until-release P1-P6 on the fake instance PASS; release-related unit tests exit 0. NOT RUN: production (needs a real release).
- FMEA: PROPOSED row, no score: the delivery time promised to Relinx (2 working days) is not measured (detection: step_times on every released job; read with `python3 kpi_stats.py JOBS_DIR`). No other row changed.
- Control plan: test_kpi_stats.py before any merge that touches `release_job`, `_auto_release_tick`, `_save_job` or status_log.py.
- LIMITS: times are save times; jobs before 2026-11-24 have no log and jobs released before this change have no release time (incomplete, never estimated); a log longer than 40 entries is incomplete.

## 2026-12-02 (DOC-2026-12-02d) - portrait photos out, turned photos turned back; excluded photos never selected (NOT merged, NOT deployed)
- Change: check_photo_orientation runs FIRST in the URL and partner selection; selection and rework alternatives skip every flagged photo (fixes a live defect: job 0ad424d8 used a photo excluded for a watermark). Register blocks 139-140.
- Tests: test_photo_orientation O1-O28 PASS; all unit tests exit 0 except test_data_dir (known); fake e2e/T3/add-remove/rework-stop/partial-clips PASS. NOT RUN: the real model in production (measured offline only, block 139: 90/90 turned, 30/30 upright).
- FMEA: PROPOSED rows, no score: (a) a portrait or sideways photo reaches Luma (detection: orientation check, audit "foto verticale"/turn); (b) a confident wrong answer rejects or turns a good photo (detection: log line per decision, `classification.orientation` in the selection report; watch the first real jobs); (c) an excluded photo is selected (detection: test O19, O27).
- Control plan: test_photo_orientation.py before any merge touching listing_scraper selection, photo_exclusion, fetch_photo_bytes or photo_format.border_box.
- LIMITS: a portrait photo whose frame edge is not white-uniform is kept (as today); photos beyond 60 are not checked; `_PHOTO_TURN` is per URL in memory, restored from the report only for rework alternatives.

## 2026-12-02 (DOC-2026-12-02e) - scene cards and scene fields (NOT merged, NOT deployed)
- Fixes four live defects in rework from the main page: lost scene ids, settings sliding onto the wrong photo after remove/move, an open rework panel re-read after a generation (unrequested paid redo), scene fields (category/anchor/depth) erased by redo-batch and draft resync. Register blocks 141-142.
- Tests: test_scene_cards.js SC0-SC12 (fail on main, pass here), test_keep_scene_fields.py K0-K12; all unit tests; fake add-remove/rework-stop/e2e PASS. NOT RUN: the real page in a browser.
- FMEA: PROPOSED rows, no score: (a) a rework redoes a scene nobody asked for (detection: SC10); (b) scene settings on the wrong photo after remove/move (SC2, SC3, SC9); (c) anchor/depth lost or stale after a rework (K1-K12).
- Control plan: test_scene_cards.js before any merge touching saveSceneData, renderScenes, removeScene, moveScene, onDrop, showResult; test_keep_scene_fields.py before any change to redo_scenes_batch, resync_draft or alt_photo_rework.

## 2026-12-03 (DOC-2026-12-03a) - generated videos: scenes moved / replaced, narration written again, free reassembly not counted (NOT merged, NOT deployed)
- Change (register blocks 144-147, branch `scenes-after-generation`): on a generated video the main page moves, replaces and (manual jobs only) removes scenes. Server: `redo_scenes_batch` marks `narration_stale` on an ANCHORED job when the order of scene ids changes or a photo is replaced, carries `scene_facts` by scene id, refuses a change in the NUMBER of scenes on an anchored job (409); a replaced photo inherits only the room category (`replaces`, in `_keep_scene_fields`); `run_reassemble_only` writes the narration again (THE entry `generate_narration_and_derive_scenes`, new optional `scene_facts`) after the clip check and before the assembly, accepts only an anchored 6-target result, records voice + Claude as an audio rework (`calculate_rework_cost` new optional `claude_eur`); a failure keeps the previous video (existing reassembly-failed path) and the mark for a retry (`run_revoice_anchored` then rewrites). No rework round counted and no budget check when no scene is redone (`_run_redo`, `redo_scenes_batch`). Page: controls hidden and refused while the job runs; ✕ and "add scenes" not on anchored generated jobs; an old card without scene id sends nothing ("riapri il video dalla libreria"); onDrop moves every per-position mark; status read fresh before routing; rework panels closed only after the server accepted; one cost question including the new narration (about 0.30 EUR) and "più eventuali riprove automatiche".
- Tests: test_narration_resync.py N1-N15 (real server functions, fakes only for the narration generator, the assembly and the overlay): 20/20 PASS; the helpers do not exist on main. test_scene_cards.js SC0-SC31: 38 PASS; on the previous page 12 FAIL. Full regression and fake runs: see register block 147. NOT RUN: a real rewrite (Claude + voice, about 0.10-0.30 EUR, needs Michele's ok), the real page in a browser.
- FMEA: PROPOSED rows, no score: (a) after a reorder the voice speaks of another room / the clip speeds belong to the old order (detection: N8-N10; in production the timeline `targets` change and `narration_rewritten_at` is set); (b) a free reassembly uses up the rework budget or is refused by it (N4, N7); (c) a list sent with old scenes without id loses every clip (SC29); (d) a failed rewrite leaves a broken video (N12: previous video kept, operator alerted, mark kept); (e) money spent on a text when a clip is missing (N13: nothing written).
- Control plan: test_narration_resync.py before any merge touching redo_scenes_batch, _run_redo, run_reassemble_only, run_revoice_anchored, _keep_scene_fields or generate_narration_and_derive_scenes' signature; test_scene_cards.js before any merge touching the scene cards or submitRework.
- LIMITS: a replaced photo is assumed to show the SAME room (its category is inherited, not recognised; the page says so); its photo fact is empty. A removed scene on an anchored job is refused (6 scenes). The Claude cost of the rewrite is read from the process-wide counter (a URL intake running at the same moment can add its tokens). A reorder of an anchored DRAFT before the first generation is not covered (backlog).

## 2026-12-03 (DOC-2026-12-03b) - versioned delivery for partner videos (NOT merged, NOT deployed)
- Change (register blocks 149-150, branch `versioned-delivery`, Michele 2026-12-03): at the release of a partner (Relinx) video the server keeps a copy `delivered.mp4` (`_deliver_copy`: `delivered_path`, `delivered_at`, `delivered_count`). With a copy the partner always sees "completed", its link and downloads the copy (`_partner_view_status`, `_partner_status_payload`, the duplicate answer, `download_video_for_partner`), whatever the job does. A successful reassembly of a delivered job puts `released` back to false (new release needed; automatic release mode releases it, manual mode notifies again). The new release replaces the copy and sends "completed" again with the new field `updated_at` (only from the second delivery). No "failed" webhook for a job with a copy; "Rifiuta" refused on it; a delivered video under rework may be stopped. Videos released before this change get their copy at the start of their next reassembly, before the file is overwritten (`delivered_at` = their release time). `released_at` keeps the FIRST release (kpi_stats).
- Tests: test_versioned_delivery.py V1-V13 (+V4b) 14/14 PASS (real server functions, fakes only for the assembly and the webhook POST); on the previous server it crashes at V1. Full regression and fake runs: register block 150. NOT RUN: production, Relinx's real endpoint.
- FMEA: PROPOSED rows, no score: (a) the partner gets an unapproved new version behind its link (detection: V3, V9); (b) the partner sees "processing"/"failed" for a video it already has (V2, V5, V13); (c) the new version is never released because nobody is told (V4, V4b); (d) a release that cannot copy delivers nothing silently (V12: 500, nothing released).
- Control plan: test_versioned_delivery.py before any merge touching release_job, run_reassemble_only, the partner status / download / webhook functions, reject_job or release_rule.
- LIMITS: `updated_at` is a new webhook field: Michele tells Relinx (message point 5). GET /v1/videos/{id} does not carry `updated_at`. One extra video file per delivered partner job (deleted with the job folder).

## 2026-12-03 (DOC-2026-12-03c) - room of a replaced photo; photo shape on a generated video (NOT merged, NOT deployed)
- Change (register blocks 152-153): «Sostituisci foto» gives the new scene the room READ by the existing photo analysis (`selection_feedback` -> `category`, one of the 6 rooms; none -> old room kept); the room drives the anchored narration rewrite. A new photo whose shape (`photo_format.trimmed_size`) differs from the video's `output_format` is refused: page (`confirmPhotoFeedback(newlyAddedSceneIndices)` in `submitRework`) and server (`redo_scenes_batch`, 409 before any photo is saved).
- Tests: test_narration_resync.py N21-N27 (32/32 PASS), test_selection_feedback.py S1/S9/S10/S12/A5 (0 failures), test_photo_feedback.js F11-F15 (0 failures), test_scene_cards.js (0 failures). Full regression: only test_data_dir fails (known); fake instance 5/5, 15/15, 11/11.
- FMEA: PROPOSED rows, no score: (a) a replaced photo narrated as the wrong room (detection: N21-N22, N26); (b) a portrait photo cut into a landscape video after generation (N23, N27, F11).
- Control plan: run test_narration_resync.py, test_selection_feedback.py and test_photo_feedback.js before any merge touching `_keep_scene_fields`, `redo_scenes_batch`, `selection_feedback` or the page's rework path.
- LIMITS: the room is read by the same single vision answer as the selection (Sonnet), never measured on replaced photos; not seen in production.

## 2026-12-03 (DOC-2026-12-03d) - per-job resolution, 720p clips upscaled to 1080p (NOT merged, NOT deployed)
- Change (register blocks 155-156): resolution chosen per job (360p / 720p upscaled to 1080p by Topaz / 1080p; default = PVS_LUMA_RESOLUTION); every clip of a job (first run and reworks) and its cost use the job's resolution; Topaz with current fal parameters (factor from the short side, Proteus, H264), temp file outside clips/; a partner release is blocked when any current clip is under 1080p or cannot be measured.
- Tests: test_upscale_720.py U1-U11, test_delivery_block.py D1-D12 (now exits 1 on failure), test_job_resolution.py R1-R9, test_cost_real_model.py (K12, K21, K21b), test_scene_cards.js SC22: 0 failures. Full regression: test_data_dir (known) and test_editjob_race.js (known, fails on main, backlog 2026-12-02) only. Fake instance 5/5, 15/15, 11/11 (instance at its own resolution; the 720p + Topaz path is NOT run on the fake instance).
- FMEA: PROPOSED rows, no score: (a) a 720p clip delivered to the partner after a failed upscale (detection D7, D12); (b) a cost priced at the wrong resolution (U11, K21); (c) a video mixing resolutions after a rework (R5, R7); (d) Topaz billed at 1440p (U1-U3).
- Control plan: run the four test files above before any merge touching video_generation.generate_video_single / _upscale_video, cost_tracker Luma prices, _delivery_block_reason or the resolution select.
- LIMITS: not run with real providers; the Topaz price is read from the fal page, not measured on the bill; a full 720p video (about 3 EUR) needs Michele's ok.

## 2026-12-03 (DOC-2026-12-03e) - server share and fixed costs in the dashboard (NOT merged, NOT deployed)
- Change (register blocks 158-160): the ACTUAL cost uses the same server share as the estimate (VPS monthly cost / finished jobs of the last 30 days; was a fixed 34.79/20 = 1.74 EUR); the daily auto-start cap counts each job's OWN estimate / real cost WITHOUT the server share (8.7 only when a job has no estimate); the operator page's "Rifai" price is per job at its resolution (`cost_tracker.one_scene_rework_eur` = `calculate_rework_cost` of one scene; 1.1 only as fallback). Recorded costs of old jobs are not recalculated.
- Tests: test_infra_cost.py I6-I10, test_auto_start.py S25-S30 (S29: one video in 30 days, server share 34.79, does not block the cap), test_scene_rework.py A6 (no second rework pricing in api_server), test_cost_real_model.py: 0 failures. Full regression and fake instance: register block 160.
- FMEA: PROPOSED rows, no score: (a) auto-start blocked by the server share at low volume (S29); (b) cap under-counting a job whose draft was estimated at a lower resolution than it runs at (no test: the estimate is made at the instance default the job will run at; it is wrong only if PVS_LUMA_RESOLUTION changes between draft and start); (c) wrong redo price shown to the operator (I9, I10).
- Control plan: run test_infra_cost.py and test_auto_start.py before any merge touching cost_tracker infra/rework pricing, auto_start or /operator/status.
- LIMITS: with few videos a month the recorded real cost carries a large server share (34.79 EUR with one video): requested behaviour, shown to Michele. Real 720p video measured on job 9da3088e (block 160).

## 2026-12-03 (DOC-2026-12-03f) - the video being priced counts itself in the server share (NOT merged, NOT deployed)
- Change (register block 162, Michele "1 si"): server share = monthly VPS cost / (other videos finished in the last 30 days + this one); test/simulator videos stay in the count (Michele "2 no"). `_record_actual_cost` excludes the job itself from the count.
- Tests: test_infra_cost.py I4, I5, I6, I8, I11-I13 (13/13); test_auto_start.py, test_cost_real_model.py, test_scene_rework.py, test_clip_qc.py: 0 failures. Full regression: register block 162.
- FMEA: PROPOSED row, no score: a video counted twice in its own share (detection I11, I13).
- Control plan: run test_infra_cost.py before any merge touching get_infra_cost_per_job or _get_rolling_monthly_job_count.
- LIMITS: estimate and actual can differ when other videos finish in between (by design).

## 2026-12-04 (DOC-2026-12-04a) - anchored narration for 5-7 scenes (NOT merged, NOT deployed)
- Change (register blocks 164-167, Michele): blocks of 2 or 3 scenes, never 1 (`scene_timing.BLOCK_LAYOUTS`: 5 = 3+2, 6 = 2+2+2 unchanged, 7 = 2+3+2); when the rule's split fails every attempt, the alternative (5: 2+3, 7: 2+2+3) gets one more round. First narrations (URL / Relinx / manual drafts) keep the 6-scene rule exactly as before (`any_block_count` only on the rewrite of a generated video: review of block 167). On a generated anchored video a scene can be removed down to 5 or added up to 7: the narration is rewritten (same path as reorder/replace); an added scene must bring the room read by the photo analysis (else 409 before any photo is saved). Revoice uses the split stored in the timeline (`block_sizes`). The 6-scene prompt text is the same as before, word for word (checked); the automatic selection stays 6.
- Tests: test_narration_5_7.py (L1-L5 split rule, P1-P10 timing, S1-S12 text rules/prompt, C1-C8 orchestration with fakes incl. the alternative split, W1-W10 server/page wiring) 49/49; test_revoice.py R9-R13 (13/13); test_block_narration.py 75/75; test_narration_resync.py N1, N6 updated + N28-N32 (37/37); test_scene_cards.js SC23c-d; test_scene_timing.py, test_anchor_timeline.py, test_scene_script.py, test_narration_resync.py unchanged and passing. Full regression and fake instance: register block 167.
- FMEA: PROPOSED rows, no score: (a) a sentence heard over the wrong scene in a 3-sentence block (P6-P7, S3, S8-S9, C2); (b) a 5/7-scene text recorded with the wrong split on revoice (R11, W5); (c) an added scene narrated without its room (W3, W7, W10); (d) extra Claude/voice spend from the alternative split (C5-C7: only after the rule failed, nothing voiced for a rejected split, none for 6 scenes).
- Control plan: run test_narration_5_7.py, test_revoice.py and test_block_narration.py before any merge touching scene_timing block functions, scene_script block rules/prompt, listing_scraper _block_narration / revoice_blocks, _anchored_list_change or the page's scene add/remove.
- LIMITS: never run with the real model and voice for 5 or 7 scenes: a real test needs Michele's ok (about 0.30 EUR per narration attempt; no clip). The 3-sentence block timing is planned, not measured on real audio.

## 2026-12-04 (DOC-2026-12-04c) - first generation with 5 scenes when the listing has only 5 usable photos (NOT merged, NOT deployed)
- Change (register blocks 169-172, Michele: "scendiamo a 5 quando anche l'approccio con i duplicati di stanze non aiuta"): `_block_count_ok` allows 5 at the first narration (7 stays rewrite-only); the server keeps the 6-photo pre-selection for a 5-scene narration through `listing_scraper.selection_for_narration` (drops the stale "needed 6" gap note); a 5-scene block narration that fails returns a failure at once (no extra 6-scene text call); `draft_check` C3/C4 (auto-start) accept 5 scenes ONLY with an anchored narration of 5 targets, voice 21-27 s.
- Partner effect (rule 4): a Relinx listing with exactly 5 usable photos went to `failed` / `insufficient_photos`; with this change it becomes a 25 s video (and, with auto-start, starts by itself). Release for Relinx only after Relinx agrees.
- Tests: test_narration_5_7.py F1-F6 (56/56), test_draft_check.py T5-T5e (21/21), test_scene_script.py C3-C4 updated (85/85).
- FMEA: PROPOSED rows, no score: (a) a 5-scene draft whose narration was written for 6 auto-started (T5d); (b) a 5-photo job failing on the stale gap note (F2b); (c) paid fallback call after a failed 5-scene narration (F6).
- Control plan: run test_narration_5_7.py, test_draft_check.py and test_scene_script.py before any merge touching selection reuse, `_block_count_ok` or draft_check C3/C4.
- LIMITS: not run end to end (the fake instance classifies every photo as living, so it cannot produce a 5-photo listing); no real 5-scene narration heard yet.

## 2026-12-08 (DOC-2026-12-08) - quality of the delivered video, switch PVS_FINAL_QUALITY (NOT merged, NOT deployed) [superseded for "high" by DOC-2026-12-10d: 8 Mbps]
- Change (register blocks 175-178): one function `video_assembly.final_video_encode_args()` gives the encoder settings of both encodes of the delivered file (assembly and `api_server._overlay_narration_audio`). `standard` (default, unset) = the fixed 4000k used since 2026-07-03, unchanged. `high` = 22 Mbps average, 25 Mbps peak, BT.709 colour tags.
- Partner effect (rule 4): with `high` the file Relinx downloads is ~85-90 MB per 30 s instead of ~17 MB, sharper, and slightly different in colour (correct BT.709 conversion). Switch on only after Relinx agrees. The operator preview (preview_proxy.py) is unchanged.
- Tests: test_final_quality.py Q1-Q11 (11/11): defaults, unknown value, wiring of both encodes, real assembly standard (~4-5 Mbps, no tags) and high (>12 Mbps, BT.709), real narration overlay with high (22.1 Mbps, BT.709, 1920x1080).
- FMEA: PROPOSED rows, no score: (a) delivered file too large for the partner's upload/storage (Relinx to confirm); (b) disk use per job ~5x on the final and on delivered.mp4 (disk monitor); (c) switch left on "high" by mistake before Relinx agrees (pvs-status shows PVS_ settings).
- Control plan: run test_final_quality.py before any merge touching video_assembly encode, _overlay_narration_audio or the switch.
- LIMITS: not run on a real job end to end in production; quality measured on rebuilt videos (blocks 175-176), not on a job produced by the server with "high".

## 2026-12-10 (DOC-2026-12-10) - "Ricostruisci bozza" for a Relinx draft (REBUILD-DRAFT, NOT merged, NOT deployed)
- Change (register block 199): `POST /jobs/{job_id}/rebuild-draft` and the operator-page button "Ricostruisci bozza" (only a Relinx job in draft with the full stored request). It runs the SAME builder as a new partner job (`_build_relinx_job_in_background`) on the same job id, from `partner_payload`. Old images folder and narration.mp3 are renamed `*_before_rebuild_<time>` (never deleted); `draft_rebuilds` keeps a summary of the old draft; `auto_start`, failure fields and the cached auto-start check of the job are dropped. The builder's two failure clean-ups now remove only the photos it just downloaded (`img_dir`), not the whole job folder (same effect on a new job, whose folder holds only job_meta.json, re-saved).
- Partner effect: in_review -> processing -> the usual path (auto-start, completed with the link, or failed with the usual codes). States of every partner draft; nothing new for Relinx (Michele 2026-12-10). Same external_ref.
- Tests: test_rebuild_draft.py R1-R23 (23/23, venv python): refusals (unknown job, not a draft, not Relinx, truncated/missing/unreadable request, other external_ref, missing agency, busy lock, second press while rebuilding), accepted path (same builder once with the stored request and agency, old refusal and cached check dropped, scenes cleared, nothing deleted, history, lock released, stored request unchanged), builder clean-up, one builder, operator page. Real 14d49346 stored request parsed by the real model (20 photos). Partner suites, test_failed_clips, test_rework_stop, test_versioned_delivery, test_photo_orientation, test_final_photos PASS.
- FMEA: PROPOSED rows, no score: (a) a rebuild of a draft Relinx is about to resend gives two videos for one listing (duplicate alert exists for a different external_ref; tell Relinx not to resend); (b) a rebuild that fails sends "failed" to Relinx for a request that was in_review (the same as any refused new job); (c) a server restart during the rebuild leaves the job "queued" like a new partner job (orphan recovery as today).
- Control plan: run test_rebuild_draft.py and test_partner_payload.py before any merge touching the partner builder, partner_payload or the auto-start check cache.
- Review fixes (block 200): old draft kept whole in `before_rebuild_<time>/` (job_meta copy, images, narration); cached auto-start check dropped by the builder; half-failed move put back. Tests now R1-R24 + R15b, R20b (26/26). Partner effect corrected: Relinx sees in_review -> processing -> in_review -> processing -> completed.
- LIMITS: not run end to end on the fake instance; first real use is 14d49346; 24 h spend cap counts by created_at (an old rebuilt draft is outside the window: proposed, not fixed).

## 2026-12-10 (DOC-2026-12-10b) - missing clip redone automatically also when the other stops are minor flags (AUTO-REDO-MISSING, NOT merged, NOT deployed)
- Change (register block 202): in the first-generation QC gate the minor flags are judged (auto_rework.approvable_flags) also when a clip was not generated; with a missing clip the approval is applied once inside the automatic rework branch (as already for a rejected scene) and auto_rework.plan redoes the missing clip once. Flags not approvable, budget refused or scene already redone -> the job stops for the operator as before.
- Found on 14d49346 (2026-12-10): 2 minor flags + 1 clip lost to a Luma read time-out -> no automatic action, operator needed.
- Partner effect: none (the job stays "processing" during the rework).
- Tests: test_auto_rework.py B13-B14d (wiring, approval applied once, plan with missing clip and cleared/not cleared flags), FAILS 0; test_failed_clips, test_rework_stop, test_rework_safety, test_alt_photo_rework, test_rework_qc, test_scene_rework PASS.
- FMEA: PROPOSED row, no score: a missing clip redone while a flagged scene the operator would have refused is approved by the system (same risk as today's auto-approval without a missing clip; listed for later review).
- Review (block 203): also widens rejected + missing + minor flags to an automatic rework; approved flags removed from awaiting_scenes in the rework branch (B14e).
- LIMITS: the gate is checked by source wiring and by the pure planner, not by running run_pipeline (no fake run of a Luma time-out).

## 2026-12-10 (DOC-2026-12-10c) - job cost prices only clips made or billed (COST-MADE-CLIPS, NOT merged, NOT deployed)
- Change (register block 204): `_record_actual_cost` passes `video_billed` (clip on disk, or a .lost.json billed generation) to `cost_tracker.calculate_actual_cost`; a scene with neither is not priced. Default None keeps the old behaviour for any other caller.
- Tests: test_cost_billed.py C1-C11; test_infra_cost (window widened), test_cost_real_model, test_clip_qc, test_failed_clips PASS.
- FMEA: PROPOSED row, no score: a generation billed by the provider with no .lost.json (time-out before the id came back) is now NOT priced: the cost may be ~0.37 EUR low per such case (before: always priced, also when not billed). Which one is right needs Luma's usage page.
- Review fixes (block 205): billed calls recorded also after a poll exception once Luma returned the id, and on a failed download; mask built from the run's own clip list (no stale files). Tests C1-C15.
- LIMITS: not run on a real job; past job costs unchanged; a time-out before Luma returns an id is treated as not billed (UNVERIFIED).

## 2026-12-10 (DOC-2026-12-10d) - PVS_FINAL_QUALITY "high" = 8 Mbps, about 30 MB per 30 s (FINAL-30MB, NOT merged, NOT deployed)
- Change (register block 213): final_video_encode_args "high" 22000k/25M/50M -> 8000k/12M/16M, BT.709 tags unchanged. Asked by Relinx (size) and Michele (1080p at about 30 MB).
- Partner effect: the next delivered files are about one third of the size; a re-delivered video sends "completed" again with updated_at (versioned delivery).
- Tests: test_final_quality.py Q1-Q11 (11/11).
- LIMITS: measured on 14d49346 and on synthetic test clips only.

## 2026-12-10 (DOC-2026-12-10e) - scene photo bound to its scene after a reorder (SCENE-PHOTO-IDS, NOT merged, NOT deployed)
- Failure mode: after a reorder/add/remove, a scene with no <scene_id> photo showed (and a new generation would use) the photo saved at its NEW position, i.e. another scene's photo (14d49346, two identical cards). Severity: wrong room in a redo/Sostituisci; detection: operator only.
- Control: freeze_ids binds photos on the first freeze; image_file_for_scene is the one resolver (id, position only while order unchanged, director_history for older frozen jobs, else None). Also the rework photo (scene_rework.find_source_image) and the start check. Resume refused after a reorder. Test: test_scene_photo_ids.py I1-I20 PASS. Not run: fake_scene_add_remove.py (needs root).

## 2026-12-10 (DOC-2026-12-10f) - PROVISIONAL risk criteria in the photo selection (RISK-SELECTION, NOT merged, NOT deployed)
- Failure mode: a photo with people, a mirror near the camera or another measured hazard is chosen while a safer photo of the same room exists (14d49346 bathroom). Control: filter_risky_candidates in the shared selection step; kill switch PVS_RISK_SELECTION=0. Cost: about 0.15-0.45 USD per video (Claude, measured per job).
- Phase 2 (block 222): an interior room with only people photos skipped in the standard selection while 3 environments remain; room order for the narration follows. Test: test_risk_selection.py R1-R22 PASS (fake checklist). Not run: real selection on a listing (paid). Control plan: first real jobs checked in selection_report (risk, risk_score, summary in the log); each rule confirmed statistically by the learning loop.

## 2026-12-10 (DOC-2026-12-10g) - risk checklist only on the photos that can be used (RISK-LAZY, on PR 56, NOT deployed)
- Failure mode: a photo that the lazy walk did not check (people) is used: through the view order, the backfill, premium backfill or the alternative photo. Control: risk_vet_head after order_distinct_views (first 2 of every room) and at every backfill pick; pick_alternative_photo checks before use. Test: test_risk_selection.py R26, R30, R31 PASS (fake checklist). Cost control: R29 (36 photos, 12 checklists instead of 36). Not run: a real listing (paid). Control plan: first real job: count of "Risk criteria" calls and cost in the job's claude_usage.

## 2026-12-10 (DOC-2026-12-10h) - a possible duplicate does not start by itself (DUPLICATE-HOLD, NOT merged, NOT deployed)
- Failure mode: the same listing sent again by the partner with a new external_ref is generated a second time (f3c15388, ~7-8 USD). Control: auto_start.decide holds a draft with possible_duplicate_of ("held"); only the operator starts it. Test: test_auto_start S19-S23, test_partner_duplicates PD14b, fake_idempotency 10/10 + held state and manual start on the fake instance: PASS. Not covered: a duplicate the detection does not see (different photos AND different text): unchanged.

## 2026-12-11 (DOC-2026-12-11a) - USA partners, volume, Relinx quality checks (scoping only; FMEA scores are PROPOSALS, not reviewed by Michele; every test NOT RUN)
- Volume (update of T-V1..T-V4, 2026-12-09): no new test; bottlenecks added in backlog DOC-2026-12-11a. F47: the daily cap in production is 100 EUR (PVS_AUTO_START_CAP_EUR, pvs-status 2026-12-11) against about 145 EUR/day at 1,000 videos/month: at volume the cap stops legitimate jobs before the 1,000/month target; a per-partner daily and monthly cap stays to evaluate after T-V1..T-V3.
- New FMEA rows (proposals):

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F73 | P3 | Self-service photographer account (USA pilot) without its own spend and volume limit | One account generates many paid videos, unpaid or above its card limit | Pay-per-use card payment, own API key per account | 8 | 3 | 5 | 120 | None (not built; today only per-agency 2/24h and the global daily cap) | Scoping only: per-account spend and volume limit checked BEFORE any paid call; card authorised before the job starts; test T-US3 when built | Open | scoping |
| F74 | P4 | English narration (en-US) ships with Italian left in the pipeline | Wrong language, wrong pronunciation or wrong timing in a US video | Italian fixed in several places (voice default it-IT, prompt, tone rules, lexical fixes, subtitles, on-video texts, pronunciation file) | 7 | 5 | 4 | 140 | Off-app demo only (block 174/176) | List every Italian-fixed place first (backlog 2026-11 language item), one shared language parameter, test T-US1. 2026-12-11 (block 245): built - one language per job from the partner request (language "en" -> en-US voice), the narration language follows the voice (voice_generation.text_language); scene_script one rule table per language read by prompt and validator, English prompt; Italian word fixes not applied to an English voice; no Italian fallback for an English job; photo facts off in English (first version). Italian path compared with main on 78 real narrations: identical (test_en_narration IT1-IT6). 2026-12-13 (block 248): real test RUN (3 drafts, block 246); draft_check C10/C11 were Italian-only and refused the English draft 06895a8f: now read the language from the voice (test_draft_check T17-T22). | Open (real drafts PASS; staged-photo choice open) | ACT |
| F75 | P1 | A partner draft is never started and nobody is told | The agency waits hours or days for a video (0db60b92: about 30 h, 2026-12-12) | Auto start switched off server-wide (tests), waiting for a slot for long, start not evaluated | 8 | 3 | 6 | 144 | Alerts only for refused, daily cap and duplicates; none with auto start OFF or a long slot wait | 2026-12-13 (block 248): auto_start.stalled_drafts + one e-mail per draft after 60 min, auto start on or off; flag draft_stall_alerted (cleared on rebuild); never switch auto start off server-wide for tests | Closed (test_auto_start S25-S37 PASS; real alert NOT RUN) | CTRL |

- New tests, all NOT RUN:
  - **T-US1** English narration in the normal flow: one test listing on the fake instance (no paid call), then one real test listing (estimate first, Michele's ok). PASS = narration text fully English, en-US voice, no Italian word or Italian pronunciation fix applied, sync with the scenes as in Italian (anchored timeline, no fallback), "Generated with AI" unchanged. 2026-12-11 (block 245): FAKE PART PASS (fake_partner_e2e with PVS_E2E_LANGUAGE=en, anchored on: 11/11, job language en, voice en-US-Chirp3-HD-Aoede, narration_mode anchored, text English); real test listing NOT RUN.
  - **T-US2** Portrait at 360p on 9da3088e (landscape photos, output_format=portrait): crop of every scene and camera moves, judged by Michele. Cost estimate first. NOT RUN.
  - **T-US3** Per-account spend/volume limit (only when F73 is built): a request above the limit is refused before any paid call, on the fake instance. NOT RUN.
  - **T-RX1** Relinx delivered file at about 30 MB: same resolution as the clips (1920x1080 or 1080x1920), no visible artefacts (SSIM against a high-bitrate re-encode of the same timeline, look by Michele) on the last 3 delivered videos. Zero cost, read only. NOT RUN.
  - **T-RX2** The partner download (/v1/videos/{id}/download) gives Relinx the full-quality file: hash of the file downloaded with the test partner key = hash of delivered.mp4; the preview is a different file. Zero cost. NOT RUN.

## 2026-12-11 (DOC-2026-12-11b) - keep the Luma original of every clip (LUMA-ORIGINAL, block 227, NOT merged, NOT deployed)
- Failure mode addressed: a visual defect in a delivered clip (f3c15388 scene 6, floating white specks) cannot be traced to Luma or to the Topaz upscale, because the Luma 720p file was deleted. Control: the 720p file of every upscaled generation is kept in <job>/luma_original/, the clip's provenance points to it. Test test_luma_original.py O1-O12: 12/12 PASS (review fixes: no keep outside clips/, no rmdir race on _upscale_tmp) (fake providers). Regression: test_upscale_720, test_fake_video_cascade, test_clip_provenance, test_upload_fault_clip, test_clip_id_binding PASS.
- New risk introduced (F21 disk): about 60-100 MB more per job (and in the backups). At today's volume about 3 GB/month, disk 32%. The disk threshold routine (DOC-2026-12-10i) must decide when originals can go (not while the speck/learning analysis needs them). NOT seen on a real job yet.

## 2026-12-11 (DOC-2026-12-11c) - test results, zero cost (register block 229)
- T-RX2: PASS by code and file hash (webhook link = download route = FileResponse of delivered.mp4, same md5 as the final on 14d49346). Partial: no HTTP download with a partner key; Relinx's player not checked.
- T-RX1: PASS on 1 video (14d49346: 1920x1080, 7.7 Mbps, blockiness/sharpness within 2% of its source clips). Partial: one video; end-to-end on the video Relinx publishes still NOT RUN.
- Fallback narration: 0 of 14 since 2026-11-08 (15 of 89 before, Oct-Nov). Proposed: watch only.
- Speck detector (tools/speck_scan.py): NOT usable yet (exteriors with foliage give false alarms above the only positive). F-row for specks stays without an automatic control; the Luma original kept (block 227) is the current control for diagnosis.

## 2026-12-11 (DOC-2026-12-11d) - disk threshold routine (DISK-ROUTINE, block 231, NOT merged, NOT deployed)
- F21 (disk fills): control added: warning at 70% with what takes space; automatic cleanup from 80% to 65% (test files, then whole idle jobs via retention_policy); generation paused at 90% and lifted by the routine only for its own pause under 80%. Tiers 2 (backups beyond the minimum) and 3 (intermediate files of delivered jobs) NOT built (Michele's decisions, block 230). Test test_disk_routine.py D1-D21 21/21 PASS (stubbed). NOT seen at a real 70/80/90% (disk 31%).
- New failure mode (proposal): the routine pauses generation at 90% and the pause stays while the server cannot be reached to lift it (retried every 30 min by the message mark, visible as the existing pause banner). Until tiers 2-3 exist, a disk filled by BACKUPS makes retention remove all eligible idle jobs (design note for Michele). Detection: the pause banner in the app and the maintenance notification at pause time.

## 2026-12-11 (DOC-2026-12-11e) - disk routine tiers 2-3 and verified weekly backups (block 232, NOT merged, NOT deployed)
- F21 (disk fills): tiers 2 (backups beyond the minimum, only verified weekly tarballs count as the minimum) and 3 (intermediate files of finished jobs, then Luma originals) added before whole jobs. Tests test_cleanup_tiers 22/22 (real removals in temp folders), test_disk_routine 22/22 (stubbed); old copies only after 14 idle days (review). NOT seen at real thresholds.
- F42 (job data lost / backup): weekly tarball now verified (gzip -t + listing, .ok marker); ops/test_backup_v2.sh FAILS 0. Risk accepted by Michele 2026-12-11: backups on the same disk as the data (no off-server archive until volumes arrive).
- New failure mode (proposal): tier 3 removes a file a redo needs. Control: only files the resolver never reads (identical same-scene copies) or rebuilt on use (preview cache) or old copies; pre_pace excluded; path guard inside a job folder; test T3.

## 2026-12-11 (DOC-2026-12-11g) - test material by events (TEST-RUNS, block 236, NOT merged, NOT deployed)
- Michele 2026-12-11: option A, complete ("una volta forever"): new module test_runs.py, store jobs/_test_results/, runs closed by Claude through a root block after Michele's judgment; open runs never removed automatically except their media at >= 90% disk.
- F21 (disk fills): tier 1 of the disk routine now removes closed runs and old media without a card (30 days since 2026-12-11 block 240, was 14, before that 3; legacy material from 2027-01-11); at >= 90% also the media of open runs. Test test_disk_routine D23, test_test_runs TR10-TR18, TR27-TR28, TR39, TR47.
- New failure mode (proposal, cost): paid test results removed before anyone saved them (happened: run 1209_142409 would have gone ~13/12 under the 3-day rule; copied to data_keep, block 235). Control: data files never removed automatically; media of a run only after its close (archive checked file by file, TR18) or at >= 90% disk.
- New failure mode (proposal, cost): an experiment spend cap restarts from zero when its counter moves to the store. Control: the legacy counter is copied in on first use (test_runs.data_file / adopt_legacy), TR22, TR37-TR38.
- New failure mode (proposal): the new /test-scratch/<run>/<file> route exposes data never meant to be public. Control: only run folders with a card, never the card, no symlinks, one level; legacy folders (facade/ with listing urls) not served (TR29-TR32).
- Review fixes (block 236): legacy material without a card never removed by age (only at >= 90%); a closed run with files added after the close is kept; daily mail only for runs left open; route media only. TR39-TR46.
- Tests: test_test_runs.py TR1-TR46 PASS (temp folders only); test_end_frame 32/32; existing suites re-run after the change, all PASS (test_end_frame, test_exp_*, test_learning_loop/seed, test_sync_preview, test_prompt_ab, test_video_library V11 updated, test_disk_routine 23/23, test_cleanup_tiers, test_retention_policy, test_health_kpi, test_media_links, test_luma_original, test_stuck_jobs, test_clip_qc). NOT seen in production: the first real run with a card, the first close, the first removal.

## 2026-12-14 (DOC-2026-12-14) - presentation options: music, on-screen texts, videos without voice (PRESENTATION, blocks 253-254, NOT merged, NOT deployed)
- What changed: job["presentation"] {voice, music, captions}; missing = today's video. Drafts (URL and partner) take the request's choice, else the agency default, else today's video. Voice off = no narration call (nothing paid), classic 5 s clips, music required. Partner API: optional field `presentation` (invalid = 422 before anything is created). Relinx does not send it: its videos are unchanged.
- New FMEA rows (proposals, scores not reviewed by Michele):

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F76 | P2 | A video is delivered silent (no voice, no music) | The agency gets a mute video | Voice off with a missing or unknown track; track folder empty on the server | 7 | 2 | 4 | 56 | One check _presentation_problem used by the partner field (422), the agency default and the job endpoint (400); voice off without a track = the first track; no track installed = voiceless request refused | Root block copies the tracks to the production music/ folder before the release; a missing file at assembly is logged | Closed (test_presentation P16, P18, P21-P23; fake e2e P1, P3) | CTRL |
| F77 | P2 | A draft without voice is refused or wrongly passed by the automatic start | A partner voiceless video never starts, or a voiced draft without narration starts | draft_check voice checks (C2/C3/C9/C10/C11) applied to a voiceless draft, or skipped for a voiced one | 6 | 3 | 3 | 54 | draft_check skips them only when the presentation has voice off AND the mode is "none" | - | Closed (test_presentation P34-P36, test_draft_check 27/27) | CTRL |
| F78 | P3 | On-screen texts show raw category names or invented facts | Unprofessional or false texts in the video | Caption call fails and falls back to category names; model invents | 5 | 3 | 5 | 75 | Forced texts: on failure none (no category names); prompt: room + one fact from the listing only, in the job language | Operator sees the texts on the draft scene cards before "Genera video"; first real voiceless video checked by Michele | Open (test_presentation P29-P33; real texts NOT RUN) | ACT |
| F79 | P4 | Turning the voice off on an anchored video still pays a narration rewrite | Unneeded voice/Claude spend | narration_stale rewrite run at assembly regardless of voice | 3 | 3 | 3 | 27 | run_reassemble_only skips the rewrite when voice is off; the mark stays | - | Closed (test_presentation P26) | CTRL |

- Tests: test_presentation P1-P36 ALL PASS; test_package1 27/27 (C1 updated, C1b new); test_draft_check 27/27, test_auto_start, test_failed_clips 20/20, test_narration_resync 37/37, test_selection_report 33/33, test_rebuild_draft 26/26, test_en_narration, test_partner_payload/states/failure/webhook, test_anchor_timeline 102/102, test_scene_rework 77/77, test_versioned_delivery 21/21: PASS. Fake e2e with PVS_E2E_PRESENTATION=novoice: see register block 255. NOT RUN: a real voiceless video (Claude texts, real track) in production.
- 2026-12-14 (block 257, Michele: "Si può fare video muto ... Voce, scritte e musica sono tutti facoltativi"): F76 redefined. A silent video chosen by the request, the agency default or the operator is allowed (it still gets the lead/trail pads and an audio track of silence). The risk left: a CHOSEN track missing on the server -> the video is made without music and the operator gets one e-mail per assembly (was: refused). The Opus-review refusal before spend (block 256) is removed with it. Tests: test_presentation P16, P18, P22, P23, P38, P39, P41, P44-45 updated, P49 new; fake e2e PVS_E2E_PRESENTATION=silent.
- 2026-12-14 (block 258, review of presentation-fixes): F76 as it stands now (replaces the row above, which is kept as written):

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F76 (rev. block 258) | P2 | A video meant to have music is delivered without it | The agency gets a video without the music it asked for | Chosen track missing on the server (folder not copied, track renamed, music: true with an empty folder) | 5 | 2 | 4 | 40 | One check _presentation_problem (unknown track name = 422 / 400); at the assembly a chosen track that is missing gives a video without music and ONE e-mail to the operator per assembly ("auto" kept when no track exists, so it is reported). A silent video (no voice, no music) is a valid choice (Michele 2026-12-14, block 257) | Root block 15 copied the tracks to production music/ (block 258) | Closed (test_presentation P16, P18, P21-P23, P38, P39, P49, P50; fake e2e P1, P3, silent) | CTRL |

## 2026-12-15 (DOC-2026-12-15) - version of partner videos (VERSION, block 261, NOT merged, NOT deployed)
- Change (Relinx agreed 2026-12-15): `version` (= delivered_count) in GET /v1/videos and in the `completed` webhook; `video_url` ends in `?v=N`; each delivered version kept in its own file `delivered_v{N}.mp4` (`_deliver_copy`, map `delivered_files`); `/download` without `v` = latest delivered (as before), `?v=N` = exactly version N, 404 for a version that does not exist (yet), 410 for a version delivered before this change (file overwritten then). A legacy `delivered.mp4` keeps serving its own version.
- Tests: test_versioned_delivery V1-V26 (V20-V26 new: version and link in GET and webhook, exact version download, unreleased new version invisible, legacy job, not-yet-delivered job) 28/28 PASS; fake_partner_e2e E5 (version 1, ?v=1) and E7b (the webhook link downloads the same bytes, ?v=9 -> 404). With Relinx after the release: a second version on a test video (NOT RUN).

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F80 | Delivery | `?v=N` serves a different version from N | The agency shows an old or wrong video | Wrong map version -> file; file overwritten | 7 | 2 | 3 | 42 | One file per version, never overwritten; tests V21-V25 | Relinx test with a second version after the release | OPEN | T-VER1 |
| F81 | Delivery | Disk grows with kept versions | Disk alert earlier | Each re-delivery keeps ~15-30 MB | 3 | 3 | 2 | 18 | Disk routine and monitor | Revisit with backlog item "temporary delivered copy" | OPEN | - |

## 2026-12-15 (DOC-2026-12-15b) - texts = room names; font of the texts (ROOM-NAMES-FONTS, block 264, NOT merged, NOT deployed)
- Change (Michele 2026-12-15): on-screen texts are ONLY the room name (fixed list, no Claude call, zero cost); saving the presentation with texts on rewrites the names on every scene. New presentation key `font` (moderno / elegante / anni20 / classico, default moderno) on the job panel and the agency default; not in the partner API yet.
- Tests: test_presentation P1-P57 ALL PASS (P30-P32 rewritten: room names, no call; P51-P57 new: four fonts draw different shapes, unknown font = moderno, font kept in the presentation, partner `font` still 422, assembly/job/agency wiring, names rewritten every save, UI selects and scene cards). test_package1, test_failed_clips, test_anchored_routes, partner suites, test_final_quality PASS. Fake e2e: see register block 264.
- FMEA: F78 (texts with raw or wrong content) is reduced: no generated facts any more; remaining cause = a photo classified in the wrong room (name wrong), caught by the operator check before delivery.

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F82 | P3 | Text shows the wrong room name | Agency sees "Cucina" on a living room | Scene category wrong (photo classification) | 4 | 3 | 3 | 36 | Operator looks at the video before delivery (manual release) | Count wrong names on the first 20 videos with texts | OPEN | - |
| F83 | P3 | Text in a font not chosen | Agency sees a different style | Font file missing on the server / unknown key | 2 | 1 | 3 | 6 | Unknown key or failed load = moderno (P52); fonts in the repo | - | OPEN | - |

## 2026-12-15 (DOC-2026-12-15c) - agency setup through the partner API (AGENCY-SETUP, block 266, branch agency-setup-api, NOT merged, NOT deployed; release only after Relinx agrees)
- Change: partner profile calls (GET/PUT profile, pronunciation sample max 5, music previews); a narrated video of an unconfirmed agency is held `queued` (nothing built, nothing committed to the spending cap, not an orphan at restart) until confirmation by the partner or the operator, failed after 7 days (`pronunciation_not_confirmed`, webhook); music "auto" by property type; `font` accepted in the partner presentation.
- Tests: test_agency_setup AS1-AS26 (+AS11b) 27/27 PASS; test_presentation, partner suites (PD11 route list updated: the 4 new routes serve no video), test_auto_start, test_agency_workflow PASS; fake e2e E1/H1-H3 (hold, profile, sample, confirmation) - see register block 266.

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F84 | Partner intake | A held video never starts after the confirmation | The agency waits, then the request fails after 7 days | Confirmation path not reaching the hold (other agency record, stored request unreadable) | 6 | 2 | 3 | 36 | Both confirmation paths call _start_pronunciation_holds (AS15, AS18, H3); an unreadable request stays held and is logged | Operator page shows held jobs with their message; alert if a hold is older than 3 days (later) | OPEN | - |
| F85 | Partner intake | A held video fails while the agency was about to confirm | The user must resend | 7-day deadline | 3 | 2 | 2 | 12 | Deadline shown to the user in every answer (message, expires_at) | - | OPEN | - |
| F86 | Spend | Pronunciation samples spent without limit | Voice cost | A partner loop | 3 | 2 | 2 | 12 | 5 per agency, then 429 (AS8) | - | OPEN | - |

## 2026-12-15 (DOC-2026-12-15d) - delivered partner videos expire after 30 days (EXPIRY, block 267, branch delivered-expiry, NOT merged, NOT deployed; release only after Relinx agrees)
- Change (Michele 2026-12-15): a delivered partner video is kept 30 days after its LAST delivery, then its folder is removed except job_meta.json, whatever the disk (run by /diagnostics, the only place job files are deleted; asked again right before each removal); not removed: "tieni", a new version not delivered yet, an operation running. Every delivery says until when the link works (GET and webhook: expires_at + message for the user, it/en); after expiry GET = completed without link + "scaduto" message, download 410.
- Tests: test_partner_expiry X1-X13 13/13 PASS; test_versioned_delivery 28/28 (V13 compares without the expiry fields), partner suites, test_cleanup_tiers, test_failed_clips, test_rework_stop PASS.
- At the release nothing expires at once: production check 2026-12-15, first expiries 2027-01-02 (12940f6f, 748be538 when done, b263110d, fc30cc6b; c032532b is "tieni"), 0db60b92 2027-01-12.

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F87 | Delivery | A video still needed is removed | Agency link broken, no rework possible | Partner did not download within 30 days | 5 | 2 | 3 | 30 | expires_at + message in every delivery; "tieni" protects | Relinx confirms they store every file (they said so) | OPEN | - |
| F88 | Delivery | A half-removed folder still served | Broken download | Removal interrupted | 4 | 1 | 2 | 8 | Any removal marks the job expired (410), next run finishes | - | OPEN | X4-X8 |

## 2026-12-15 (DOC-2026-12-15e) - operator refuses a partner draft (REJECT-DRAFT, block 268, NOT merged, NOT deployed)
- Change: "Rifiuta bozza" on a partner draft (reason required: 5 fixed reasons) -> failed, public input_not_suitable with the reason's sentence, failed webhook, files kept. No new partner state or code.
- Tests: test_versioned_delivery V27-V32 PASS.

| ID | Step | Failure mode | Effect | Cause | S | O | D | RPN | Current control | Action | Status | Plan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F89 | Draft | A draft refused while it is starting | Money spent on a refused video, or a refused video delivered | Race with auto start | 5 | 1 | 2 | 10 | Re-check under the job lock (V31) | - | OPEN | - |

## 2026-12-17 - PREV-4: reason of every rework (branch prev4-rework-reason, register 278-279)
- What changes in a risk area (rework): before each rework round the single runner _run_redo appends job["rework_log"] lines (trigger, reason, note, QC verdict snapshot). No change to rework budget, cost, job states, partner messages, generation.
- FMEA: failure mode "logging breaks a rework" -> log_reasons catches everything, returns [] (test R8); "page blocks a rework" -> the reason is required only when its field is on the page (review fix); "wrong cause recorded after a reorder" -> QC snapshot from the order qc_results refer to (R9b); "log grows without end" -> last 300 lines (R9).
- Tests: test_rework_reason.py R1-R15 + R9b ALL PASS; test_scene_rework 77/77; test_rework_safety 0 FAIL; test_rework_stop 0 FAIL; test_auto_rework FAILS 0; test_alt_photo_rework 25/25; test_rework_qc ALL PASS; test_scene_cards.js 0. Fake instance end to end: fake_rework_stop.py 15 PASS / 0 FAIL (twice, before and after the review fixes); a manual rework with reason neve_puntini through POST /redo-batch recorded with its QC snapshot. NOT RUN: a real production rework (first one after the release).
- Control plan: after release, read rework_log on the first real reworks; the cause statistics (2026-12-04 method) rerun after 30 reworks with reasons.

### 2026-12-19 - F4-L1 Luma limit (register 290-292)
| Test | What it checks | Result | Where |
|---|---|---|---|
| T-V2 provider limits | real calls: Luma max 4 generations at once + request-rate limit (429 before a generation id, not billed); Claude 8, voice 8, Topaz 4 together without refusal | DONE (~1.6 USD) | production keys, run by Michele |
| test_luma_429 Q1-Q10 | 429 retried after 15/30/45/60 s; 402/422 not retried; at most 4 Luma generations in flight; no slot within 20 min = no call; slot always given back; read time-out on a retry never re-sent (maybe-billed note kept); a 429 with a generation id never re-sent | PASS | sandbox, fake HTTP |
| Fake instance end to end (LUMA_DIRECT=true, fal fallback off, faults luma_direct 429 x2) | 3 videos: retries 1/4 and 2/4 in the log, 3 released, 0 failed, T-V3 checks 5/5 | PASS | fake instance |
- FMEA F22 (many simultaneous jobs exhaust provider limits): control added = shared Luma cap (4) + 429 retry. Residual: other processes on the same Luma key (R&D instance, exp tools) are not counted; a scene waiting for a slot shows "Generating video clip" (no "waiting for Luma" message); raising PVS_AUTO_START_MAX_ACTIVE above 2 is still limited by MEMORY (T-V3: 11.9 GB / 15 with 2 videos built together).

## 2026-12-20 - F5 quiet pause (register 297)
- Failure mode: during a generation pause the automatic start retried every partner draft every minute (423, a warning each) and sent "Bozza partner ferma" mails although the pause was deliberate; after the resume, drafts queued behind the 2-job limit could get the same mail at once.
- Control: during a pause _auto_start_tick starts nothing and marks partner drafts "waiting: generazione in pausa" once (refused / held kept, cap_alerted kept); _stalled_draft_tick sends nothing during the pause and for DRAFT_STALL_MINUTES after the resume (resumed_at in the pause file). Relinx sees nothing new (drafts were already not started during a pause).
- Tests: test_pause_quiet.py PQ1-PQ7 7 PASS; test_auto_start, test_operator_inbox (sandbox now stubs the pause state), test_agency_setup, test_release_rule 0 FAIL.

## 2026-12-21 - F8 failed job save reported (register 304-305)
- Failure mode: `_save_job` could not write job_meta.json (disk full, permissions, a value JSON cannot write) and only logged a warning. The in-memory job was right, the disk copy old: a restart or a release reloaded the old state (e.g. a release or an approval lost). Severity high, occurrence low (0 in the production log since 2026-12-21 05:36, short window), detection was none.
- Control: the failure is recorded; the existing 60 s loop retries the save (a transient failure heals with no mail); jobs still failing get ONE mail + push + operator inbox entry ("Non riavviare il server"), once per failure episode (also when mail and push both failed: the operator page already has it). The write itself and the job state are unchanged; Relinx sees nothing.
- Residual: pvs-deploy does not know about a failing save (a release would still restart); a save that keeps failing and healing gets one mail per episode (no cooldown: a new constant needs Michele's ok); a failure is told up to 60 s later; the record is in memory, so a crash loses it together with the unsaved state.
- Tests: test_save_failed.py SF1-SF8 8 PASS; test_pause_quiet 13, test_operator_inbox 24, test_failed_clips 20 PASS.

## 2026-12-22 - Manual job videos removed after 30 idle days (branch retention-30d, register 317-318)
- What changes in a risk area (job state, delivery files): /diagnostics (daily, maintenance cron) removes the videos (every *.mp4, preview_cache/) of MANUAL jobs idle 30 days; photos (images/, enhanced/), audio, job_meta.json stay. The job gets video_removed_at + message; every later operation is refused (_acquire_job_lock). Jobs waiting for approval: one warning at 23 idle days (mail + push + operator page), removal 7 days after the warning only if nobody touched the job since, then a "removed" notice. Partner jobs untouched (own rule, block 267); "tieni" and running/queued/locked untouched.
- FMEA: "a video still wanted is lost" -> only after 30 idle days, "tieni" protects, a not-approved job is warned 7 days before (MR6, MR10), any action after the warning cancels it (MR9); "photos lost" -> only *.mp4 and preview_cache are selected (MR1), and the separate mark keeps the partner rule (which removes everything but job_meta.json) away (MR13); "rework on a job without clips" -> refused (MR11); "removal during an operation" -> skipped when locked, re-check before each item (MR12); "a draft marked removed" -> only jobs with a real video (MR5); "warning spam" -> marked once, same-day rerun silent (MR7).
- Residual: the warning is marked even when mail and push both fail (the operator page has it); the library shows the job with no playable video (message says why); job_meta mtime is the idle clock (as tier 4); first run after release removes 6 done videos (0.79 GB, dry run on production) and warns the 3 old TEST_batch_redo jobs.
- Tests: test_manual_retention.py MR1-MR18 (+MR6b, MR9b) 20 PASS (after the review fixes: retry of a cut-short removal, lock race, approve 410, inbox resolution, keep re-check); test_cleanup_tiers 22, test_disk_routine 23, test_operator_inbox 24, test_partner_expiry 19/19, test_partner_states FAILS 0, test_retention_policy ALL PASS, test_save_failed 8, test_versioned_delivery 34/34. NOT RUN: fake instance end to end.
