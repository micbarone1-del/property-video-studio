# Property Video Studio — Backlog

_Last updated: September 17, 2026 — item 15 (idealista.it/casa.it scraping) reactivated after being deprioritized July 22, 2026, back to its normal priority position (not jumped to top); item 47 (own-brand watermark) built and pushed September 28, 2026 but not yet live-verified; new item 48 scoped (CRM partner API). Content below this line otherwise reflects work through July 24-27, 2026 (see status.md for full detail) — the "Last updated" line itself had gone stale relative to the body content and is corrected here. Numbering gap between 16 and 30 is a known pre-existing inconsistency from an earlier renumbering, not yet cleaned up._

Items are ordered by priority. Each entry includes scope, decisions already made, and open questions still needing resolution.

---

## ORDINE DI PRIORITÀ (17/12) - decisione di Michele 2026-12-17 (DOC-2026-12-17b)
PRIMA la stabilità del modello base a volume, POI il resto. Nessun lavoro estetico o nuova funzionalità finché il livello 0 non è chiuso o bloccato con un motivo scritto.
Questa sezione RIMANDA alle voci esistenti (sotto, per data) e non le duplica. Stato verificato il 2026-12-17 su status.md, docs/registro.md e, dove indicato, sui file di produzione (sola lettura, costo zero).
REGOLA: il Code principale lavora dall'alto verso il basso. Se una voce del livello 0 è bloccata (ok di Michele, passo root o spesa) lo scrive e passa alla successiva del livello 0, non al livello 2.

### LIVELLO 0 - FONDAMENTA (in quest'ordine)
- **F1 Qualità delle clip alla prima generazione.** Voci: DOC-2026-12-11b punto 1; "2026-12-04 - cause dei rifacimenti" (PREV-1, PREV-2, PREV-2b, PREV-4); "2026-12-04 (sera)" (LEARN-SEL-4).
  - LUMA-ORIGINAL: FATTO (registro 228, rilascio PR 63 del 2026-12-11; l'originale Luma è salvato in luma_original/ di ogni job, visto sul job feb62738 del 2026-12-17).
  - Rilevatore di neve/puntini: IN CORSO (registro 229: tools/speck_scan.py è un esperimento NON usato dall'app; fermo in attesa di altre clip con puntini segnalate da Michele).
  - PREV-1, PREV-2, PREV-2b: NON INIZIATO (nessun blocco nel registro). Le prove sono a pagamento: serve una stima e l'ok di Michele.
  - PREV-6: spostata in F8 (vedi sotto).
  - LEARN-SEL-4: NON INIZIATO (esiste solo PVS_AUTO_ALT_PHOTO=1; la scelta di un'alternativa "non deep" non è costruita).
  - PREV-4, motivo di ogni rifacimento salvato: NON INIZIATO (registro, statistica del 2026-12-04: "il motivo del rifacimento manuale non e' salvato").
  - Collegato: criteri di rischio provvisori nella selezione, IN CORSO (registro 224-226 in produzione; campi risk/risk_score presenti su 0db60b92 del 2026-12-12; verifica scritta sul primo job vero NON fatta).
- **F2 Narrazione di riserva (T2).** Voci: DOC-2026-12-16a T2; DOC-2026-12-11b punto 4.
  - Cause: FATTO (registro 229, 2026-12-11): 15 casi, tutti tra il 2026-10-25 e il 2026-11-08, cause = regole della narrazione che rifiutano i blocchi.
  - Ricontrollo del 2026-12-17 (sola lettura, produzione): dal 2026-11-08 17 narrazioni su 17 "anchored", 0 con timeline_fallback, 0 con narration_script_fallback.
  - Il dato "1 job su 3" NON è attuale: da allora 0 su 17. Correzione: non serve finché resta 0. Da tenere sotto controllo a ogni nuovo job.
- **F3 Controlli Relinx T-RX1 e T-RX2.** Voce: "RELINX CHECKS to do (Michele 2026-12-11)".
  - FATTO su UN solo video (registro 229: 14d49346; T-RX1 risoluzione, blocchetti e nitidezza uguali alle clip entro il 2%; T-RX2 il file consegnato ha lo stesso md5 del finale).
  - ATTENZIONE: status.md 2026-12-15 dice "T-RX1, T-RX2 NOT RUN", in contrasto con il registro 229.
  - Manca: lo scaricamento HTTP con una chiave partner; il confronto con il file salvato da Relinx (non ancora ricevuto); la ripetizione sui prossimi video consegnati.
- **F4 Misure di capacità T-V1..T-V4, poi T1.** Voci: DOC-2026-12-16a T1; DOC-2026-12-11a VOLUME CAPACITY; D6 (DOC-2026-12-17a).
  - T-V1 tempi per fase: IN CORSO (registro 241: raccolta in produzione dal 2026-12-11; job con phase_log = 4 su 20 necessari per il rapporto, conteggio del 2026-12-17).
  - T-V2 limiti dei fornitori, T-V3 carico con il simulatore, T-V4 minuti dell'operatore: NON INIZIATO (status 2026-12-15: "NOT RUN").
  - T1, con i tetti proposti in D6 (stima di Opus del 2026-12-17): NON INIZIATO. Decide Michele.
- **F5 Operatività: T3 e D1.** Voci: DOC-2026-12-16a T3; DOC-2026-12-11f; DOC-2026-12-17a D1.
  - systemd: NON INIZIATO (il server gira ancora in screen; passo root).
  - Backup fuori dal disco: NON INIZIATO. Il backup verificato esiste ma è sullo STESSO disco (registro 238). Questa voce CAMBIA la decisione dell'11/12 ("niente archivio fuori dal server finché non arrivano i volumi"): va prevista prima dei volumi. Destinazione e costo da decidere: prima la stima, poi l'ok di Michele.
  - Regola di conservazione: IN CORSO. Fatti: routine del disco a livelli (registro 233, PR 67) e scadenza a 30 giorni dei video partner (registro 270). Da fare: i giorni di conservazione dei job manuali e di prova.
  - D1, rilascio mentre girano i video: NON INIZIATO. Fatto solo un pezzo: un job in attesa della pronuncia non blocca più il rilascio (PR 93, registro 274-275). Il buco della pausa che non ferma l'avvio automatico dei lavori partner è aperto.
- **F6 Controllo qualità automatico per togliere l'approvazione manuale (voce 11).** Voce: "## 11. Agent-based final video QC".
  - NON INIZIATO come approvazione automatica (status: "Human review stays until auto-QC is trusted"; l'approvazione è manuale).
  - Esistono i pezzi: controllo di ogni clip alla prima generazione e registro dei rischi delle scene (scene_risk).
- **F7 Costo per video: 720p + ingrandimento oppure 1080p.** Voci: registro 212-213; status "EFFECTIVE SETTINGS".
  - IN CORSO. In produzione oggi c'è PVS_LUMA_RESOLUTION=720p + ingrandimento Topaz (pvs-status del 2026-12-17).
  - Confronto visivo FATTO su UNA clip (registro 212: 0,30 USD Luma + 0,10 USD Topaz).
  - Manca: il costo misurato per video completo nelle due modalità e la decisione scritta del predefinito, da cui dipendono i prezzi a fasce.
- **F8 Difetti noti.** Voci: DOC-2026-12-11b punto 6; DOC-2026-12-03c; DOC-2026-12-17a D5.
  - Foto duplicata specchiata (PHOTO-MIRROR-DUP, registro 183): NON INIZIATO.
  - Regola verticale sulle modifiche manuali: FATTO per «Sostituisci foto» e per le foto nuove nei rifacimenti: rifiuto 409 prima di salvare (api_server redo_scenes_batch, "block 152", 2026-12-03). Il primo caricamento manuale decide il formato a maggioranza, per progetto. Da togliere dalla lista dell'11/12.
  - Avviso di clip mancante (due mail per lo stesso problema): NON INIZIATO (difetto minore, 2026-11-20).
  - Parole di stanza al plurale e "una delle camere": NON INIZIATO (registro, 2026-12-14: "NOT done, still open (needs his ok on the narration rules)"). Serve l'ok di Michele perché cambia le regole della narrazione (regola assoluta 5).
  - PREV-6, controllo della foto di partenza per i casi D (scena rotta o posto diverso: 5 su 78 segnalazioni, 4 in job vecchi senza categoria con foto "arancione" o campo grigio; "2026-12-04 - cause dei rifacimenti"): NON INIZIATO, solo un accenno senza requisiti. Prima di tutto va verificato, in sola lettura, se succede ancora nei job recenti; poi si decide se serve.
  - Errore "[object Object]" (D5): NON INIZIATO.
  - Salvataggio fallito di _save_job non segnalato: NON INIZIATO (backlog: "OPEN, low priority ... a release can be lost after a restart").

### LIVELLO 1 - IMPEGNI CON DATA (solo il minimo indispensabile)
- Demo per HDPhotoHub del 2027-01-06 (R1): materiale esistente, nessuna funzionalità nuova. Pagina API in inglese in BOZZA (docs/partner-api.md); narrazione in inglese rilasciata (PR 74).
- Pilota Zen, H2 e H4 con quanto già esiste: Loft Piazza Vittorio fatto in 16:9 dall'app e in 9:16 a mano, condiviso con Zen il 2026-12-17. L'opzione verticale è rilasciata (PR 92). D2 (modalità ospitalità) resta MANUALE finché il livello 0 non è chiuso.

### LIVELLO 2 - FUNZIONALITÀ (dopo il livello 0)
H5 (solo la specifica del connettore PMS), R4 conformità USA/UK, T4 multilingua, D2 modalità ospitalità nell'app, D3/D4 locali commerciali e stanze vuote, H3 esperienze, R5, T5, AGENCY-PROFILE (profilo agenzia; pronuncia e impostazioni già rilasciate con la PR 87).

### LIVELLO 3 - ESTETICA (in fondo)
Font e stili dei testi, font Argesta (licenza da verificare), musica per tipo di immobile, varianti stagionali (H6), formati 16:9 e 1:1 aggiuntivi, scena 3D della pianta (R6).

### FUORI DA QUESTO ORDINE
Il 3D (world model, W1-W4) lo segue la sessione R&D (/opt/pvs-rnd), che non usa tempo del Code principale.

---

## 1. Automated URL-scraping for photo selection — HIGH PRIORITY — IN PROGRESS

**Scope:** Given a property listing URL, automatically scrape photos instead of requiring manual upload.

**Decisions already made:**
- Priority order for photo categories: exterior → living areas → kitchen → bedrooms → bathrooms → outdoor.
- When scraped photos are insufficient for a category, surface the gap explicitly and require manual upload rather than silently degrading quality or skipping the scene.
- Source sites: start with immobiliare.it, idealista.it, casa.it — plus a "request a new site" workflow for anything else (implemented — see status.md).
- Photo categorization: prefer the site's own image captions/labels; AI vision classification (reusing existing `vision_analysis.py`) as fallback for anything unlabeled/ambiguous.
- Narration/captions: yes, auto-generate from the scraped listing description text (built — see status.md and item 6 below on its architectural separation from the manual workflow).

**Concretely remaining:**
1. Test the same engine against a real idealista.it listing, then a real casa.it listing (see item 15 — still confirmed broken, not started; deprioritized July 22, 2026, reactivated September 17, 2026).
2. Human-review the auto-generated narration/caption text for quality and pacing.
3. Phase 2 automation (currently Phase 1: auto-populates the editor, human presses "Generate Video" manually).

---

## 2. Multi-job dashboard / concurrent job queue -- MERGED into NEXT MILESTONE (below), 2026-07-27

This was a thinner, earlier entry describing the same feature scoped in more detail under NEXT MILESTONE -- Concurrency + Operator Dashboard. Consolidated to avoid two separate backlog entries drifting apart for the same feature. Its one open question (concurrency target vs. fal.ai/ElevenLabs rate limits) is now listed there.

---

## 3. Portrait/vertical format support — ✅ COMPLETED July 21, 2026

**Was:** blocked on confirming which tiers support portrait output natively, two possible approaches undecided.

**Now built and confirmed working end-to-end** (see status.md, "Portrait/landscape format support" section, for the full real-bug chain this was built in response to): exactly two canonical output formats (landscape/portrait), auto-selected by majority vote across a job's photos with a manual override, wired into every image-upload path including the URL-scraper. Real Luma camera-movement quality issue for portrait clips specifically remains — see item 37.

---

## 4. Human characters

**Open questions:**
- None of the current tiers are validated for realistic human characters. Would conceptually need a Kling-style model added as a fifth tier, but this hasn't been scoped beyond that observation.

---

## 5. Virtual furniture staging

**Scope:** Discussed only. No requirements, approach, or constraints defined yet.

---

## 6. Cost report — DEPRIORITIZED

**Scope:**
- Per-job cost report, grouped by job **and** by rework.
- Dedicated login separate from the main job-creation UI.
- Later phase: reconcile computed/estimated costs against actual invoices paid to each platform.

**Open questions:**
- Invoice reconciliation format/source not yet defined.

---

## 7. Client logo superimposition — ✅ COMPLETED July 22, 2026

**Fully built end to end.** `cost_model.py`: `set_agency_logo()`. New `POST /agencies/{id}/logo` endpoint validates the upload has an alpha channel (clear error if not) and saves it under `clients/{agency_id}/logo.png`. `assemble_property_video()` in `video_assembly.py` accepts an optional `logo_path`, composites bottom-right at full video duration, solid opacity, when present — non-fatal on failure (logs and continues without it, never breaks a delivery). `run_reassemble_only()` resolves the logo automatically from the job's existing `agency_id` (item 39) — no separate per-job field needed. UI: a logo-upload control (client select + PNG file input) added to the cost modal's existing agency-management section. Verified with a real transparent-PNG upload test (alpha detection, persistence, file-on-disk all confirmed).

**Not yet done:** no real client logo has actually been uploaded and tested through a real video generation yet — the plumbing is confirmed correct end-to-end at the code level, but the visual result (does it look right, positioned well, right size) hasn't been eyeballed on a real output video.

---

## 8. HLS preview streaming — LOW PRIORITY

**Scope:** Segment the preview video for faster playback start, without touching the downloadable file.

**Decisions already made:**
- Original assembled MP4 stays untouched for `/download`.
- Only `/clip/` preview path changes to serve HLS-packaged segments.
- One rendition is sufficient — range-streaming (already implemented) already partially addresses this.

---

## 9. YouTube auto-upload — LOW PRIORITY

**Scope:** Discussed only. No requirements defined yet.

---

## 10. Agency outreach agent — Italy, pilot phase

**Concept:** a separate agentic tool (genuinely agentic — finds targets, acts, adapts — not a fixed script) that targets Italian real estate agencies for business development: finds a real, live listing from a target agency, runs it through the automated URL-to-video pipeline (item 1) to produce a real pilot video from their own actual property, then sends the agency a personalized outreach email showcasing it.

**Scope not yet defined — open questions:**
- How are target agencies identified — a list you provide, or does the agent search/discover them itself?
- How is each agency's contact email obtained?
- **Compliance:** Italian/EU anti-spam and GDPR rules apply to unsolicited commercial email — needs real legal consideration, likely a human-approval step before any email actually goes out.
- Email content/tone, volume/pacing not decided.

**Dependency:** needs item 1 fully working first.

---

## 11. Agent-based final video QC (replace or complement Florence-2)

**Concept:** use Claude's vision reasoning to judge finished video scenes against quality criteria — holistic plausibility checks rather than Florence-2's object-detection-style approach.

**Real trade-off, not yet resolved:** Florence-2 is self-hosted, near-zero marginal cost. Every Claude-based QC check is a real, ongoing per-scene API cost.

**Priority:** not placed — framed as a future direction for full automation, not immediate. This remains the real, structural answer to hallucination detection — every prompt-level mitigation (including the July 21 human-shadow fix and the July 22 Luma movement rewrite) is probabilistic harm reduction, not detection.

---

## 12. Generation kill-switch during development/deployment — ✅ COMPLETED July 11, 2026

**Built:** persistent pause flag, admin endpoints, visible UI banner. See status.md for full detail.

---

## 13. Real-time queue/progress visibility

**Problem, confirmed real:** progress display can look static/stuck with no way to tell if a job is genuinely progressing, hung, or waiting.

**Partial progress only (July 13, 2026):** rework-specific progress messages say "Rework: ..." so a rework in progress is at least distinguishable by message content. The underlying ask — genuine stuck-vs-progressing visibility, elapsed time, granular per-scene/stage state for ANY job — is still unaddressed.

---

## 15. idealista.it / casa.it photo extraction doesn't work yet — REACTIVATED September 17, 2026

**Problem, confirmed via real testing:** both sites return 0 photos consistently (immobiliare.it works reliably).

**Likely real fix, not started:** find each site's internal image-loading API/endpoint rather than parsing the rendered page. **Deprioritized July 22, 2026, reactivated September 17, 2026** — back in the active backlog at its original priority position (part of item 1's remaining scope), explicitly not moved to top priority.

**Idea raised by Relinx (CRM partner, item 48), September 29, 2026, NOT scoped:** scraping listing sites at scale from our server risks IP bans; their suggestion is a small local tool the agency runs on its own PC, logging into its own gestionale (e.g. Getrix) via Playwright with the agency's consent, sending cleaned data to us from the agency's own IP. Real concerns before pursuing this: (1) still automated extraction — the target site's terms may forbid it even from the agency's own account; check for an official export/API first; (2) means shipping and maintaining a desktop app per agency, breaking whenever the target site's UI changes; (3) needs a clear credentials/consent story. Treat as a separate, unscoped idea — not a quick fix for this item.

---

## 30. Depth rendering R&D — REVIVED (potential structural elimination of hallucination)

**Concept:** depth-based reprojection cannot hallucinate — structurally incapable of inventing content not in the source photo. Every prompt-based mitigation (including the July 21 human-shadow fix) is probabilistic harm reduction; depth rendering would be immunity.

**2026-07-27 note: this detail existed in an earlier version of this file (July 17, 2026) and was lost during a later doc rewrite -- restored here after being recovered from an earlier session transcript, since this was exactly the kind of information loss this file exists to prevent.**

**Previous attempt:** `depth_renderer.py` -- numpy + OpenCV pixel-shift reprojection. Hit a real quality ceiling (raw pixel-shift produces occlusion holes and stretching at depth discontinuities), and Luma Ray 2 solved the immediate problem more pragmatically, so this was paused rather than abandoned.

**Motivating evidence:** propertyvideo.ai appears to be shipping this successfully, suggesting the earlier failure was an implementation ceiling rather than a fundamental one.

**Proposed modern approach, not yet built:** pair a much stronger monocular depth estimator -- specifically Depth Anything V2 or Marigold -- with proper inpainting of the disoccluded regions. A materially different technique from the original attempt, not a retry of the same one.

**2026-10-27: re-tested on the real scene-1 photo with the existing depth_renderer.py and REJECTED by Michele (not realistic enough; the earlier implementation took months). Closed unless a new reason appears.** (Previously: not started. Scope to be defined beyond the above.) Would sit alongside the existing model tiers as a hallucination-free option.

---

## 31. Claude API (agent) costs and credits not tracked anywhere — ✅ COMPLETED July 22, 2026

**Was:** the URL-scraping workflow's real, billable Claude API calls (listing extraction, photo ranking, narration, captions) were captured (`claude_usage`) and stored on the job dict, but never actually folded into the displayed cost estimate/actual — invisible in the UI cost panel.

**Now fixed.** `estimate_job_cost()`/`calculate_actual_cost()` in `cost_tracker.py` accept an optional `claude_cost_eur` parameter (0.0 default, manual jobs unaffected), folded into the total and returned as its own `claude_eur` field; `format_cost_display()` shows it as a line when present. `ui.html`'s cost panel already generically renders whatever lines the backend sends, so no frontend change was needed. Verified with a real computation confirming the total increases by exactly the added amount. See status.md for full detail.

---

## 32. Old-job cleanup false negative — investigated, diagnostic logging added (not a guessed fix)

**Original hypothesis disproven, July 22, 2026:** `_load_jobs_from_disk()` was suspected of resaving every job on every server restart, resetting the mtime the 7-day cleanup relies on — checked directly against the function's actual code and confirmed **false**, it's read-only, never calls `_save_job()`. The two originally-reported stuck jobs are gone from disk now (real-world impact was a delay, not a permanent block). Since there's no reproducible evidence left to diagnose with confidence, added targeted diagnostic logging instead of guessing at a fix: the `/diagnostics` cleanup loop now flags (via `log.warning`) any job whose `created_at` is meaningfully older than its file's mtime while that mtime is still within the safe window — the precise stale-mtime signature — without logging anything for ordinary jobs. If this recurs, there will be real evidence to work from.

---

## 33. Cost reporting UI — confirm + edit for new client/revenue entries — ✅ COMPLETED July 22, 2026

**Fully built.** `cost_model.py` adds `update_agency()`/`update_sale()` (partial-update, only touches fields explicitly passed). New `POST /agencies/{id}`/`POST /sales/{id}` endpoints. UI: adding a client or sale now asks for confirmation before submitting; agencies get an edit button (prompt-based, matching the lightweight pattern used for inline client creation); a new individual Sales list was added (previously sales were only shown aggregated per-agency, with no way to see or edit a single entry at all) with edit/delete controls. Verified with real functional tests (agency notes edit + revert, a temporary test sale created/updated/deleted cleanly).

---

## 34. Safeguard against destructive commands — ✅ ADDRESSED July 17, 2026

**Built:** absolute behavioral rule (Claude's persistent memory + should be in Project custom instructions), independent nightly backup (`backup_jobs.sh`, outside the repo, 30-day retention, immutable timestamped snapshots).

**Still open — a related but separate concern:** doesn't cover accidental *manual* deletion via the UI (scene-removal button has no confirmation prompt), or make the app's own automated 7-day cleanup non-destructive (still a hard delete, not move-to-recovery-folder).

---

## 35. Premium ~1-minute video template — ✅ COMPLETED July 24-26, 2026 (function-level tested, live scrape not yet run)

**Fully scoped and built.** Manual per-job toggle, URL-scrape only (not the manual upload form). Extended taxonomy with a "main" + expanded-instance structure per room type (not just more of the same 6 categories), outdoor placed both after the facade and at the closing, explicit three-tier fallback (expand large/outdoor rooms -> add new categories like laundry/office/garage -> reuse photos of the same space, in that strict priority order), photo quality/representativeness reusing the existing Claude-vision ranking mechanism unchanged (it already covered both dimensions). See status.md for the complete scope writeup and a real, worth-knowing behavioral note (tier 1 fully exhausts before tier 2 ever runs).

**Built:** extended `EXTRACTION_PROMPT`, `MIN/MAX_SCENES_PREMIUM` constants, `generate_narration_and_derive_scenes()` gained a `premium` parameter, new `select_photos_for_scene_count_premium()` and `build_premium_video_scenes_config()`, `create_job_from_url()` gained a `premium` parameter and `is_premium` job flag, new UI checkbox. A real duplicate-setup-code catch was found and fixed mid-build (shared `_categorize_and_rank_photos()` helper extracted, plus a genuinely dead, zero-caller legacy function deleted).

**Verified:** isolated, zero-cost function-level tests for both the premium selection algorithm (rich/sparse/too-few-photos scenarios) and the premium/standard scene-count range branching, all confirmed correct, including after the dedup refactor.

**Not yet done:** a real, live scrape of an actual listing has not been run -- explicitly deferred by the user, who judged the isolated tests sufficient for now. Worth doing before fully trusting this in production.

---

## 36. Format detection/normalization gaps in other upload paths — ✅ COMPLETED July 21, 2026

**Was:** the landscape/portrait crop-normalization built for the main manual upload path (`create_job`) didn't cover `add_scene`, `resync_draft`, `redo_scenes_batch`'s new-image handling, or `create_job_from_url` (the URL-scraper).

**Now fixed, all five paths covered.** `add_scene`/`redo_scenes_batch` inherit the job's already-decided format (correct — the job's canvas is already locked in); `resync_draft` re-decides via majority vote each time (correct — still pre-generation); `create_job_from_url` now normalizes right after the scraper downloads and places images, before vision analysis runs. See status.md for full detail.

---

## 37. Luma/Veo camera movement — wobbly/exaggerated — FULLY RESOLVED July 27, 2026 (both general and portrait-specific)

**Reported July 21, 2026.** Two related but distinct issues:

1. **General wobble/stepping — ✅ FIXED July 22, 2026.** Root-caused by direct comparison against Veo's already-working `_VEO_MOVEMENT_TOKENS`: Luma's prompts lacked explicit "3D dolly" terminology and foreground/background parallax framing, and had no degree limits at all. All 11 `_LUMA_MOVEMENT_TOKENS` entries rewritten with both, plus a direct negative instruction against the reported artifact ("no stepping or bobbing"). Same caveat as every Luma prompt constraint: a well-reasoned, evidence-based probabilistic improvement, not a guarantee — a real generation test to confirm it's actually smoother has not yet been run by the user.
2. **Portrait-specific — still open.** Root cause understood (see status.md): a 9:16 frame has roughly a third the horizontal field of view of 16:9 for the same shot, so identical movement settings consume proportionally more of the real photographed content before the model has to invent what's beyond the edge. Luma's prompt system still has no way to apply a portrait-specific reduction the way Veo's explicit degree values would allow. Not addressed by the July 22 rewrite — needs its own dedicated pass with empirical tuning against real photos.

**RESOLVED July 27, 2026.** Explicit product decisions ruled out both a flat 2D pan/zoom (not realistic enough for a property walkthrough) and a simple degree-value reduction (unreliable, since movement descriptions are language, not deterministic camera parameters). Fix: confirmed-problematic lateral/turning movements (walk_in_gentle, walk_in_turn_left, walk_in_turn_right, stand_look_around — the 90-degree look-around option, confirmed never used) remapped to walk_in_explore for portrait output, plus an explicit anti-drift prompt constraint layered on top for both Luma and Veo. Composes correctly with the existing small-room remap. Verified via isolated function-level tests (all 4 movements correctly remap, landscape output unchanged, Veo confirmed alongside Luma, small+portrait cascades correctly).

**Confirmed via a real generation test, July 27, 2026** — user ran an actual portrait job with the confirmed-problematic movement; the video went straight (forward dolly) instead of attempting the rotation, exactly as designed.

**Harmonization follow-up, same day, per explicit request to review all prompts across all formats for hallucination risk — three further real findings:**
1. stand_look_around confirmed broken in ANY orientation, not just portrait (direct user feedback after the live test above) — now unconditionally remapped to walk_in_explore regardless of format, and removed from the UI dropdown entirely as a now-redundant duplicate option.
2. step_out_onto had the largest degree values of any movement (Luma 40°, Veo 60°) and was never addressed by the original portrait fix. Added to the portrait remap list (mapped to walk_toward, exterior-appropriate, not walk_in_explore), and harmonized down to 30° for landscape use in both models — Veo's own 60° directly contradicted _VEO_RULES' global "maximum 30 degrees in any direction," a real self-contradiction sent to the model in every single prompt regardless of movement chosen.
3. approach_reveal behaved differently per model for the identical button — Luma described it as forward/toward-the-space, Veo described it as lateral. Aligned Veo to match Luma's safer, forward description, consistent with its role as the small-room fallback movement (used by _SMALL_ROOM_REMAPS).

UI labels updated to match all of the above.

---

## 38. Architecture consolidation — ✅ ALL 6 ITEMS COMPLETE July 22, 2026

**Context:** a full architecture assessment (delivered as `architecture_assessment.md`, July 21, 2026) found this codebase has real, recurring duplication along two fault lines — manual vs. URL-scraper workflows, and legacy vs. new rework model — after three separate bugs this week were each caused by exactly this pattern (buffer constant, cost calculation, redo-button routing).

1. `/approve`'s QC-rejection redo path migrated off the legacy `run_rework()` onto the batch redo mechanism. ✅
2. `listing_scraper.py`'s own lead/trail buffer checked against the new WhatsApp-trim-fix values — confirmed already safe, no fix needed. ✅
3. Format-detection/normalization wired into `create_job_from_url()` (see item 36). ✅
4. `run_assembly()` and `run_reassemble_only()` (near-duplicate "assemble the video" implementations) fully consolidated into one function, `run_assembly()` deleted, confirmed via a real end-to-end generation test. ✅
5. **Two UI-orphaned legacy paths deleted entirely, July 22, 2026** — `POST /jobs/{id}/scenes/{scene_id}/redo` and `POST /jobs/{id}/rework` (+ `run_rework()`), both confirmed zero remaining callers in `ui.html` before removal. `run_redo_scene()` the function kept (`add_scene()` depends on it). ✅ (see item 40)
6. **`listing_scraper.py`'s narration padding was a genuinely different mechanism, not just a duplicated constant — fixed July 22, 2026.** This was actually causing a real, invisible double-padding bug on every scraped job (silence baked into the audio file, THEN separate blank-video padding added at assembly, which had no way to know the audio was already padded). Now the scraper's buffer constants alias `narration.py`'s shared values, and it stores bare unpadded audio like manual jobs do. The scene-COUNT-derivation logic itself (the 5-7 scene band, correction passes) remains genuinely separate since manual jobs don't need it — a smaller, still-real future unification, not urgent. ✅

**This item is now fully closed** — see status.md's July 21-22 sections for complete detail on all six.

---

## 39. Library reorganization — ✅ FULLY BUILT July 22, 2026 — Client → Property → Job

**Requested July 21, 2026, built July 22, 2026.** Full hierarchy (not just client → job): a property can have multiple independent jobs over time (an original video plus a later, separate reshoot — not just in-place reworks, which don't create a new job entry at all). Client assignable at job creation, still editable after. Space reserved for the future client-logo-overlay feature (item 7).

**Built:**
- **Data model (`cost_model.py`), single shared source of truth with cost reporting, not a separate library-only concept:** new `Property` entity (`properties.json`) — `list_properties()`, `create_property()` (idempotent per name+agency), `get_property()`, `update_property_agency()`. `create_agency()` now reserves a `logo_path` field (item 7, not built yet). New `property_report()` mirroring the existing `agency_report()` pattern — real cost rollup per property, the concrete "cost + library connected" link the user asked for.
- **Job creation (`api_server.py`), both paths:** `create_job()`/`create_job_from_url()` accept an optional `agency_id` and link every job to a Property record, reusing the existing `property_name` field rather than adding a redundant one. `POST /jobs/{id}/commercial` also accepts `property_name` to reassign post-creation. New endpoints: `GET`/`POST /properties`, `GET /reports/properties`. `GET /jobs/` now includes `agency_id`/`property_id` (previously omitted entirely).
- **Frontend (`ui.html`):** both job-creation forms (manual + URL-scrape) gained a "Cliente" dropdown, sharing one fetch function (`populateAgencyDropdowns()`) with the existing cost-modal agency logic — no duplication. `loadLibrary()` fully rewritten as a collapsible Client → Property → Job tree, replacing the stale `_rw`-suffix grouping. Legacy jobs with no `property_id` correctly land in "Nessun cliente → Senza proprietà" rather than erroring or being hidden.

**Real next steps, not yet done:**
- All 11 pre-existing jobs predate this feature and currently show under "Nessun cliente → Senza proprietà" — expected, not a bug, but worth a manual pass to backfill real client/property assignments if that history matters for reporting.
- A real end-to-end click-through by the user (create a job with a client selected, confirm correct grouping in the library) has not yet been performed — recommended before considering this fully closed in practice, not just in code.
- Item 7 (client logo overlay) can now be built on the reserved `logo_path` field with no further data-model work.

---

## 40. Retire remaining dead legacy redo/rework code — ✅ COMPLETED July 22, 2026

**Was item 38 point 5.** `POST /jobs/{id}/scenes/{scene_id}/redo` endpoint (function `run_redo_scene` stays, `add_scene` depends on it) and `POST /jobs/{id}/rework` + `run_rework()` both deleted entirely, confirmed zero remaining callers in `ui.html` before removal, verified via syntax check, AST-level search, live route-registration check, and a real server restart.

---

## 41. Maintenance credit-check retry logic — low priority

**Context, July 21, 2026:** a maintenance alert reported "Claude API: FAILING" despite a confirmed-healthy account ($18 balance, and the exact same check passed cleanly when re-run moments later). The check (`credit_monitor.py`'s `get_anthropic_status()`) makes a real API call with no retry — a single transient network/API blip at the exact check interval produces a false alert indistinguishable from a real problem.

**Proposed, not built:** retry once before declaring failure. Low priority — this specific instance is confirmed resolved with no code change; only worth doing if false alerts become a recurring nuisance.

---

## NEXT MILESTONE — Concurrency + Operator Dashboard

**COST REPORTING IS DONE (July 12, 2026).** Built, tested, deployed, live in the UI — see status.md for full detail. **Cost model itself was significantly corrected July 21, 2026** (real per-second, resolution-aware Luma/Veo pricing, replacing a flat rate that undercharged Luma by ~4x), and now also includes real Claude API cost (July 22, 2026) — see status.md.

**NEXT: Concurrency + operator dashboard.** Goal: minimise time the operator spends at the PC; they intervene only when needed.

1. **Job queue with configurable concurrency ceiling.** The 5-jobs/hour rate limit in api_server.py is OURS (self-imposed), not a fal.ai limit. Real constraints are fal.ai account concurrency and cost. **Open question, merged from item 2 (2026-07-27):** the actual concurrency target has not been checked against fal.ai/ElevenLabs real rate limits -- needs that check before final scoping.

2. **Dashboard as an INBOX** — show ONLY what needs the operator: (a) awaiting setup review before any money is spent, (b) QC flagged/rejected, (c) failed. Everything else runs unattended.

3. **Executor profile** (for hiring): junior/VA-level QC reviewer. Visual judgment, Italian, real estate literacy. NOT technical. Per-video review fee, not salary.

**STILL OPEN — MAXIMUM PRIORITY:** QC does not reliably catch hallucinations. Agent-based QC (item 11) is the real answer; every prompt-level mitigation built so far is harm reduction, not detection.

## 42. Per-scene audio lead/trail buffer -- ✅ COMPLETED AND CONFIRMED July 23-24, 2026

**Reported.** Per-scene voiceover audio started with zero lead-in silence, cutting the first fraction of a second of speech when a video was forwarded through a messaging app.

**Fixed, in two passes:** first added `SCENE_AUDIO_LEAD_SECS`/`SCENE_AUDIO_TRAIL_SECS` (0.5s each) in `video_assembly.py`, then discovered and fixed a much deeper root cause -- moviepy's `.with_audio()` silently ignores an audio clip's `.with_start()` offset unless wrapped in `CompositeAudioClip`, which meant this buffer (and the separate continuous-narration one) was being computed correctly but never actually reaching the rendered file. See item 45 and status.md for the full root-cause writeup.

**Confirmed working in the real world, July 24, 2026:** user confirmed the buffer holds even after the video is sent via email and forwarded through WhatsApp -- the original real-world symptom this item started from.

---

## 43. Audio-only rework -- ✅ COMPLETED AND USED July 23-24, 2026

**Requested**, directly motivated by wanting to test item 42's buffer without paying for video regeneration.

**Built:** `run_redo_audio_only()` in `api_server.py`, new `POST /jobs/{id}/scenes/redo-audio-only` endpoint, new "Rigenera solo audio" UI button. See status.md for full detail.

**Confirmed working:** this real capability is what let item 42's buffer be re-tested and root-caused at zero additional Luma/Veo cost on a real job.

---

## 45. Real root-cause bug: moviepy .with_audio() ignores .with_start() without CompositeAudioClip -- ✅ FIXED July 24, 2026

**Discovered while investigating item 42's real-world report.** Confirmed via an isolated moviepy test: a shifted audio clip attached directly to a video via `.with_audio()` completely ignores its own `.with_start(t)` offset, playing from t=0 regardless. Wrapping the SAME clip in `CompositeAudioClip([clip])`, even alone, correctly respects the offset.

**Real impact:** this silently broke BOTH of this session's lead/trail buffer fixes -- `_overlay_narration_audio()` in `api_server.py` (the continuous-narration track) computed and logged the correct values every time but never applied them, and `video_assembly.py`'s per-scene audio positioning had the identical bug specifically for any job with only one audio-carrying scene (the single most common case), via a `CompositeAudioClip(positioned) if len(positioned) > 1 else positioned[0]` shortcut that bypassed the composite wrapper.

**Fixed** in both locations by always wrapping in `CompositeAudioClip`, regardless of clip count. Verified directly on the real problem job via real audio-volume measurements at 0.1s intervals, and later confirmed by the user in the real world (sent via email, forwarded through WhatsApp, buffer intact).

---

## 46. Real cost-tracking gap: narration regeneration never recorded its own cost -- ✅ FIXED July 24, 2026

**Reported:** "still missing TTS cost estimation when I run a rework."

**Confirmed:** `/jobs/{id}/narration` makes a real, billable ElevenLabs TTS call every time it runs, but never recorded that cost anywhere in `cost_actual`.

**Fixed:** reuses the existing `calculate_rework_cost()`/`format_cost_display()` pattern (same one used for scene reworks and item 43's audio-only rework) rather than a new, parallel calculation. Verified the cost math in isolation without triggering a real, billable call.

---

## 44. Investment ledger single-entry management -- ✅ COMPLETED July 23, 2026

**Requested** (track this Claude Pro subscription, €21.96/month, as part of overall investment tracking). **Found:** the investment ledger (`cost_model.py`'s `investment.json`, driving the "Investimento (fisso)" figure) had no way to add a single entry -- only a full-ledger replace, apparently meant for an XLS re-upload workflow that was never built.

**Built:** `add_investment_entry()`/`delete_investment_entry()`, new `GET`/`POST /investment`, `DELETE /investment/{index}` endpoints, a new Investment section in the cost modal. The real Claude Pro entry was added -- its note flags that a new entry is needed each billing cycle to stay current, since there's no automatic recurring-cost mechanism. See status.md for full detail.

## 47. Own-brand "Property Video Studio" watermark on every video — NEW, scoped September 17, 2026

**Requested September 17, 2026.** A permanent brand watermark burned into every generated video, unconditionally — distinct from item 7's client logo, which is optional and per-agency. This is Property Video Studio's own mark, meant to appear regardless of which client the job is for.

**Decisions made (explicit product choices, not assumed):**
- **Position: bottom-left corner** — deliberately the opposite corner from item 7's client logo (bottom-right), so both can be shown at once without overlapping.
- **Asset:** the first file provided was a JPEG with a solid white background — unusable as-is, since JPEG carries no alpha channel and would composite as a white rectangular block rather than a clean overlay. User will supply a proper transparent PNG instead.

**Status, September 28, 2026 — BUILT and pushed, NOT yet live-verified.** Transparent PNG received (first two supplied files had no alpha; the gray-background PNG was keyed out and downscaled to 420px, palette PNG, ~7KB) and stored at `assets/pvs_watermark.png`. `assemble_property_video()` in `video_assembly.py` now composites it as a second, unconditional, non-fatal layer after item 7's client-logo layer: bottom-left, full duration, **fixed 210px width and 40px margin** (not a percentage of frame width — a percentage looked too big on landscape and too small on portrait in side-by-side previews; fixed pixels approved on both). Commit 08906d6, merged and pushed to main. Py-compile OK on the server. **The service has NOT been restarted and no real video has been produced with it yet** — the test (assemble from real archived clips in landscape AND portrait, view a frame, confirm no overlap with a client logo) is still to do. Also committed by mistake: `video_assembly.py.bak_pre_watermark` (harmless local backup, should be removed from the repo).

**Update September 28, 2026:** the watermark stays on all CRM-partner videos (item 48) — these are free videos and the watermark is the advertising. If a paid, watermark-free tier is ever offered it will need a per-partner/per-agency flag; not built, since the watermark is currently unconditional by design.

---

## 48. CRM partner API — video production from Relinx's CRM data — NEW, scoped September 28, 2026, confirmed September 29, 2026

**Context:** the partner is **Relinx**, a real-estate CRM (holds photos, features and descriptions per property). Their customers (agencies) would get property videos produced from Relinx data. Free videos with our watermark (item 47) which get advertised via posting on major platforms. Technical contact on their side: Michele (same first name as us — do not confuse the two in notes). Nothing built yet; no contract, no legal review yet.

**Design principle (architecture discipline, item 38):** the API must be a thin adapter over the SAME job-creation path the manual and URL-scraper flows already use (`create_job()` / `start_generation_for_draft()` in api_server.py, and the same `assemble_property_video()`), NOT a third pipeline. Search for existing equivalents before adding anything.

**Decisions made September 28, 2026:**
- **Human review stays** until auto-QC is trusted (item 11). The partner sees a pending/WIP state until an operator approves. No auto-release for now.
- **Watermark stays** on all partner videos (see item 47 update).
- **Limits and dashboard:** proposed parameters below; they are to be folded into the dashboard design principles (NEXT MILESTONE).
- **Resolved September 29, 2026: on-demand only** (agent clicks a button per listing), not automatic for every listing — confirmed with Relinx.

**Confirmed with Relinx, September 29, 2026 (their answers to our questions):**
1. **Volumes:** 2 videos/day per agency is acceptable to them — but only 1 agency runs at pilot start (see point 6), so this is a generous ceiling relative to real pilot traffic, not a tight constraint.
2. **Photo hosting:** direct public URLs, no authentication — we read them as given in the request package. SSRF protections below still apply since these are still partner-supplied URLs.
3. **Their integration pattern (already in production on their side, same as their Google Calendar push-notification pattern):** they POST a package to our endpoint, we reply immediately with id+status, and separately we call back to one of THEIR endpoints when the video is ready. This matches our design below (POST /v1/videos → 202, then webhook to callback_url) — no redesign needed.
4. **Where it appears / approval:** shows in the property record with what Relinx calls "the 4 states" (referencing a box in their own message we have not seen the content of — **open, see below**). Alert fires when the video arrives; sharing requires an explicit click from the agent/admin (matches our "no auto-release" decision).
5. **Rights/privacy — CONFIRMED REAL GAP, not hypothetical:** Relinx's current agency agreements do NOT cover using photos for third-party video generation or social publication. A dedicated agency-side consent addendum plus a data-processing agreement between us and Relinx are both required before launch. This is a go/no-go blocker for the pilot, not a nice-to-have — needs a lawyer, not something to resolve in chat.
   - **September 30, 2026, Relinx's follow-up:** they state each agency already has a "liberatoria" covering data that is currently public (i.e. already on a listing site), and frame the missing inter-company DPA as minor "since it's data already on the web." **Not accepted at face value** — an existing release for publishing a photo on a portal is a different use than a third party processing it to generate a new derivative video and publishing that on social platforms; we pushed back on this in writing (September 30) and asked them to have their lawyer confirm rather than assume. Still open, still a blocker. **September 30, 2026: deliberately set aside for now** (not resolved, not waived) so technical work can continue — Relinx repeated their "normal release covers it" position once more; this must be closed before real agency data goes live, whenever the two sides pick it back up.
   - **Resolved September 30, 2026:** Relinx never provided their own literal "4 states" list after three requests — instead confirmed OUR proposed 5 states as-is: `queued`, `processing`, `in_review`, `completed`, `failed`. This is now the agreed partner-facing status vocabulary, not a mapping onto something of theirs.
   - Relinx suggested moving quick exchanges to WhatsApp; agreed for speed, but contract and workflow specifics are being kept in writing (email) deliberately.
6. **Target agencies:** 1 agency for the pilot, extending to 3 more afterward based on results (4 total eventually). The global multi-agency cap for that later stage is intentionally NOT set yet (see Proposed limits below).
7. **Getrix is irrelevant to this integration** — dropped. Data comes from Relinx's own CRM, already the single source of truth on the agency side. (The Playwright/local-tool idea Relinx separately floated is a possible future approach for OTHER, non-CRM-integrated agencies — see the note added to items 1/15, not part of this item.)

**Open, not yet answered:** the exact 4 states Relinx's own box refers to (need the literal list/names before finalizing our 5-state model above — a status-vocabulary mismatch would break the integration silently).

**Proposed API (v1, sketch, not final):** Bearer API key per partner, mapped to agencies, hashed at rest, versioned URLs.
- `POST /v1/videos` → 202 `{id, status}`; `Idempotency-Key` header required (no double charges on retry).
- `GET /v1/videos/{id}` → status, progress, signed expiring `video_url` when completed. `GET /v1/videos?external_ref=` looks up by the CRM's own listing ID.
- `DELETE /v1/videos/{id}` (GDPR erasure) — must go through the app's soft-delete/recovery mechanism, never a raw delete under jobs/.
- `PUT /v1/agencies/{external_id}` — name, logo URL (item 7 rules: PNG with alpha), default voice, language.
- Webhooks to partner `callback_url`, HMAC-signed: `video.in_review`, `video.completed`, `video.failed`.
- Create body: `external_ref`, `agency_id`, `property {name, description, features[], language}`, `photos[{url, room_type, order}]`, `options {format landscape|portrait, voice_id, template standard|premium}`, `callback_url`.
- Photos are fetched server-side from partner URLs → SSRF protection (per-partner domain allowlist, image type/size checks, photo-count cap, timeouts).
- **Partner-visible statuses:** `queued`, `processing`, `in_review` (human review pending, shown to the partner as pending/WIP), `completed`, `failed`. Internal states (QC flagged, rework, etc.) are never exposed. A rejected video is either reworked (stays `in_review`/`processing`) or ends as `failed` with a generic reason.

**Finalized pilot limits, September 29, 2026 (supersedes the earlier draft numbers, which assumed multiple agencies from day one):**
- Per agency, daily: **2 videos** (confirmed acceptable by Relinx).
- Per agency, monthly: **40 videos** — deliberately below the 60 a daily max would allow, so even sustained daily maxing forces a checkpoint before month-end.
- Total during pilot: same as per-agency, since only 1 agency is active at pilot start (point 6). The global cap for the later 4-agency stage is an open decision, NOT simply 4x — depends on how the pilot goes and on our own infra capacity, to be revisited then.
- Concurrency: max 2 partner jobs generating at once — a technical safety cap (no real queue exists yet), not a business one; real volume won't stress this.
- Rework: 1 free regeneration per video (reworks cost real money).
- Input: 5 to 15 photos per video; JPEG/PNG/WebP; min 1024px on the long edge; max 15MB each.
- API burst limit: 5 requests/minute (generous headroom at this volume; just guards the server).
- Review SLA: operator review target within 1 business day; alert when the oldest `in_review` item exceeds 24h.
- Retention: source photos deleted 30 days after completion; finished video kept 90 days; download links signed and expiring (7 days, re-issuable).
- Still not validated: real cost per video from cost_model, and fal.ai/ElevenLabs real concurrency limits — that check is still open, see NEXT MILESTONE.

**Dashboard design principles (feed into NEXT MILESTONE):**
1. The operator inbox shows only what needs a human: awaiting review, QC flagged, failed. Everything else is silent.
2. Every item shows its source (manual, scraper, partner name) and its age; oldest-pending is the headline number.
3. Per-partner panel: quota used vs limit (day/month), concurrency in use, spend vs ceiling, rework count.
4. Global panel: queue depth, jobs generating vs the ceiling, spend burn vs the global ceiling.
5. Limits are configuration, editable per partner without a deploy; hitting a limit returns a clear 429 with `Retry-After`, never a silent drop.
6. One shared queue for all sources — no separate path for API jobs.

**Draft terms to raise with the CRM partner (NOT legal advice — needs review by an Italian lawyer before anything is signed):**
- Roles: CRM/agency is the data controller, we are the processor; a data-processing agreement is required. Our sub-processors (fal.ai, ElevenLabs, Anthropic) must be listed, and data may leave the EU, so transfer safeguards (e.g. standard contractual clauses) need checking.
- Photo rights: the partner warrants that the agency has the right to use the photos, to have videos generated from them, and to have them published; people visible in photos are a risk.
- Publication: because we advertise by posting the videos on major platforms, we need an explicit, separate right to publish them with agency consent — this is the point most likely to be contested.
- Accuracy: videos are AI-generated approximations of the property. The agency must review and approve before publishing; we do not warrant that a video is free of hallucinated features. Misleading-advertising rules apply to the agency.
- AI-generated content: check transparency/labelling obligations for synthetic video (EU AI Act). The "generated with Property Video Studio" watermark may help but must be verified with counsel.
- Pilot terms: no uptime SLA, liability cap, deletion of all data on termination, either side can end the pilot at any time.

**Prerequisites / dependencies:** item 47 verified live; the concurrency queue + operator dashboard (NEXT MILESTONE); item 39 (client/property/job library) is the natural home for agency and property records; item 11 (agent QC) is what eventually allows dropping the human review gate. Structured CRM data removes the need for scraping listing sites for these customers, which lowers the urgency of item 15 for this channel.

**Still open:** the exact 4-states list Relinx's box refers to (see above); the rights/DPA addendum (above — blocking) -- a first working draft now exists (Claude Doc, built October 6, 2026, covering roles/DPA, sub-processor transfers, publication rights, AI-content liability, retention; explicitly NOT legal-reviewed and not yet sent to Relinx); who pays if this becomes paid; whether partner agencies see the operator review step at all. The full real pipeline (API receive -> narration -> photo resolution -> vision analysis -> draft) was verified end-to-end for the first time October 7, 2026 using real listing data (Albano Laziale / GIAL) -- surfaced the real bugs listed in status.md's October 7 section (vision misclassification, QC-panel-on-reopen, narration/scene sync) that a live partner integration will hit for real. Resolved and removed from this list: on-demand vs automatic (on-demand), photo hosting (public URLs), volumes (2/day/agency), target agencies (1, then 3 more), Getrix (irrelevant).

**Implementation status, September 30 – October 1, 2026 — core pipeline BUILT and verified end-to-end over real HTTPS; two real pieces still missing before Relinx can actually be connected (see below).**

Built, committed, and tested:
- `partner_api.py` — partner key mechanism (SHA-256 hash at rest, never stores plaintext), separate from `UI_ACCESS_KEY`. `get_current_partner` FastAPI dependency added to `api_server.py`.
- Real bug found and fixed (also benefits item 1/URL-scraping): `classify_uncategorized_photo()`'s Florence-2 fallback was silently broken — it only asked Florence-2 about room *size*, never room *type*, so kitchen/living/bathroom photos always fell through to "uncategorized" (only "bedroom"/"exterior" matched by word-overlap coincidence). Replaced with a direct Claude vision call, same pattern as `rank_photos_by_quality()`. Deliberately limited to the 6 `PRIORITY_ORDER` categories, not the 9 `EXTRACTION_PROMPT` allows, to avoid a value silently vanishing in `_categorize_and_rank_photos()`.
- `_apply_vision_analysis_to_scenes()` extracted from inline code in `create_job_from_url()` into a shared function — both the URL-scraper path and the new Relinx endpoint call the same implementation for camera-movement analysis, per architecture discipline (item 38).
- `POST /v1/videos` — the actual Relinx-facing endpoint. Thin adapter: agency lookup/creation, narration, photo selection (explicit category or Claude-vision fallback), download, captions, scene building, vision analysis — all reusing `create_job_from_url()`'s existing building blocks, no parallel pipeline. Job always stops in internal `"draft"` status (human review before generation, per Michele's explicit decision); external response is `{"id": ..., "status": "in_review"}`. Status mapping (internal → external, to be reused by the future `GET /v1/videos/{id}` and the webhook): `draft`/`awaiting_approval` → `in_review`; `queued`/`running` → `processing`; `done` → `completed`; `failed` → `failed`.
- Two real bugs found only at live-test time (neither caught by `py_compile`, both fixed same session): (1) `Depends` used in the new endpoint's signature but never imported from fastapi — crashed the whole server on startup (`NameError`), caught immediately since the server wouldn't boot, zero live-traffic impact; (2) the global `UI_ACCESS_KEY` middleware (meant for the admin UI) was intercepting `/v1/*` before it reached partner-key auth — fixed by excluding `/v1/*` from that middleware (it still has its own, separate auth via `get_current_partner`, so this is not a security regression).
- End-to-end tested successfully, twice: once against `localhost:8000` directly, once against the real public HTTPS domain — both explicit photo category and the Claude-vision auto-classification fallback confirmed working on real photos.
- Domain: `propertyvideostudioai.com` registered on Hostinger (same account as the server — no transfer needed). `api.propertyvideostudioai.com` A record → `187.77.196.94`.
- `nginx` and `certbot` installed (none existed before — first time this project has needed a reverse proxy). Reverse proxy on port 80 → `127.0.0.1:8000`. Real HTTPS certificate obtained via Let's Encrypt (expires 2026-12-30, auto-renewal already scheduled via `certbot.timer`). HTTP → HTTPS redirect enforced.
- Hostinger VPS firewall (separate from the OS firewall, which has no rules at all — confirmed via `iptables`/no `ufw` installed): default-drops all incoming traffic. Added Accept/TCP rules for ports 80 and 443 (22 and 8000 were already present). Must remember this firewall for any future port this app needs to expose publicly.

**Update, October 1, 2026 (afternoon) -- all remaining pieces built AND verified end-to-end. The API is functionally complete.**

Built, committed, and tested this session:
- **Completion/failure webhook** (`_send_partner_webhook`), hooked into the shared `run_reassemble_only()` convergence point. Verified for BOTH events (`completed` and `failed`) against a real webhook.site receiver -- HTTP 200, correct payload shape. Verified a dead `callback_url` fails safely (caught, logged as a warning, never breaks the job).
- **New-job alert email.** First attempt silently failed (reused `communication.py`'s `send_custom_email()`, which needs `EMAIL_USER`/`EMAIL_PASS` -- never configured in `.env`). Fixed by switching to `maintenance_scheduler.send_maintenance_alert()`, which uses the actually-configured `EMAIL_FROM`/`EMAIL_PASSWORD` and the existing recipient list, with no cooldown baked into the function itself. Verified: a real email arrived with correct property/external_ref/job_id details.
- **`GET /v1/videos/{id}` and `GET /v1/videos?external_ref=`**, plus a shared `_map_internal_status_to_partner_status()` (now also used by the creation response, replacing a hardcoded literal). Caught and fixed a real bug from my own patch here: the status-lookup and download endpoint decorators had been accidentally swapped (status lookup was serving the raw video file, download was returning JSON) -- found only because I tested the actual response instead of trusting a clean compile.
- **Partner-authenticated download**, `GET /v1/videos/{id}/download` -- verified serving a real 13MB file with the correct partner key.
- **A real nginx incident, self-inflicted and fixed same session:** extending the proxy timeout (needed because job creation's multiple sequential Claude calls exceeded nginx's default 60s) was done by overwriting the entire config file, which deleted certbot's SSL block without noticing -- HTTPS was silently down (port 443 refused connections) until caught by testing the public endpoint again, not assumed fine from the earlier "it compiled" success. Rebuilt the config with both the SSL block and the extended timeouts together; verified via a full `curl -v` showing the real 301 redirect and a working HTTPS response.
- **Agency rate limit**, 2 videos/agency/rolling-24h as agreed with Relinx -- precise `Retry-After` header (not a flat guess), counts only successfully-created `source=relinx` jobs (a 422 for too-few-photos doesn't consume quota). Verified: 429 on an agency already over its limit from earlier testing, 200 on a brand-new agency.
- **Partner-keyed agency lookup**, found necessary during rate-limit testing: `create_agency()`'s name-only matching (correct for a human operator typing a name) risks silently merging two real, different agencies that happen to share a name -- a real problem once Relinx's own multiple client agencies are in play. Added `agency_external_id` to the request schema plus `cost_model.create_agency_for_partner()`/`find_agency_by_partner_ref()`, keyed on `(partner_id, external_id)` instead of name; falls back to today's name-only behavior if Relinx doesn't send one. Verified: same external_id with an updated name correctly merges and renames; the SAME name with a different external_id correctly creates a separate agency (the exact collision this exists to prevent).
- **QC-redo path**, confirmed with a real rework (no code change needed -- this was pure verification): a job that went through `/approve` with `redo_scenes` (not `approved_scenes`) still converges on the same shared completion point, and both the webhook and the alert email fired correctly afterward.
- **Partner isolation**, verified with a second real test partner: partner B gets a 403 ("This job does not belong to your account") both for status lookup and for download on partner A's job. An invalid key and a missing key both correctly return 401 over real HTTPS.

**Not yet done -- small, no longer blocking, worth doing before real traffic:**
1. **Real Relinx partner key generated October 1, 2026** (partner_id `pt_54820049`) and handed to Relinx. The earlier test key (`pt_08d67c8d`) has been deactivated.
2. `.bak_pre_*` files have accumulated on the server (10+ from this session alone) -- harmless (untracked, not in git) but worth an `rm` now that the integration is stable.
3. `WEBHOOK_SIGNING_SECRET` is still unset -- webhooks send unsigned. Fine until Relinx confirms how they'll verify a signature.
4. The known `cost_actual` bug (see its own note elsewhere in this doc) affects any job -- Relinx's included -- that goes through QC-approve-without-redo. Deliberately deferred, not a blocker for launch.

**October 2-3, 2026 session -- first real Relinx job tested end-to-end live, three real production bugs found and fixed, plus a new universal release gate:**

- **URGENT, async timeout fix:** `/v1/videos` used to do all the slow work (narration, photo download, captions, vision QC) synchronously inside the request. Confirmed live: Relinx's real client timed out around ~30s and retried 4 times (nginx logged 499s) while our pipeline kept running in the background and actually succeeded each time -- creating 4 duplicate jobs for the same external_ref (job `cc2aead8` plus 3 duplicates, the 3 relabeled `source=relinx_duplicate_retry_2026-10-02` so they don't consume the rate-limit quota, not deleted). Fixed: `/v1/videos` now does only the fast synchronous checks (agency, rate limit, **new idempotency check** -- returns the existing job for a repeat `external_ref` instead of creating a duplicate) and returns immediately with `status=queued`; the slow work moved to a background task (`_build_relinx_job_in_background`).
- **Latent bug found while fixing the above:** `_map_internal_status_to_partner_status()` never actually had `"done"` in its mapping table -- a genuinely finished job fell through to the `"processing"` default. Relinx would have seen a completed video reported as still processing. Fixed, and tied to the new release gate below (a job's external status is `"completed"` only once released).
- **New universal release gate (explicit operator request, not Relinx-specific):** `POST /jobs/{id}/release` -- for ANY job, not just Relinx's. The partner "completed" webhook no longer fires automatically the instant assembly finishes; the operator now reviews the finished video first and explicitly releases it. No UI button built yet for this -- currently triggered via a direct API call on the server. **Open backlog item: build the UI button.**
- **Backend-only bug, not yet fixed:** generating narration (`🎙 Genera voiceover`) on a job reopened from the library can incorrectly try `/draft/resync` and fail with "Job is no longer in draft status" -- `currentJobStatus` (browser-memory) can go stale. Fixed in `ui.html`'s `generateNarration()` by re-checking status fresh from the server before deciding, mirroring the same safety-guard pattern the main "Genera video" button already used. Confirmed this does NOT lose data when it fires -- the narration text itself still saves correctly even when this specific resync sub-step errors.
- **Separate, confirmed-real, NOT yet fixed:** marking a scene for rework (`↺ Rifai questa scena`) only stages it (`sceneUserData[i].rework_open = true`) -- the actual submit happens via the main "Genera video" button, which correctly checks for open rework panels before any narration-reassembly shortcut (confirmed by reading the live code -- no bug there). The real open question is why a real attempt to redo scene 4 together with a narration update didn't visibly reflect scene 4's regeneration -- not fully root-caused this session, revisit with a clean reproduction.
- **Three real, general (not Relinx-specific) video_assembly.py bugs found and fixed, affecting every job that uses the "fade" transition with the PVS watermark (backlog item 47) and/or a client logo (item 7) -- see status.md for the full architecture writeup:**
  1. PVS watermark PNG was palette-mode with a tRNS chunk MoviePy's ImageClip doesn't read as real alpha -- composited as a fully opaque black box. Fixed: asset regenerated as true RGBA, and the loading code hardened to always force `.convert("RGBA")` via PIL regardless of source file mode.
  2. The "fade" transition's manual `with_start()` + `CompositeVideoClip([bg]+result)` approach showed a real ~0.5s solid-black gap at every transition once 3+ real clips were involved (confirmed via frame-by-frame luminosity scanning a real produced video) -- not caching, not perception, reproduced and fixed in isolated tests.
  3. **The real fix took two attempts.** First attempt: moviepy's own `concatenate_videoclips(..., padding=-td, method="compose")` fixed the transition cleanly -- but compositing the watermark/logo onto each clip BEFORE concatenation (to avoid nesting a nother composite around the transition result) broke the watermark's OWN transparency instead, confirmed on real production clips (not caught by an earlier synthetic-color test, which coincidentally didn't reproduce it). **Final fix:** manual numpy alpha-blending via `.transform()` on the final assembled clip, bypassing MoviePy's CompositeVideoClip/mask system entirely for both the watermark and the client logo. Verified clean (varying, correct pixel values, zero black) on the real cc2aead8 production clips end-to-end.
- First real video (`cc2aead8`, Borgo Giuseppe Garibaldi 36, Albano Laziale) successfully released to Relinx October 3, 2026 -- webhook delivered, HTTP 200 confirmed from their real endpoint (`realestate.centroscs.it`).
- Sent Relinx a follow-up email (Oct 3) flagging the delivery and opening discussion on: standard vs premium (~1min) tier choice, who writes per-scene captions, and whether they want more control over narration tone/content (today it's fully AI-written from their description, not editable by them).

---

## 49. Save Relinx's full original photo list on the job (not just the selected subset) -- NEW, scoped October 3, 2026

**Problem, confirmed real:** today only the photos actually SELECTED for the video's scenes get downloaded and kept (`jobs/{id}/images/scene_NNN.jpg`). The full candidate list Relinx sends (every photo + its category, before our selection logic narrows it down) is never stored anywhere -- not on the job, not logged. Confirmed lost for job `cc2aead8` specifically (checked the server log for that request, not there either).

**Why it matters:** no way to audit afterward which photos Relinx actually offered vs. which ones our selection logic picked -- useful for debugging bad selections and for understanding what Relinx's agencies are actually providing.

**Scope (not yet built):** in `_build_relinx_job_in_background()`, store `payload.photos` (the full list with URL + category, as received, before `resolve_uncategorized_photos`/`select_photos_for_scene_count` narrow it) as a new field on the job dict, e.g. `"relinx_photos_offered"`. Low-risk, additive-only change -- no existing logic touched, just one more field written to `job_meta.json`.

---

## 50. Operator notification system (push + email) -- ✅ COMPLETED October 6, 2026

**Problem:** the only alert channel was email, which Michele doesn't check frequently enough for anything time-sensitive (new Relinx job awaiting review, QC-flagged job, failed job). Monitoring is also expected to eventually move to a contractor/student, not stay solely Michele's.

**Built:** `send_ntfy_push()` + unified `send_notification()` (email + push together) in `maintenance_scheduler.py`; topics stored as an editable list (`notification_topics.json`, `GET/POST /maintenance/notification-topics`) so a second person's topic can be added later with no code change. One shared `_notify_operator()` helper in `api_server.py`, used by all 5 hooked call sites (new partner job, QC-gate pause, and all 3 failure points in `_build_relinx_job_in_background()`) plus the existing RED-flag maintenance dispatch -- no per-site duplication.

**Verified:** real push notification sent and confirmed received on-device before considered done.

**Deliberately deferred:** 5 non-Relinx `status: "failed"` sites in the legacy/manual pipeline, each already written inline rather than through a shared function, left un-hooked this pass -- flagged as a known duplication pattern worth consolidating if/when monitoring needs to cover non-Relinx jobs too.

## 51. TTS provider: ElevenLabs → Google Cloud TTS -- ✅ COMPLETED October 6, 2026

**Why:** ElevenLabs ~€300/year flat; Google Cloud TTS covers real volume within its free tier at any voice tier, confirmed against Google's own pricing page. Open-source self-hosting explicitly researched and rejected: best options (XTTS v2, Fish Speech) are non-commercially licensed, commercially-licensed options (Piper) are materially lower quality, and all practical options need a GPU this VPS doesn't have.

**Built:** `voice_generation.py`'s `generate_speech()` branches on a new `TTS_PROVIDER` env var (default unchanged: `elevenlabs`). Both providers share the same break-tag text-building logic and converge on the same noise-gate/export pipeline -- one function, not two. All 5 real call sites across the codebase already route through this one function (confirmed via grep), so no other file needed changes.

**Voice:** `it-IT-Chirp3-HD-Leda`, chosen by generating and listening to 6 real candidates via Cloud Shell, narrowed to 4, final pick by Michele.

**Verified:** a real `generate_speech()` call against the live Google API produced an actual playable MP3 (18.5KB) before considered done. Committed and pushed (`e8801dd`).

**Still open:** ElevenLabs account intentionally not cancelled yet (kept as live fallback, one `.env` line to switch back). A UI toggle for provider selection was discussed and explicitly deferred -- today `.env`-only.

## 52. Camera movement rule fixes -- agreed October 7, 2026, NOT implemented

Three fixes scoped and agreed with Michele, then never written (pulled into narration/Luma work instead):
1. Global motion-intensity default: "Natural pace" -> "Very slow" (slow pace works everywhere, not just large spaces -- Michele's real-world observation).
2. Merge `medium` and `bedroom` space-type movement to both use `walk_in_gentle` (the real distinction is size, not room type).
3. Balcony (`step_out_onto`, "Esci verso") prompt: confirmed real via a manually-category-selected test -- camera moves toward the interior instead of the outward view. Root cause: the prompt says only "pan across the outdoor space," no outward-direction wording. Fix text already drafted.

Also: the frontend/backend drift on the `small` space-type default movement (`ui.html`'s `SPACE_DEFAULT_MOVEMENT_MAP` says `approach_reveal`; `video_generation.py`'s `SPACE_DEFAULT_MOVEMENT` says `subtle_rotate`) -- found October 7, still not fixed.

## 53. QC-approval panel vanishes on reopening a job with scenes still awaiting approval -- found October 7, 2026

**Problem:** `showQcReview()` only runs during the live polling loop right after a job finishes generating. Reopening an existing job later via the library (`editJob()`) never checks whether the job's real status is still `awaiting_approval` and never re-shows the panel -- the approve/redo step becomes completely inaccessible. Confirmed against a real job (`relinx_test_7f7a5127`, left with `awaiting_scenes: {rejected: [1, 5]}` unreachable).

**Scope (not yet built):** on job load, check the real status; if `awaiting_approval`, render the same QC panel shown during live polling. Touches both the load path (`editJob`/`loadJobIntoUI`) and the render path (`showQcReview`) -- not a one-line patch.

## 54. Narration-to-visual scene order sync -- real architecture limit found October 7, 2026

Item 51's scene-order instruction (`scene_category_order`, built the same day) is a soft prompt nudge, not a hard constraint -- verified via a real full-pipeline test that the model follows the source description's own structure more than the category-order hint, so spoken content can land out of step with what's on screen at that point in the video.

**Michele's own diagnosis, confirmed correct:** true sync likely needs narration generated **per scene/category** rather than as one paragraph with an order hint -- a real design change (how/when narration text is built relative to scene selection), not a prompt tweak. Needs its own scoping pass next session: whether to generate narration in one call with per-scene sections, or one short call per scene stitched together, and how that interacts with the existing duration-measurement/extend-shorten correction loop.

## 55. Vision-based space-type classification is unreliable (Florence-2) -- reinforces item 11 with concrete new evidence

October 7: running the real Relinx pipeline twice surfaced the same class of misclassification both times -- a living room (Florence's own caption correctly said "living room") classified as `bedroom`; a balcony (Florence's own caption correctly said "balcony") classified as `large_interior` with movement `stand_look_around`, a movement the codebase already documents elsewhere as broken. Not a one-off: reproduced twice, different photos. Strengthens the case for item 11 (agent-based/Claude-vision QC and classification) being the real fix rather than further tuning of the Florence-2-based classifier.

## 56. Credit/balance monitoring for Google TTS and Luma direct -- requested October 7, 2026, not yet scoped

Michele asked explicitly that both new paid providers (Google Cloud TTS, Luma direct/Agents API) get added to the existing maintenance-routine credit-check mechanism (today covers fal.ai and ElevenLabs). Not yet investigated whether either provider exposes a programmatic balance/quota endpoint -- needed before this can even be scoped, let alone built.

---

## Recently completed (see status.md for full detail)

- **Auto maintenance scheduler** — July 9, 2026.
- **Rework cost tracking + rework progress labeling** — July 13, 2026.
- **Draft scene-count desync** — July 13, 2026.
- **"Aggiungi pause" no-op bug** — July 16, 2026.
- **Legacy rework-endpoint migration (manual "Rifai" button)** — July 16-17, 2026.
- **Narration buffer constant unified across 3 duplicated locations** — July 17, 2026.
- **Real safeguard against destructive commands (backup + absolute rule)** — July 17, 2026.
- **Portrait/landscape format support, full pipeline** — July 21, 2026. See item 3 and status.md.
- **Cost model corrected (real per-second, resolution-aware Luma/Veo pricing)** — July 21, 2026. See status.md.
- **Redo-workflow reliability: button routing unified, stale-poll race condition fixed** — July 21, 2026. See status.md.
- **Architecture consolidation, ALL 6 items** — July 21-22, 2026. See item 38.
- **Human shadow/silhouette Luma prompt fix** — July 21, 2026.
- **Luma general camera-movement wobble fix** — July 22, 2026. See item 37 (portrait-specific issue remains open).
- **Claude API cost folded into displayed cost total** — July 22, 2026. See item 31.
- **Full client/property/job library reorganization** — July 22, 2026. See item 39.
- **Client logo overlay, full end-to-end feature** — July 22, 2026. See item 7.
- **Cost reporting UI confirm+edit for clients/sales** — July 22, 2026. See item 33.
- **Real bug fixed: Client dropdown never actually populated in the browser** (script-order/temporal-dead-zone bug, invisible to all backend-level testing) — July 22, 2026.
- **Per-scene audio lead/trail buffer** — July 23, 2026. See item 42 (real-world sufficiency of 0.5s not yet confirmed).
- **Audio-only rework capability** — July 23, 2026. See item 43 (not yet tested end-to-end).
- **Investment ledger single-entry management, real Claude Pro entry added** — July 23, 2026. See item 44.
- **Real root-cause bug fixed: moviepy CompositeAudioClip requirement, breaking both audio buffer fixes** — July 24, 2026. See item 45. Confirmed working in the real world (email + WhatsApp forward).
- **Real cost-tracking gap fixed: narration regeneration cost** — July 24, 2026. See item 46.
- **Premium ~1-minute video template, full scope** — July 24-26, 2026. See item 35 (live scrape test not yet run, deferred by explicit user choice).
- **Operator notification system (push + email), Relinx events** — October 6, 2026. See item 50.
- **TTS provider migrated ElevenLabs → Google Cloud TTS (Chirp3 HD Leda)** — October 6, 2026. See item 51.
- **Client logo sizing normalized (content-bbox crop before resize)** — October 7, 2026.
- **Luma direct (Ray 3.2, Agents API) active in production, fal.ai/Veo fallback preserved** — October 7, 2026.
- **Real bug fixed: `/jobs/from-url` unreachable since Sept 30 (misplaced route decorator)** — October 7, 2026.
- **Narration template (agency name, feature scope, scene-order hint)** — October 7, 2026. See item 54 (scene-order sync needs a real architecture revision, not reliable as built).

## Not backlog items — standing watch items (tracked in status.md, not here)

- Rework edge cases that may surface in specific use cases (no confirmed repro yet).
- Maintenance scheduler tiering behavior — pending log confirmation.

---

## 57. Cost tracking: durable actuals ledger, EUR pricing, live FX -- scoped Oct 8, 2026, NOT STARTED (deliberately behind automation work)

**Why:** costs live only in each job's job_meta.json, so the 7-day cleanup and the Jul 16 deletion erase them (Oct 8: all 17 jobs on disk are October, 12 have no cost_actual).

**Decided:** append-only ledger OUTSIDE jobs/ (date, job, provider, EUR, fx rate used), history before Oct 8 not reconstructed. fx.py with daily ECB rate (server reaches ECB: 1.1177 on Oct 8) replacing hardcoded rates (cost_tracker.py 0.92, listing_scraper.py 0.93, VPS 34.79/mo = $453.69 x 0.92 / 12). Luma direct priced flat $1.20 per 5s clip (tracker prices it as fal Ray 2: ~EUR 1.84 vs ~1.07 real). Google TTS is free tier, so ELEVENLABS_COST_PER_CHAR should be ~0.

**Open:** fal Usage by model (last 7 days) needed to reconcile; Anthropic Jul 3-10 purchase amounts not read.

**Time-sensitive, not code:** add a card in Anthropic Console billing (email Sep 11); ElevenLabs renews Oct 13 ($26.84).

## October 9, 2026 additions (scoped, NOT done unless stated)

### 58. AUTOMATION_TEST_PLAN.md -- reliability test plan for the Relinx/GIAL pilot (scoped, file not yet written)
Format as V2_TEST_PLAN.md (numbered steps, PASS/FAIL). Phase A: simulator script that plays Relinx (requests, duplicate external_ref, webhook receiver) against our API with a "fake provider" switch (OFF by default, env var, never in production). Phase B: a joint test window with Relinx, last week of October (~2-3 days, ~20 requests, ~EUR 350-400 real generation). Phase 1 before it: ~30 listings from >=6 agencies, ~10 of them hard (few/odd photos, long text, missing fields). Every test checks 4 invariants: no job lost; no double cost; final state correct and visible in the library; operator informed. Areas: restart/crash, providers (timeouts, 422), photos/listings, partner API, webhook, costs, queue/load, QC gates, operator/observability. Rework section: interrupt mid-batch, two sequential reworks of the same scene, rework while locked, rework cap reached, interruption during a QC-triggered redo, scene that keeps failing, cap reached mid-batch, single escalation notification, operator reset, 422 must not escalate to a pricier provider. Open: who runs Phase B on our side; Relinx's side contact; success criteria numbers for the pilot.

### 59. Rework hardening -- remaining work after stages 4/4b
(1) put the add-scene endpoint (run_redo_scene, ~line 2644) under the same gate or decide explicitly it is exempt; (2) Luma accepted-then-state=failed still cascades to Veo/LTX -- need real data to know if it means bad input or content block; (3) time cap per rework; (4) set PVS_REWORK_MAX_COST_EUR after backlog 57 (FX/Luma constants); (5) mention rework_incomplete in the startup notification; (6) unify clip/enhanced naming (scene_NNN vs <scene_id>, _lit) and drop duplicate clip copies; (7) third inline run_pipeline argument build (~line 1056) -> _pipeline_kwargs; (8) optional git rm --cached for the tracked file under clients/; (9) live check that a real QC-gated job now records cost.

### 60. Production readiness (open risks, no work started)
DPA/GDPR with providers and Relinx; legal check on labelling AI-generated video; domain + HTTPS; external uptime monitor; provider spend cap and balance alerts; bus factor (solo operator) -> handover tiers: operator (library banner, Riprendi, Risolto), technical (restart, logs, backups), decisions (Michele); remote operator handover Nov-Dec; checkpoint early December.

### 59 (update 2026-10-09, live findings from the first live test of the rework caps)
- A request whose scene ids are all invalid/filtered out (zero valid scenes) still counted as a rework round and ran a reassembly. Fix: gate and count only when the filtered redo list is non-empty; return a clear 400 otherwise.
- Test job zz_test_restart_1 used scene id `s1` (not the normal `sc_xxxxxxxx` format); the server regenerated ids (`_ensure_scene_ids`), so counters keyed on `s1` did not match. Check with a real job that the library edit view sends the true scene ids; if not, key the counters on a stable id that survives that step.
- UI: editing a past job showed 2 scene cards for a 1-scene job and the extra scene was saved into scenes_config (it has no clip; "Riprendi" on that job would generate it and cost ~EUR 1.1).
- UI: after a refused rework (HTTP 429) the "Progress 0% / Ferma questo job" panel stays visible although nothing started.
- Verified live 2026-10-09: refusal message shown in the edit view, library banner + 🛠 row with reason, "Risolto" confirmation dialog. Push/email count at refusal: to confirm.
- AUTOMATION_TEST_PLAN.md written (backlog 58): see that file for per-step status.

## October 9, 2026 -- decisions from the quality/test alignment (scoped, NOT built)

### 61. Video marking: replace the Property Video Studio logo watermark with a text-only "Generated with AI" label
Decision 2026-10-09 (Michele), corrected same day: the label text is ALWAYS English ("Generated with AI"), never localized, whatever the video language. Light grey text, NO shadow (Michele, later same day: a shadow could become a problem), same text style as the current watermark line, same position as the current watermark (bottom-left in today's videos; to confirm if Michele meant bottom-right), no icon/logo. Without a shadow the label can be hard to read on bright walls: the contrast check (Q31, F51) is the safeguard; if it fails, decide a darker grey or another position. We are white label: no Property Video Studio branding on partner videos. The agency logo arrives through the API (same mechanism as onboarding a new agency) and stays a separate optional element; how Relinx sends it (URL in the payload vs one-off upload per agency) is open, RELINX_QUESTIONS Q3. Consequence accepted: no brand advertising on videos (supersedes the earlier "watermark stays as advertising" decision for CRM partner videos). Constraints: legible on bright walls (shadow + contrast check, Q31, F51); applied on every scene and on the final video; check where the watermark is drawn today (watermark code and assembly) and whether a second copy of that logic exists (architecture discipline: search frontend/backend/manual/scraper/legacy before changing). Open: any Relinx legal requirement on the label. NOT built.
### 62. Language as a request parameter (design only; Italian is the only live language)
Decision 2026-10-09. Add `language` to the partner request and the manual flow (fallback: detect from the description). Impacts to design: TTS voice per language, narration prompt per language, number/unit/currency formatting, language-dependent quality thresholds (speech rate, number reading), captions. A language is "supported" only after its golden set of 10 listings passes and a native-level reviewer signs off (F52). No other language is switched on now. Check before building: where language is hard-coded today (narration engine, TTS, captions, UI), in all paths.

### 63. Risk scoreboard and update rule
Request 2026-10-09: monitor FMEA score and test score and update the control plan regularly, like status.md/backlog.md. Scope: move FMEA rows and the test catalogue to data files (CSV), one script generates AUTOMATION_TEST_PLAN.md tables and the scoreboard (total RPN, open ACT rows, open S>=9 rows, tests by status per level, requirement coverage), each review appends a dated scoreboard line. Add the update rule to the project's standing instructions (Michele pastes it into the Project settings; Claude cannot edit them). Until built, the scoreboard in the plan is updated by hand.

### 64. Automating light-bug handling (decision after the pilot)
Evaluate after the pilot with real finding frequencies. Ladder: (a) automatic logging, classification and linking of every Minor finding to its FMEA row; (b) automatic fix only for defects that are deterministic, reversible, low cost and verified by an automatic check (normalize loudness, re-encode, reassemble, regenerate voice only), always inside the rework caps and cost caps; (c) for recurring defects, Claude proposes a code change that Michele approves, with the golden set as regression test. Never automatic: anything touching content/facts, deploys, or data under jobs/. Open: which finding classes qualify, cost ceiling per auto-fix, who reviews the log.

### 58 (update 2026-10-09)
AUTOMATION_TEST_PLAN.md is now an E2E FMEA + control plan + V-model plan (53 failure modes). Companion documents: QUALITY_CRITERIA.md and RELINX_QUESTIONS.md. Reviewers decided: internal phase Michele + Relinx contact, pilot Michele + agency (GIAL). Questions to Relinx NOT yet sent: Michele wants to align internally first. Verified on the server 2026-10-09: GET /v1/videos/{id}, GET /v1/videos and GET /v1/videos/{id}/download exist and video_url uses https://api.propertyvideostudioai.com; contract tests still open.

### 65. Relinx communication package (prepared 2026-10-09, NOT yet sent by Michele)
Files in the repo: RELINX_QUESTIONS.md (short list: webhook HMAC signing, video_url lifetime, agency logo field, privacy/DPA, test dates), QUALITY_SPEC_FOR_RELINX.md (sent for information, not a question), DPA_DRAFT.md (draft between the parties; Michele is an individual supplier; needs a legal review and a check of the real provider terms and retention before sending). Assumptions recorded instead of questions: photos are high-resolution originals with reliable order/categories; the Relinx contact is the test referent; the AI label is always English. Test window: one agreed session running the written scenario protocol plus one reserve date (earlier "2-3 days" was only the 8 October proposal for volume/timing scenarios, to be shortened if the scenarios run in one session). Claude does not send email to Relinx; Michele sends.


### 66. URL-scraper automation for the pilot: standard 6-scene video, acceptance rule, photo choice (scoped 2026-10-12)
Decisions (Michele, 2026-10-12): standard video = 6 scenes / 30 s, one per environment (facade, living, kitchen, bedroom, bathroom, balcony/garden), no extra categories; with a second bathroom or bedroom pick the best. Rejection rule to test: fewer than 5 usable photos or fewer than 4 distinct environment types -> reject with an explained reason (the API must be able to communicate it). Narration opens and closes with the agency name and states sale/rent; captions removed for URL jobs; exterior-only listings rejected with a reason.
Done and verified: selection_report + source_description saved (0dcc5ad), shared photo fetch with fallback (0dcc5ad), truncated URL normalisation (0bdd62d), UI scene-card fixes (69c3af2 and the editJob sequence token, 2026-10-12).
Open: (1) 3B: fixed 6 scenes with speech band 24-28 s (standard only, premium unchanged), best-ranked photo per category with backfill, acceptance check before narration/TTS, failure code `insufficient_photos` plus Italian message; webhook and /v1/videos/{id} reason fields as a separate step after Michele informs Relinx; waiting for Michele's yes/no. (2) Classify each photo with Claude vision to remove the unstable page-read categories (F56). (3) Better facade/balcony choice (ranking criteria; entrance photo labelled exterior). (4) Package 2: one shared TTS/duration implementation (scraper `_measure_tts_duration` vs `narration.generate_narration_audio`, 22.3 s vs 29.5 s seen); decision pending. (5) Thumbnails "?" (empty File on failed image fetch), "Load failed" on Genera voiceover, scraper 400 message cleanup, agency-name extraction from the listing, server-side resync guard. Architecture discipline: before 3B and Package 2, search both paths (manual and scraper, UI and backend) for existing logic.


### 66 (update 2026-10-12, 3B built)
Built: fixed 6 scenes / 30 s for the standard video, speech band 24-28 s, acceptance rule before narration (>=5 usable photos and >=4 environment types), failure_code `insufficient_photos` with an Italian reason in the job and in the 422 reply (URL path). Unit-tested (26 tests); NOT yet run on real listings. Next: (a) re-run Via Giulia, Euclide and the other test listings and have Michele judge them; (b) list every rejection from the ~30 listings and tune thresholds only on that evidence (F60); (c) expose failure_code/failure_reason in the webhook and GET /v1/videos/{id} once Michele has told Relinx (separate step); (d) photo classification with Claude vision and facade/balcony choice remain open; (e) Package 2 remains undecided.


### 66 (update 2026-10-12, evening): photo classification by vision
Built: every photo of a URL listing is classified by Claude vision (see status.md 2026-10-12 evening). Next: (a) re-run Via Giulia and Euclide and have Michele judge; (b) repeatability check: run the same listing twice and compare the categories (F56 is closed only on that evidence); (c) if facade/balcony choice is still weak, improve the ranking prompt per category (exterior: clear building facade from the street, no corridor; outdoor: private balcony/terrace/garden); (d) cost: about one small Claude call per photo (up to 36 per listing), to be read from the job's Claude cost after the run.


### 66 (update 2026-10-12, measured classification)
Prompt v2 deployed after a 9-photo comparison (see status.md): page 3/9, vision v1 6/9, v2 7/9. Open: (a) review of Via Giulia and Euclide re-runs with v2 (6 chosen photos each); (b) more labelled photos from other listings (Michele labels, Claude adds them to eval_photo_categories.py); (c) consider a consensus rule (page label + vision) if v2 keeps missing kitchens/facades that the page labelled correctly; (d) repeatability: same listing twice.

Update 2026-10-12 (night) to item 66: photo categories = A+ (decision Michele). Interior labels from page/CRM are kept; only exterior/outdoor candidates are verified by Claude vision through one shared function (`refine_exterior_outdoor_with_vision`) used by the URL and the Relinx path; whole-listing vision removed. Selection = existing `select_photos_for_scene_count`. Open: review on the 5 test listings (Aurelio, Euclide, Giulia, Pinciano, Trigoria); facade labelled as an interior room is not detected; repeatability run; real Relinx API scenario test.


### 67. annunci.getrix.it as a listing source (2026-10-15, built; live run FAILED: 0 photos; adapter NOT built, one-off manual test used instead)
Requirement: the URL workflow accepts pages from annunci.getrix.it so a premium (~1 min) video can be made for a villa listed there (premium exists only in the URL workflow). Decisions: no site-specific adapter (one extraction path, architecture discipline); relative photo paths are made absolute at the single extraction point; the full-size `_hd` version replaces the `_th` thumbnail through the existing resolution-upgrade table. Open: (a) first real run: does the page reader return the photo paths, which version, how many; (b) the photos have no captions, so categories depend on the vision classification of uncategorised photos; (c) premium never run on a real listing (acceptance rule is not applied to premium); (d) agency name comes from the agency selected in the UI, so "Roma Immobili" must exist as an agency or the narration will not name it; (e) a paid job (about 12 clips) only after Michele and Claude have reviewed scenes and narration. Other portals stay refused until someone asks and a page is checked the same way.

Update 2026-10-15 (afternoon) to item 67: live run through the page reader gave 0 photos (it returns text without the relative photo paths). A direct-read route was prototyped but NOT deployed by decision of Michele (no industrialisation of this site). The villa was handled once, manually, with one Claude vision call on all 27 photos (see status.md); the experiment's result is the reusable asset: a photo-by-photo room/size/depth labelling plus an ordered premium sequence, judged very good on one listing.

### 68. Narration vs scene durations: one rule, measured not estimated (2026-10-15; manual workflow, URL/Relinx workflow and sync built, NOT run on a real generation)
Rule decided from Michele's observation: the blank 1 s + 1 s are added around the scenes, so scenes only need to cover the speech; extra seconds go to the last scene; Luma durations stay 5 or 9 s. Done in narration.py, api_server.py (`_overlay_narration_audio`), ui.html (same rule, one comment points to the other). Open: (a) the URL workflow still derives its scene count from speech + lead + trail (listing_scraper.py) and the per-scene voiceover estimate in ui.html is a third copy: decide with Michele whether to consolidate (touches the main URL path: note rollback commit first); (b) Michele asked whether buffers should be 1+1 s (current) or 2+2 s: one constant pair in narration.py, not decided; (c) a button/step "measure the real voice before generating anything" (tts_timing.py is the prototype, outside the repo) could replace word-count estimates in the UI; (d) first real generation with the new maths still to run. UPDATE 2026-10-15 evening (requirement confirmed by Michele): Luma scenes stay at 5 s ALWAYS (9 s removed from the UI slider and from the server's list: hallucination risk); the app never extends a Luma video. Instead narration.plan_sentence_sync() adds extra silence BEFORE a sentence so it starts on a scene cut when it would otherwise start up to 2 s before it (never moves a sentence earlier, never cuts audio); speech running past the last scene is absorbed by the trailing blank buffer up to 2 s, beyond that the app asks to shorten the text (with an approximate word count) and flags any sentence that opens a scene and spills over 2 s into the next. Tiers: only Luma uses this path (FIXED_SCENE_SECS_BY_TIER in narration.py); eco and Veo-backed tiers keep the old redistribution. Per-sentence timing is stored in job['narration_sync']. Still open: the URL workflow (listing_scraper.py) bakes silence into the audio and derives scenes from speech length, a different mechanism, NOT touched; ui.html keeps its own luma slider range (5/5) as a copy of the server constant; sentence-to-scene assignment is by timing only (no text-to-photo matching); first real generation with this logic not run. UPDATE 2026-10-15 (late evening, requirement confirmed by Michele): the URL and Relinx workflow (listing_scraper.generate_narration_and_derive_scenes, one function behind both endpoints) now use the SAME narration code as the manual one: sentence by sentence TTS with the normal pause (narration.synthesize_sentences / assemble_narration), no more single whole-text TTS call. Standard video: 6 fixed scenes, audio built already synchronised (pause added so a sentence that would start up to 2 s before a cut starts on it); speech band 26-32 s (scenes*5 minus 4 .. plus 2; it was 24-28 with the buffers counted twice), prompt asks for about 29 s / 68-78 words. Premium: measured plain first, scene count = ceil((speech-2)/5) within 11-13, then re-assembled for that count without a second TTS call (at most 13). Jobs now store narration_duration_secs = real speech length (it held the VIDEO length before, so the UI said 'ATTIVA (30s)') and narration_sync (per-sentence plan, null if the audio was trimmed afterwards). Correction of an earlier note: the URL flow no longer bakes silence into the audio (removed 2026-07-21); the real differences were the whole-text TTS, the buffers counted inside the scenes and the 24-28 s band. Still open: (a) premium 'tightening' step in generate_narration_and_derive_scenes trims the end of the speech (possibly the closing line) to save one scene whenever the speech needs more than 11 scenes: pre-existing, unchanged, to be reviewed with Michele; (b) the safety-net trim for a standard speech still above 32 s cuts at a natural pause and can drop the closing line; (c) sentence-to-scene matching is by timing only, not by what each sentence says; (d) the first real URL job with the new code is not run yet; (e) the voice starts when the first scene starts (the 1 s blank before it is NOT used by the speech, only the 1 s after the last scene is, as overflow): by design from 2026-07-21 (WhatsApp trims the first second of previews), to confirm with Michele whether a small early start is wanted.

### 69. Luma mirrors and bathroom camera (2026-10-15, rule built, not verified on a real clip)
Mirror rule added to `_LUMA_RULES` (people/figures/camera operator forbidden in any reflection). Open: verify on a real bathroom clip; consider a less rotating movement for small rooms with mirrors. Camera notes from Michele to turn into rules later: stairs should climb only a little; roofs/terraces seen from above should have a drone effect; facades should approach (enter) rather than pull away; hallway/stairs and facade/opening movements need their own treatment. Not started.
Update 2026-10-15 (night): Michele reported the shadow of the camera operator in a clip (rework requested and received). Rule `_NO_OPERATOR_TRACES` added once and used by BOTH `_LUMA_RULES` and `_VEO_RULES`: every shadow stays as in the photo, no new shadow, no shadow/silhouette/reflection of a photographer, camera operator, camera or tripod on floor, wall, ceiling, window or mirror (item 74, built, unit-tested at source level, NOT verified on a real clip). The same prompt is used by direct Luma, fal Ray 2 and Veo, so the wording cannot differ between them.

### 70. fal.ai still in use; USD 20 invoice (2026-10-15, CAUSE FOUND in the evening, fix built in item 74 -- not deployed)
Michele received a USD 20 fal invoice. fal is still called for: AI image upscaling (aura-sr), video upscale (Topaz) when enabled, vision captions (Florence-2 in vision_analysis), depth, watermark removal, and as fallback for Luma direct (Ray 2 via fal, USD 2 per 1080p 5 s clip) and Veo/LTX. Do not conclude the cause before reading fal's usage by model and the server log. Open: decide which of these to remove, and whether the villa draft script should send do_video_upscale=false.
**Cause found (2026-10-15, 21:30-22:00, from the server log, a screenshot of the Luma billing page and cost_tracker.py).** The direct Luma API answered `HTTP 402 RATE_LIMIT.BUDGET.EXCEEDED` (not enough credits) and generation switched silently to fal.ai Luma Ray 2 at 1080p, and for one clip on to Veo 3.1: in the log window since the 18:05 restart, 7 clips = 0 from direct Luma, 6 `luma-ray-2-fallback`, 1 `veo-3.1-fallback`. cost_tracker.py already documented that fal Ray 2 at 1080p costs USD 2.00 per 5 s clip (a 10-clip video = USD 20), against USD 1.20 per clip on the direct API (Luma billing page, 7 Oct 2026 lines). The invoice (USD 20, paid 15 Oct 18:48) is consistent with this; the 6 clips of job 83ca6568 plus its rework alone are about USD 14-15 at that rate, but the exact split of the invoice is NOT verified (fal dashboard 'usage by endpoint' not seen). Image upscaling is NOT the driver: 28 `[Enhance]` log lines (about 14 images, under USD 0.50). The older invoice may well have the same cause (not verified). Luma side: balance was about USD 0.40 before Michele's manual USD 10 top-up (21:39); auto-reload was ON but did not fire (threshold/amount to be checked in Luma > Billing > Auto-Reload > Configure; the error code says BUDGET, so a spend cap is also possible). Status: the silent switch is now visible and optional (item 74); the Luma account settings are Michele's to fix.


### 71. Camera movement and new environments requested by Michele (2026-10-15, scoped, NOT started)
Source: the villa premium test (Roma Immobili, released manually by Michele after his own camera/sequence adjustments) and his review of the clips. Extends item 52 (October 7 camera fixes, still not implemented: do them in the same pass, they touch the same tables) and item 69 (mirror rule).
Requests, in his words/intent:
1. **Stairs.** A new environment. The camera must climb only a little ("sali poco"); today stairs are labelled `hallway` (vision rules: "entrance hall, corridor, stairs landing") and get `walk_through` (a long forward dolly), which over-travels on stairs.
2. **Panoramic exteriors seen from above (roofs, roof terraces, wide terraces).** A new environment with a "drone effect". Today these fall under `elevated` (`step_out_onto`, a balcony-style outward move) or `outdoor` (`reveal_pullback`).
3. **Facades and entrances: the camera must move TOWARD the building (enter it), not away.** Today `outdoor` -> `reveal_pullback` is a reverse dolly (moves away, "reveals" the exterior) -- the opposite. In the standard video the facade is always scene 1, so this change affects every job, not only premium.
4. **Sequence feedback:** Michele started the premium video from the aerial/drone-like exterior and then the building (he swapped the first two scenes by hand); consistent with the opening rule "first = facade, else a different exterior" (item 66) but the ORDER between an aerial view and the facade is not yet decided as a rule.
Constraints and what already exists: one shared vocabulary, no parallel copies. The room labels live in `_ROOMS`/`_SIZES`/`_DEPTHS` (vision_analysis.py), the space->movement tables in `_SPACE_MAP`/`_MOVEMENT_MAP` (vision_analysis.py) and `SPACE_DEFAULT_MOVEMENT` + the movement prompt tables (video_generation.py), plus `SPACE_DEFAULT_MOVEMENT_MAP` in ui.html (already drifted: `approach_reveal` vs `subtle_rotate`, item 52). Any new environment must be added in all of them in one change, and the whole-listing vision prompt (select_test.py / villa_pick.py, outside the repo) derives movement from the same tables. Luma direct only accepts 5 s clips from an image; the 2026-10-08 lesson for `step_out_onto` (camera drifted back into the interior) shows that wording of the direction matters, so every new movement needs a real test clip (about USD 1.20 each) on real photos before it becomes a default.
Open questions for Michele: (a) are stairs and panoramic exterior new ROOM labels (visible in the UI and in the photo classification) or only new movements for existing labels; (b) for facades: straight approach, slight orbit, or approach with a rise; (c) what "drone effect" means in motion terms (slow rise, descent, orbit, forward flight); (d) test photos: the villa originals are kept in `/var/www/pvs_eval/villa_photos/`; (e) priority against the Relinx pilot: since the facade is scene 1 of every standard video, change its default only after an A/B on real facades.
Status: not started; nothing built. First step when picked up: one real test clip per new movement on 2-3 real photos each, reviewed by Michele, then the shared tables.

### 72. Reorder scenes on an existing job (2026-10-15, scoped, NOT started)
Asked by Michele: in the job screen the drag handle is missing; the existing drag and drop (ui.html `onDragStart/onDrop`, `.sc-drag-handle`) only exists in the photo upload form BEFORE a job is created. For the villa test the order had to be swapped from the terminal (`SWAP` variable in villa_job.py).
Scope: (1) draft job: allow drag in the job view and save the new order through the draft resync endpoint; (2) finished job: reordering does not need new clips, only a re-assembly, but it moves sentence/scene alignment so the narration sync (item 68) must be recalculated and the voice regenerated or re-padded. No cost for clips. Open: what happens to per-scene captions/overrides on reorder (follow the scene, as in the upload form), and whether reorder after generation is worth it versus swapping before generation. Status: not started.

### 73. Premium narration: scene-count tightening trims the speech (2026-10-15, found while reading the URL workflow, NOT started)
In listing_scraper.generate_narration_and_derive_scenes, after the scene count is derived, a 'tightest fit' step cuts the audio (at a natural pause) down to what fits one scene fewer. With the current arithmetic the speech that needs more than the minimum number of scenes always exceeds what one fewer scene holds, so the step runs every time and removes up to about 4.9 s from the END of the narration, where the closing line inviting the viewer to contact the agency usually is. Not introduced today (it existed with the old buffer maths), but premium videos are exposed to it. Options to decide with Michele: remove the step (accept a bit more trailing silence), keep it only when the cut stays inside the closing pause, or shorten via the model instead of cutting audio. Status: not started.


### 74. Silent fal.ai fallback made visible; clip preview after a rework (2026-10-15, DEPLOYED f690d99; live-checked 2026-10-22 on one rework; banner on a REAL fallback NOT verified)
Requirement (Michele, "metti avviso in rosso su UI se si usa FAL"): any clip made on fal.ai instead of the direct Luma API must be visible. Built, rollback point 7fdb7ba:
1. `generate_video_single` writes a sidecar `<clip>.mp4.model.json` (model, tier, fal_substitute, reason, time) after every successful clip (module `clip_provenance.py`, no fal import, never raises). `GET /jobs/{id}` now returns `fal_usage` (read-only summary: fal clips, scene numbers, models, reason, estimated USD on fal vs the direct price, level `fal` or `high` when Veo/LTX). No job state is changed.
2. ui.html: a red banner `#fal-warning` above the progress area, filled on every job fetch (poll and the three loads); plain text; names the scenes, the model, the reason (for example "Luma diretto: HTTP 402 - crediti o budget Luma esauriti") and the estimated cost.
3. `FAL_FALLBACK_ENABLED` in .env (default true = unchanged behaviour). `false` = on a direct Luma failure the clip stops with a clear error and NO fal call is made (same `return False` path as the existing bad-input stop). Michele chose to keep the fallback on for now; the switch is for later.
4. Prices defined once in cost_tracker.py (`LUMA_RAY2_FAL_USD_PER_CLIP` 2.00, `LUMA_DIRECT_USD_PER_CLIP` 1.20, Veo per second) and `clip_price_usd(model, secs)`; the job cost table now reads the same constants (values unchanged, tested). Job cost ACCOUNTING is not changed (see item 76).
5. Preview bug fixed: `/jobs/{id}/clip/{n}` always served `scene_NNN.mp4`, but a rework writes the new clip under its new scene_id, so the UI kept showing the OLD clip (found on job 83ca6568, Michele saw no preview of the reworked scene). Now one shared resolver (`clip_provenance.clip_file_for_scene`: scene_id file first, then legacy, the same order as run_reassemble_only).
6. Shared prompt rule for operator shadow/reflection (item 69 update).
Tests: test_clip_provenance.py 28 PASS; test_fake_video_cascade.py 13 PASS (V5-V8: 402 with fallback on writes the flagged sidecar; 402 with the switch off makes NO fal call and no file; a later direct success overwrites the note); test_prompt_rules.py R6-R7. NOT done: real clip, real 402, real UI look of the banner, a real rework preview. Pass criteria for the live check: a job generated while Luma direct is refused shows the red banner with the 402 reason; a rework preview shows the new clip.
Open: pre-existing clips have no sidecar (not counted); the jobs list does not show the banner (only the job screen).
Live check 2026-10-22 (job 83ca6568, rework of scene 6): sidecar says `luma-ray-3.2-direct`, `fal_substitute` false; clip written 07:07:52 UTC, final video reassembled 07:09:09, so the rework is in the video. Not verified live: the red banner on a real fallback (costs about USD 2 of fal credit; fake-provider tests only) and the browser preview (a rework changes nothing visible; file dates prove the video has it).

### 75. Job state coherence after a rework (2026-10-15, found on job 83ca6568; FIXED IN CODE 2026-10-22 with item 81, Patch C DEPLOYED 2041128 and restarted, NOT yet run on a real rework)
2026-10-22: a second rework of the same scene REUSED the scene id (`rework_counts: {sc_b774d3a0: 2}`, clip overwritten in place): the rework paths name the new clip differently. URL jobs keep their per-scene status list WITHOUT a scene_id; a rework looks the scene up by scene_id, does not find it, and APPENDS a new entry (job 83ca6568: `total_scenes` 6 but 7 status entries, entry 5 still `qc_verdict: reject`, entry 6 `pass` with the new id). `video_clip_paths` in job_meta.json also still lists the old scene_005.mp4 after a rework although the final video was reassembled from the new clip (verified: final 32.0 s = 6 clips + 2 s buffers; the config's scene 6 id is the new one). Effect today: cosmetic/confusing state, no wrong video. The preview symptom is fixed in item 74. Root cause found 2026-10-22: every first-generation status entry has `index` and NO `scene_id`, the three rework copies looked a scene up by `scene_id` only, so EVERY rework (not only the second) appended a twin entry for the same scene, and the library (`find(s.index === i)`) kept showing the first, stale one (`reject`). Fix (item 81): `scene_rework.update_scene_status` matches by scene_id, then by index, updates in place, sets the scene_id, and repairs twins already created by the old code; a successful video rework sets `qc_verdict` to `pass`. NOT changed: `video_clip_paths` is written only by the first generation and no code reads it back (checked by grep 2026-10-22: the reassembly reads the clip files by scene id), so it is left as is on purpose.

### 76. Cost model prices the luma tier at the fal Ray 2 rate for every clip (2026-10-15, found, NOT started)
cost_tracker prices tier `luma` at USD 2.00 per 5 s clip (EUR 1.84), the fal Ray 2 price, whether the clip came from direct Luma (USD 1.20 = about EUR 1.10) or from the fallback. So estimates and `cost_actual` over-state a normal direct clip by about 67% and are right only for fallback clips. Rework record of job 83ca6568 shows video EUR 1.84. Open decision for Michele: price each clip by the model that really made it (use the sidecar from item 74) - touches cost accounting, which had three duplicate implementations before (2026-07/21 session), so it needs a full sweep and his explicit go-ahead.

### 77. Narration written per scene for the standard URL/Relinx video (2026-10-22, "Patch B" DEPLOYED b5d2cdc and server restarted 2026-10-22 ~10:05; unit-tested; NOT yet run on a real job)
Requirement (Michele, "ok spec"): standard video = 6 scenes x 5 s, ONE fact-checked sentence per scene, written knowing the room each scene shows; still ONE continuous voice track (shared narration code), each sentence starting on its scene cut. Scene 1 = opening (agency, sale/rent, type, zone, 12-13 words); scene 2 = GENERAL facts (size, plot, levels, condition; works on any photo, the living room extends the facade); scenes 3-5 = the room shown, a detail only if the listing text states it; scene 6 = last space + closing naming the agency (up to 17 words, may use the 2 s trailing buffer). Price never spoken. Floors never named (a photo's floor is unknown); floors come with premium via the stairs scene (rooms before the stairs photo = lower floor, after = upper, assuming reliable photo order). One living-room scene only; a second one is a test question (more time = more cost).
Built: `scene_script.py` (prompt, parse, FACT CHECK, spill check); `listing_scraper._write_standard_scene_script` (2 Claude attempts, the second told why the first was rejected), `_tighten_scene_script` (one rewrite of ONLY sentences spoken >0.8 s past their scene, one more TTS, kept only if valid and not worse), `standard_scene_slots/standard_scene_sequence` (the ONE definition of scene -> category, also used by the scenes-config builder). URL and Relinx workflows now select the standard photos BEFORE the narration (always 6 scenes) and reuse that selection. Premium or no 6-scene sequence = single-text path unchanged. If the script is rejected twice or Claude fails, the job continues with the single text; the job stores `narration_mode` and `narration_script_fallback`.
Fact check (heuristic, not a proof): numbers and number words must be in the listing text; risky feature stems (piscina, giardino, terrazza, box ...) and promotional adjectives only if the listing uses them; no price (also numbers the listing ties to euro), no phone, no floor; sale/rent must match; agency in scenes 1 and 6; max 14 words (17 in scene 6); 6 sentences after the spoken split. It can reject good text (harmless fallback) and cannot catch a wrong claim in words outside its lists: a person listens to the first real jobs.
Tests (sandbox): test_scene_script.py 74 PASS, other 13 suites PASS. Deployed: apply block 489 on the server, 14 suites PASS there, commit b5d2cdc pushed, restart 490 OK (HTTP 200, `narration_mode` in the running code, no Traceback). NOT run: real Claude script, real TTS, real job (a draft job from a URL costs a few Claude/TTS calls, no Luma): this is the pass criterion. Rollback point f690d99.
Open: second living-room scene; premium (stairs, floors, 2 scenes per sentence, item 73); scrape structured features instead of free text; a stronger model than Haiku for this call if scripts are weak.


**Real test 2026-10-22 ~10:35 (draft job 4374ebc4 from the Immobiliare URL, Claude/TTS cost only) -- FAILED to use the per-scene script.** The fact check found NO fact error; the only problems were word counts: `scene 1: 16 words, maximum 14`, `scene 2: 16 words, maximum 14`, `scene 4: 15 words, maximum 14`, twice in a row (Haiku 4.5 does not count words). The job fell back to the single-text narration (`narration_mode` single_text, reason "rejected by the fact check twice"), whose sync is poor (sentence 1 spills 2.6 s into scene 2, sentence 2 spans scenes 2-4). Word count is only a proxy for seconds; the real check is the measured audio (spill + one tighten pass).
**Patch D (2026-10-22, built in the sandbox, NOT deployed, NOT run on a real job):** prompt targets lowered (opening/general AT MOST 12 words, room AT MOST 10, closing AT MOST 15) with the instruction to count words; `scene_script.SOFT_WORDS = 2` (validate rejects only above limit+2, message still says the base maximum); 3 Claude attempts instead of 2 (each retry is told why). test_scene_script.py 75 PASS (V5/V7 rewritten for the margin, O5b new, O6-O8 for 3 attempts). Pass criterion: a new draft from the same URL gives `narration_mode == "per_scene"`. If Haiku still fails, next step is a stronger model for the script only (cost to be agreed).
**Patch D deployed 5443fa0 (restart ~10:55). Second real test, draft a7e7ef2b: STILL single_text.** The word-count problem is gone; the new rejection (3 times) was `the text splits into 5 sentences instead of 6 when it is spoken`: the spoken-sentence splitter (narration.split_into_sentences) only splits at . ! ? followed by a capital letter, so a sentence with no final stop, ending in ; or :, or starting with a digit is merged with its neighbour. The old message did not say which sentence. **Patch E (built, NOT deployed):** `parse()` adds the missing final stop (also replaces a trailing ; : ,), validate names the sentence that does not start with a capital letter, and each rejected attempt now logs the problems AND the sentences, so the next failure is diagnosable. test_scene_script 78 PASS (sandbox). Pass criterion unchanged.
**Patch E deployed befc2ae (restart ~11:07). Third real test, draft 32245700: `narration_mode == per_scene`, no fallback (2026-10-22 11:08, Claude/TTS cost only, ~EUR 0.05 Claude).** Six sentences, one TTS pass, no warnings, speech ends 30.74 s. BUT the sync is not clean: sentence 1 ends 5.98 s (0.98 s past its scene), sentence 2 starts 6.36 s and ends 12.21 s (2.21 s past scene 2, into scene 3). Both are above the 0.8 s spill tolerance, so the tighten pass should have run; the log shows no trace (the old code returned None silently when the rewrite was rejected). **Patch F (built, NOT deployed):** log only, no behaviour change: why the rewrite is unusable (not 6 sentences / changed a protected sentence / fails the fact check) and the outcome of the second measurement. Open question until the next run: did the rewrite fail, or was it measured and judged not better?
**Patch F deployed 20ca01d (restart ~11:17). Fourth real test, draft c75f022c: per_scene again (attempt 1 rejected for 'scene 6: contains more than one sentence', attempt 2 accepted). Cause of the missing tightening FOUND from the new log:** the rewrite WAS received (sentences too long [(0, 0.81), (1, 1.64)]) but it dropped 'in vendita' from sentence 1, so the fact check rejected it (correctly) and the first script was kept. **Patch G (built, NOT deployed):** the tighten prompt now carries MUST-KEEP rules (sentence 1 keeps in vendita/in affitto and the agency name, sentence 6 keeps the agency name and the invitation to contact). test_scene_script 79 PASS (sandbox). **Michele's requirement (2026-10-22 11:13, to be handled AFTER this development cycle):** be more flexible with sentence length; 5 s per scene is too tight to describe a room. Review the 'one sentence = one 5 s scene' model (sentences spanning scenes? more or fewer scenes than sentences? longer clips?) before further tuning limits.
**Patch G deployed 21572d8 (restart ~11:25). Fifth real test, draft 6e3d0d40: per_scene (attempt 1 rejected: 'scene 6: contains more than one sentence'). Tighten pass now ran and the rewrite KEPT 'in vendita' (Patch G works) but was rejected because Claude also shortened the unflagged sentence 6.** Result kept: first script, sync 1.5 / 2.67 / 1.19 s over. **Structural finding for the requirements review:** because sentence 2 ends at 12.67 s, sentence 3 (the kitchen sentence) starts at 15.0 s = scene 4 (bedrooms): text and image are out of step by a whole scene; the voice talks about the kitchen over the bedroom clip. This is the cost of 'one sentence = one 5 s scene' with natural speech of 4-6 s per sentence. **Patch H (built in sandbox, NEVER deployed, WITHDRAWN 2026-10-23, superseded by item 82):** an unflagged sentence may change in the tighten rewrite if it only gets shorter (cannot worsen the sync; the audio is re-measured and the rewrite is adopted only if no worse). test_scene_script 80 PASS (sandbox). Expected effect: the tighten pass can finally be adopted; still a patch on the model, not a fix of it.
### 82. Sentence-driven timeline: the voice decides the length of each scene (2026-10-23, requested by Michele; Patch I = calculation only, Patch J = wiring NOT started)
**Why:** the fixed 5 s per scene model is wrong (natural sentences are 4-6.5 s; kitchen text over the bedroom clip) and the old sync ignored the 0.5 s cross-fade between clips (`video_assembly` overlaps clips by `TRANSITION_DURATION` = 0.5 s, so scene k starts k x 0.5 s earlier than the 5 s grid says: voice late by 0.5 s at scene 2 up to 2.5 s at scene 6; also overflow was computed against 30 s instead of 27.5 s). Michele: "questo ritardo di 2,5 s spiega molti fallimenti di sincronia visti in passato". NOT yet confirmed on a finished video (hypothesis from the code).
**Decisions (Michele, 2026-10-23):** (1) the voice stays ONE track; (2) text = one sentence per scene, or one sentence over two consecutive scenes (Claude decides, max two such per video, default one per scene); (3) each sentence decides its scene length; each ~5 s Luma clip is sped up/slowed to its slot, speed limits 0.8-1.25 (0.8x watched, imperceptible); (4) NO hard cuts (a 4 s cut showed a white flash; luminosity data flat, probably player artefact, to re-check on an assembled video) and NO 10 s Luma clips (fear of hallucinations); (5) Plan B: if a sentence still does not fit after slowing, a 7th 5 s clip (extra photo of the same room, ~USD 1.20) may be added, ONLY after asking Michele; (6) total video 24-36 s accepted; (7) the voice may run over the cross-fade, but the sync calculation MUST account for the overlap; (8) durations come from the REAL measured mp3 (pydub), not from estimates; (9) new behaviour only for the URL/Relinx standard video, flagged in the job; the manual workflow (per-scene voiceover, `clip_seconds_for_audio`) stays unchanged unless Michele decides otherwise.
**Patch I (built, calculation only, NOT wired to any job, no behaviour change):** `scene_timing.py` (`plan_timeline`: sentence lengths + groups + source clip lengths -> per clip start/duration/speed, per sentence voice start, silence `gaps_ms` before each sentence, problems list; model: sentence starts exactly on the cut = middle of the overlap; pause 380 ms shrinks to >=100 ms near the slow limit; short sentences get extra silence so the clip is not sped above 1.25; too-long sentence reported, plan stays exact). `narration.assemble_narration(..., gaps_ms=)` optional, default behaviour unchanged. `test_scene_timing.py` 36 PASS (sandbox, stub audio).
**Michele's refinement (2026-10-23, after Patch I was deployed, fe50448):** the requirement is NOT "one sentence per scene" but "when the voice NAMES a room, that room is on screen" (words synchronised with scenes, sentences free). Not every room has to be named (no time in a standard video), but when one is named, especially with a special feature, it is named at the right moment. "Poi raffiniamo le regole vedendo i risultati dei test."
**Word timing test (server, 2026-10-23, job 6e3d0d40 narration.mp3, 30.42 s):** local `faster-whisper` ("small", CPU, int8) gives a start/end for every word: 59 words, 7.7 s to listen, model loads in 1.6 s, cost zero, last word ends 30.26 s. Spelling is NOT trusted (parquet->"parche", quadro->"quadri"): the recognised words are aligned to the known text and only their times are used. The installed `av` is too old for faster-whisper's own file reader (TypeError `metadata_errors`): the audio is decoded with pydub and handed over as an array (no upgrade of `av`, which could break other things). ElevenLabs timestamps were NOT needed (ElevenLabs is also to be dropped for cost); Claude cannot listen to audio, the recogniser does.
**Simulation on the real timings of 6e3d0d40 (no cost):** that text (written for 5 s grids) would give 4 of 5 scenes outside the 0.8-1.25 speed limits (rooms 2.4 s apart, 8 s of property data before the first room). Allowed spacing between two room phrases (middle clip): 3.5-5.75 s = about 9-14 words. The method works, the old text did not follow the rule.
**Patch J (built in sandbox, NOT yet deployed, OFF by default):**
- 2026-10-23 UPDATE: Patch J deployed (fb3b876), flag ON. First real draft (312b283b) fell back (see status.md): prompt asked word positions an LLM cannot count, opening too long, two rooms in one sentence, retry blind to its own text. Patch K (sandbox only) changes the prompt to one natural flow with a duration requirement (28 s target, 32 s max, 56-66 words, hard limit 72, short opening, a room about every 11 words) and objective positive adjectives when supported by the listing. OPEN (requested 2026-10-23): adjectives derived from the PHOTO analysis (luminoso, elegante, funzionale from what the picture shows) need a new vision pass per selected photo (~6 small calls per job) feeding the narration prompt and the fact check: scope and cost to be decided, shows the previous text on retry, logs words/seconds/pace/text. Still to verify on the server: a draft that is NOT a fallback, then a real generation watched and listened to. Open: real words/s of the voice (to be read from the new log line).
- 2026-10-23 UPDATE (afternoon): Patch K deployed (b5c9a08); Patch L deployed (128ac4d): L1 text-level timing check before TTS/Whisper (`scene_script.estimate_timing_problems`, same solver, 2.2 words/s, tolerance 1.0 s) - worked on the first real draft (2320769d: two texts rejected without paying voice). L2 (job stub) still gave "Load failed" because reading the listing + vision + acceptance take ~3 min inside the request, and Michele does not want a job per refused listing. Patch M (sandbox, NOT deployed): preparation TICKETS in memory (`INTAKES`) instead of jobs; everything after the quick checks runs in the background; the job + folder are created only at the end; refused/failed = ticket only; last-room rule explained to the model (at most ~11-12 words after the first word of the last room, invitation <= 7 words); 3 attempts. Open: photo-derived adjectives (vision pass) unscoped; per-job Claude cost counter (process-wide today); tickets are lost at a restart (accepted); the textual reasons of refused listings are only visible in the page message and the log.
- 2026-10-23 UPDATE (evening): Patch M deployed (0fa06b8): tickets worked (one job only). Draft 6cb22349 still fell back: the estimate used all 3 attempts before any measured feedback. Patch N (sandbox, NOT deployed): estimate 2.05 words/s + tolerance 0.5 s, prompt rule against rooms named back to back, 7 Claude calls / 3 voiced texts / 2 estimate-only retries so the measured retry actually happens. Open: still needs a real run; if it keeps failing, next candidate is a deterministic text skeleton (fixed word budget per room) instead of free LLM text.
- 2026-10-23 UPDATE (night): Patch N deployed; draft d0492ebb still per_scene (5 rooms in 28 s do not fit). DECISION (Michele): name only 2-3 highlight rooms, not all. Patch O (sandbox, NOT deployed): `MAX_ANCHORS = 3` hard rule + prompt with highlight positions per scene. Open: real-listing verification; photo-derived adjectives still undecided.
- 2026-10-24 UPDATE: Patch O real result = still fallback (8e4856b8). DECISION (Michele): video leads, voice adapts (dubbing logic); freeze-frame/zoom unacceptable; levers = pause between blocks, tempo, plan B clip speed. Patch Q (sandbox, NOT deployed, rollback 86e51ff): 3 narration blocks of 2 scenes fitted to fixed 5 s clips. Open: real audio test of stretch_audio/assemble_blocks on the server, ONE real draft from the San Saba listing, then removal of superseded anchored code (_anchored_narration, build_anchored_prompt, estimate_timing_problems, MAX_ANCHORS, plan_timeline/gaps_ms).
- 2026-10-24 UPDATE (evening): Patch Q deployed (5c085eb): first non-fallback draft 41ae5a44, but sync wrong INSIDE blocks (topics out of order). Patch R (sandbox, NOT deployed): 2 sentences per block, one per scene, room named by its own sentence, silence between the two sentences puts sentence 2 on its cut, 5 anchors. Open from Michele (2026-10-24): (a) QC "still wrong, was it updated with Claude?" (to clarify which QC), (b) camera movement per environment in the standard video (item 71/52 not started), (c) odd pause between "metri" and "quadri" in the TTS (not investigated), (d) remove superseded anchored code after Patch R is verified.
- `scene_timing.plan_from_anchors`: ONE calculation. Anchors = time of the first word of the phrase that names a room. Preferred cut = word start - 0.35 s (picture fully visible just before the word); a cut may fall 1.0 s earlier or 0.4 s later; unnamed scenes take the space in between; all cuts are solved exactly (interval propagation) so every clip stays inside 0.8-1.25 or the plan is reported as impossible with seconds over; the video may extend up to 8 s past the voice if the text is short. Cross-fade overlap = `scene_timing.TRANSITION_SECS`, which `video_assembly` now IMPORTS (its own copy `TRANSITION_DURATION = 0.5` is gone).
- `word_align.py` (known text <-> recognised words, interpolation for mis-heard words, phrase finder), `word_timing.py` (faster-whisper wrapper, never raises, returns None -> fallback), `scene_script.build_anchored_prompt / parse_anchored / validate_free_text / build_anchor_feedback`; the per-sentence fact check was extracted into `_fact_problems` and is now used by BOTH `validate` (per-scene script) and `validate_free_text` (no duplicate).
- `listing_scraper._anchored_narration` (max 2 Claude attempts; after TTS + word timing the plan is calculated; if it is outside the limits the model is told in seconds/words what to change; any failure -> the previous modes, reason in `timeline_fallback_reason`). Switch: env `PVS_ANCHORED_TIMELINE=1` in `.env` + restart; default OFF; standard 6-scene only (premium and manual unchanged).
- Job stores `timeline` (mode anchored, targets per clip, cuts, speeds, anchors, offsets, coverage) and `timeline_fallback`, in BOTH job creators (URL and Relinx). `run_reassemble_only` (the ONE assembly path) passes `scene_target_secs` only when targets == scenes == clips; `assemble_property_video` applies `MultiplySpeed(final_duration=target)` per clip (nothing cut). Regenerating the narration clears `timeline`.
- Tests (sandbox): `test_anchor_timeline.py` 73 PASS (includes the real Whisper output of 6e3d0d40 as fixture and a 300-case random property test: no valid timeline is ever reported impossible); all other suites unchanged and passing. NOT tested in the sandbox: moviepy `MultiplySpeed` on a real clip, faster-whisper in the job flow, a real Luma video: server tests after deploy.
- Unused code kept on purpose, to decide later: `scene_timing.plan_timeline` and `narration.assemble_narration(gaps_ms=)` (Patch I, sentence-driven) are not called by production; remove or keep once the anchor method is proven.
- Found while reading `assemble_property_video`: the "+1 s tail on the last scene" (`if i == len(clips) - 1`) can never be true (it is evaluated before the clip is appended); dead code, left untouched.
- Known limits: if the user edits the scenes (adds/removes/reorders) the timeline is not applied (count check) or no longer matches the text; a rework of one scene keeps its slot (speed is recomputed from the real clip length); no automatic 7th clip (plan B still needs Michele's confirmation, not built).
**Rollback point:** production HEAD 21572d8 (Patch G).
### 78. Luma billing safeguards (2026-10-15, found, NOT started)
Luma balance reached about USD 0.40 with auto-reload ON but not firing (threshold/amount unknown, set in Luma > Billing > Auto-Reload > Configure; error code was BUDGET.EXCEEDED so check a spend cap too). Sizing: one standard video = 6 clips = USD 7.20 on direct Luma, so about 30 test listings = about USD 216. Proposed (not built): a Luma balance check like credit_monitor.py does for fal, with an alert below a threshold; set the auto-reload threshold to at least USD 10 and the amount to USD 20-30 before the Immobiliare batch.

### 79. kie.ai price comparison (2026-10-16, research only, NOT adopted, no code changed)
No Luma Ray on kie.ai (our main path has no equivalent). Veo 3.1 Fast 1080p USD 0.325 per video (our assumed fal cost about 0.50 per 5 s, from cost_tracker, not re-checked: about 35% cheaper); Veo 3.1 Quality 1.275 (assumed fal about 1.00: dearer); Veo Lite 0.175. Other looks (need a side-by-side test): Kling 3.0 about 0.07 per second, Seedance 2.5 0.085, Wan 3.0 0.04. ElevenLabs/Topaz named without price. Risks: reseller, no SLA, its own review says stability can lag first-party APIs, media kept about 14 days, HTTP 429 not queued, community support, failed jobs said to be free (confirm). The review is an affiliate article; tracker data 2026-08-05. Idea, not decided: kie.ai Veo Fast as the CHEAP fallback instead of fal Luma Ray 2 (USD 2.00 per clip); different look, banner must say so; needs a test clip, their refund/retention terms and Michele's go-ahead.

### 80. Hostinger VPS checks (2026-10-22)
Hostinger PHP-vulnerability e-mail: the server has no PHP (nginx is active, unrelated): nothing to do. Malware Scanner active and clean (89,352 files, 0 malicious); "Automatic malware removal" stays INACTIVE on purpose (a false positive could quarantine files under jobs/). Hostinger keeps weekly snapshots; our nightly jobs backup is on the SAME disk, so it does not cover a lost disk/VPS; the USD 12/month daily-backup upgrade is to reconsider before production use for Relinx. Firewall has 6 rules; ports 8001-8003 still to close (existing item).

### 81. ONE rework engine instead of three copies (2026-10-22, requested by Michele "B, piu' solido"; Patch C DEPLOYED 2041128, server restarted 2026-10-22 ~10:35, unit-tested, NOT yet run on a real rework)
Problem (architecture discipline): `run_redo_scene`, `run_redo_scenes_batch` and `run_redo_audio_only` repeated the same steps (voiceover, clip length, source photo with legacy-name migration, enhance, clip, scene status, cost record) and the first generation and the narration endpoint repeated pieces of them. Real drift found by reading, not only by values: (1) scene status looked up by scene_id while first-generation entries only have `index` -> twin entries and a stale `reject` (item 75); (2) clip length after a rework used 4-8 s rounded UP, the first generation uses 6-20 s rounded to nearest, so a scene whose voiceover needs 12 s got an 8 s clip back (only scenes with their OWN voiceover, i.e. manual jobs; URL/Relinx jobs use one continuous track and are not affected); (3) the "fold the rework into cost_actual" block existed 4 times (3 runners + the narration endpoint); (4) `run_redo_scene` (used when a scene is added) had no rework-budget bookkeeping and failed the job on a bad clip, the batch skipped the scene and reported it: two behaviours for one job.
Built: `scene_rework.py` (pure, all outside calls injected): `clip_seconds_for_audio` (the single clip-length rule, now also used by the first generation, identical result for every audio length 0.1-39.9 s, tested), `find_source_image`, `update_scene_status`, `record_rework_cost` (used by the three runners AND the narration endpoint), `redo_scenes` (the engine). In `api_server.py`: `_run_redo` is the ONE runner (lock release, budget count/begin/end, reassembly once, `_rework_after`), `run_redo_scene` / `run_redo_scenes_batch` / `run_redo_audio_only` are 1-line wrappers. Behaviour kept on purpose: add-scene stays strict (a failed clip fails the job, no budget count), batch and audio-only skip and report, audio-only never touches video, URL/Relinx scenes (no per-scene voiceover) make no TTS call.
CHANGED on purpose, for Michele to veto: rework clip length for scenes with their own voiceover now follows the first-generation rule (6-20 s) instead of 4-8 s: a rework can cost more than before for a long voiceover (longer clip) but no longer cuts the voiceover. A successful video rework sets the scene's `qc_verdict` to `pass` (before: left the stale `reject`).
Tests (sandbox, no network): test_scene_rework.py 65 PASS (clip rule vs the old first-generation rule for 399 audio lengths; cost record identical to the old block for 4 tiers x with/without `cost_actual_raw`; engine with fake TTS/video for URL-style, voiceover, batch with failures, strict, audio-only; twin repair; source checks and an undefined-name check on api_server.py); the 14 earlier suites PASS. NOT possible in the sandbox: importing api_server.py (no fastapi), so the wrappers are checked by reading the source and by a name check, not by running them. NOT run: a real rework on the server. `test_batch_redo.py` is a live integration test that spends real Luma/ElevenLabs money: not run, not part of the apply block.
Verification still to do (after deploy): one real rework of ONE scene on a finished job (cost about USD 1.20 on direct Luma): same scene count in the job's status list, scene no longer `reject`, `cost_actual` grew by the expected amount, final video reassembled. Rollback point: b5d2cdc.
Open: item 76 (price per real model) stays separate on purpose (cost accounting, needs Michele's go-ahead); `video_clip_paths` left as is (written only, never read; see item 75).


### 83. Standard video: camera movement and QC fixes requested by Michele (2026-10-25, scoped, NOT started)
Requirements, in his words/intent (confirm in plain language before any code; each new movement needs a real test clip, about USD 1.20 each, reviewed by Michele):
1. **Facade (scene 1 of every standard video): the camera must APPROACH the building, not move away.** Today outdoor -> `reveal_pullback` is a reverse dolly (item 71 point 3). Shared tables to change in one pass: `_SPACE_MAP`/`_MOVEMENT_MAP` (vision_analysis.py), `SPACE_DEFAULT_MOVEMENT` + the movement prompt tables (video_generation.py), `SPACE_DEFAULT_MOVEMENT_MAP` in ui.html (already drifted, item 52).
2. **Garden / balcony: the camera must look toward the landscape / the open view, not point at an object such as a column** (the wording of the outward direction matters, see the 2026-10-08 `step_out_onto` lesson, item 52.3).
3. **Remove reflections in mirrors and shadows** (the mirror/operator-shadow rule of items 69 and 74 point 6 exists; Michele says reflections and shadows still appear: find which clips and whether the rule reaches the standard URL path).
4. Stairs and the drone effect on roofs: PREMIUM only, later (item 71 points 1-2).
5. **Per-scene video QC is wrong in two ways (Michele 2026-10-25):** (a) it reports an INTERIOR in a clip when an exterior had already been correctly selected; (b) it reports hallucination when there is none. Open: which QC code and prompt produces these verdicts (Claude vision? Florence? a separate check?), whether it was ever updated to use Claude vision (item 11, "Agent-based final video QC"), and the false-positive rate on the existing clips (a labelled sample from Michele would be needed). Nothing investigated yet.

- 2026-10-25 UPDATE (afternoon): Patch R2 deployed (14a6e4f) but the first real draft (dd4d2b79) fell back to per_scene after 6 attempts (see status.md: false room hit on "servizi", closing block 0.365 s too long, non-JSON reply erased the feedback). Patch R3 (sandbox, 59/59, not deployed) fixes the feedback loss and the "servizi" keyword. Item 83 (QC + camera): QC finding from job 41ae5a44 (full job with video): the per-scene QC is NOT Claude - it captions first/last frame with Florence-2 and matches keywords. Scene 5 balcony rejected as "interior" (frame classed interior from words like walkway/brick wall although the space type was already outdoor/elevated); scene 2 kitchen flagged "structural hallucination" although stored first-frame captions of photo and video contain no keyword (the hit was in the last frame, whose caption is not stored); scene 3 had a REAL change (double bed -> two single beds, sliding door -> door with handle) that the QC passed. Proposed (awaiting Michele's confirmation): Claude vision compares photo + first + last frame, JSON verdict, never overrides the known space type, stores both captions; first tested read-only on existing clips (no new Luma).

- 2026-10-25 UPDATE (evening): Patch R3 deployed (01475ca); draft 633d3f36 = first real success of sentence-level block sync (details in status.md). Open decision (Michele): real generation of 633d3f36 now (~USD 7-8) vs first apply camera/QC changes of item 83 and generate once. A "reuse clips from another job" tool was considered (would save ~USD 6 on a test) but it touches job state/cost and the old clips carry the old camera prompts: not built, needs Michele's confirmation. Item 83 QC: stored captions must include BOTH first and last frame; the QC must never override the known space type.

- 2026-10-25 UPDATE (night): Michele approved the robustness test plan (levels A offline/failure injection, B battery of 15-20 real-listing drafts (cents, no Luma), C zero-cost renders with automatic audio-vs-cut check, D his review of 5 videos, E one real end-to-end ~USD 7-8 after camera/QC, F regression/duplicate sweep; gates: >=90% non-fallback within 6 attempts, median <=3, 0 room violations, drift <=0.3 s, review >=4) and the QC-with-Claude and camera requirements of item 83 exactly as written (facade = straight approach; garden/balcony = outward, eyes on the landscape; first 2 test clips on the San Saba photos 0 and 5, ~USD 2.40 per round, reviewed by him before any default changes). FLUIDITY idea (his feedback: repeated pauses make the voice less fluid): the second sentence of every block is anchored at a fixed time, so the voice waits up to 1.5 s; anchor only the sentences that name a room (max 3) and let the others flow; needs design, after QC and camera. Patch R4 (sandbox): closing invitation as its own sentence + light preview copy.

- 2026-10-25 UPDATE (night, QC): item 83 point 5 BUILT in the sandbox (see status.md "Clip QC with Claude"), not deployed. To do after deploy: (1) run `python3 qc_validate.py 41ae5a44 bd3f0f77 83ca6568` (read-only) and compare old vs new verdicts with Michele's labels: scene 2 kitchen of 41ae5a44 should pass, scene 5 balcony should pass, scene 3 bedroom (double bed -> two single beds) should be reject/flag; (2) measure the real Claude cost per clip and decide the cost accounting (estimate in cost_tracker.py still Florence-based, actual cost does not include the QC calls); (3) decide whether Haiku is accurate enough or the QC needs a stronger model.

- 2026-10-25 R5 (details in status.md): remove superseded `scene_timing.plan_blocks` (+ BLOCK_*/END_* windows) after R5 is verified on real drafts. Open: if the real battery shows the last clip at the 0.8 floor often, widen the lever (tempo up to 1.15 for the last block only) or lower the last-sentence budget; keep the best attempt (not only the last) if single failures persist; feed the REAL sentence-length distribution (battery) back into test_block_robustness.py. Level B of the test plan: 15 immobiliare.it URLs received 2026-10-25 (stored in AUTOMATION_TEST_PLAN.md).

- 2026-10-25 QC v2 (Patch X): validate prompt v2 and models on the labelled clips: 41ae5a44 s3 = defect (must be flag/reject), s2 and s5 = clean (pass), 83ca6568 s5 = shadow (reject), s1/s2 = clean (pass). Need MORE labelled clips (Michele to label from the library) before trusting any model. Then set the default QC model and the estimate constant.
- 2026-10-25 duplicates found: `USD_TO_EUR` is 0.93 in listing_scraper.py and 0.92 in cost_tracker.py (same concept, two values): consolidate (touches every cost figure: needs Michele's go-ahead).
- 2026-10-25 spoken length: the block planner counts WRITTEN words (2.1 words/s) while numbers/abbreviations are spoken longer ("mq. 60" = "metri quadri sessanta"); measure on the URL battery and estimate in spoken words (expand digits/abbreviations) in the last-sentence budget and prompt.
- 2026-10-25 whole project still on Haiku 4.5 (claude-haiku-4-5-20251001); Haiku 5.5 is priced 10x lower per token: test narration/JSON compliance on the battery before changing `listing_scraper.MODEL`.

## 2026-10-25 - Spoken units / abbreviations (Patch Y, sandbox-tested, not deployed)
- Done in Patch Y: "mq"/"m2"/"m²"/"metri quadrati" -> "metri quadri" in `voice_generation.spoken_units` plus `scene_script.NUMBERS_RULE`.
- Open: (a) expand other abbreviations/numbers the same way (c.a., P.T., ordinals, "3000" read as a number) in the same function; (b) make the sentence-length estimate count spoken words (uses the same expansion) so the last-sentence budget is accurate; (c) check on a real draft that no pause appears after the unit.

- 2026-10-25 (late) CORRECTION: the labelled set of the QC item above was wrong for 41ae5a44 s3 (it is one bed reflected in a mirror, NOT a defect). Corrected labels: 41ae5a44 s0-s5 all clean; 83ca6568 s0 = invented street (real defect), s5 = shadow (real), s1-s4 clean. Next: apply Patch Z (mirror rule, max_tokens 1200), re-run the 3-model comparison, then decide the default model (data so far favours Sonnet 5.5 for fewer false rejects; cost about EUR 0.054 per video) and update CLIP_QC_EST_EUR_PER_CLIP. Candidate (not built): Haiku first, Sonnet only as second opinion on flag/reject. Need more labelled clips from Michele, especially REAL defects (only 2 so far).

- 2026-10-25 (late) DECISION: QC model = Sonnet 5.5 (Patch AA). Open: re-measure false reject/flag rate on the first real jobs; collect more REAL defect clips (only 2 labelled); consider Haiku 5.5 (about 12x cheaper) once its answers are reliably valid (needs max_tokens > 1200 or shorter inventory).

## 2026-10-26 - Camera + mirror plan (approved by Michele, test round approved) and narration language check
- Camera plan: (1) facade -> `approach_facade`; (2) garden/pool/courtyard (room garden, pool, other_exterior) -> `outward_view`, balcony/terrace -> `outward_view` instead of step_out_onto; (3) mirror/large glass facing the camera -> almost static `subtle_rotate` + `_LUMA_MIRROR_RULE`. Adopt (change defaults in ONE table, derived everywhere) only after Michele reviews the 3 test clips (camera_test_clips.py --go, ~USD 3.60/round). Open: movement per ROOM (facade vs garden), today both map to space `outdoor` -> `reveal_pullback`.
- Mirror recognition in the photo analysis (ROOM_PROMPT): add `reflective_surface: none|small|large` (mirror, mirrored wardrobe, glass door seen frontally); a mirror counts as a flat wall for depth, never as another room; pass the value to the Luma prompt and to the QC as known context. Not built.
- Consolidate the 3 movement tables into one source (video_generation.SPACE_DEFAULT_MOVEMENT) with a test that the UI mirror equals it. Not built (needs Michele's go-ahead for touching the shared path).
- PROPOSED (needs Michele's OK, not built): narration language check inside the generation loop: after validate_blocks passes, one cheap Claude call (Haiku) lists misspelled/ungrammatical Italian words with the fix; any finding goes back to the model as feedback like the room-word check (so timing is recomputed). Optional deterministic second layer: Italian dictionary check. Alternative: Sonnet for the narration (about 7x the narration cost).

- 2026-10-26 Patch AC (language check) built in the sandbox, see status.md. To do after deploy: (1) run the read-only validator on the stored narrations of the last drafts (expect "garantono" flagged on 7ff8ec4b, measure false positives on the others); (2) after the next real drafts, look at the log lines "Italian check:" to see how often it fires; (3) optional second layer: a deterministic Italian dictionary check; (4) re-check the rewrites of the single-text correction pass and the tighten pass.


### 2026-10-26 (sera) - Patch AD: Italian check now finds unknown words with a dictionary (replaces the detection of Patch AC)
- MEASURED on the server with real texts (blocks 114-118): the whole-text proofreader of Patch AC did NOT find "garantono" in draft 7ff8ec4b, with Haiku 4.5 (also proposed a wrong "contatta"->"contattare" on c4cbba23) and with Sonnet 5.5 (no error reported on any of 10 texts). Cause 1: the parser rejected a reply that showed two JSON blocks (checked=False on 7ff8ec4b). Cause 2 (the real one): asking a model to find a typo in a fluent text does not work.
- Fix: pyspellchecker (Italian, 120k words, new line in requirements.txt) lists the words it does not know (7ff8ec4b: abitativa, contatta, dotazioni, garantono, immobiliare, saba, terrazzato; 4-8 per text, mostly noise); words of the listing / address / agency name and 1-2 letter words are dropped; Claude (same Haiku call, max_tokens 600) judges ONLY those named words. No unknown word = no Claude call. After a fix the re-check asks only about words not already judged fine. Parser now takes the LAST {"errors": [...]} object. Without the package installed it falls back to the old whole-text proofreading (logged).
- Limits: a typo that is itself a real word, and grammar (agreement, missing verb), are not found. Example NOT solved: the closing of 7ff8ec4b "Un giardino terrazzato di 60 metri quadri, contatta Gallo Immobiliare" is a sentence fragment; no spelling check sees it.
- Tests (sandbox): test_italian_check 30/30 (D1-D11 new), all narration suites also PASS with a fake dictionary that flags every word (worst case). NOT RUN: the new detection on real texts (validator block), a real draft after deploy.
- 2026-10-26 (sera, block 128 on the server): the prompt rule of Patch AE did NOT stop "contatta" -> "contatti" on c4cbba23 (a correct word changed by the model). Michele: "contatta" is fine. Patch AF: (1) deterministic guard in italian_check._inflection_only: a correction that only swaps the final vowel or adds / removes a 2-3 letter ending is ignored (choice of form, not a typo); real typos and a missing accent still corrected (tests D13/D14); (2) blocks mode: the SAVED narration_text now shows the closing as its own sentence ("..., contatta X." -> "... . Contatta X."), as the voice already received it since Patch R4 - only the returned string changes, timeline blocks / audio / sync unchanged (tests C4, C20). NOT changed: the single-text and per-scene-script paths still keep the comma in the closing and send no extra pause (changing the sentence count there would move the sentence-to-scene sync; to decide with Michele). NOT re-measured on the server yet.

### 2026-10-26 (sera) - Patch AG: ONE camera-movement table (camera_plan.py) + the approved camera movements become the defaults
- Michele chose full consolidation (option A). ROLLBACK POINT: commit 6485919 (deployed, restarted 18:35). Touches the main generation path (movement chosen for every scene), so verified with a real flow test (photo -> analysis -> scene -> Luma prompt, fake providers, zero cost) and not only unit tests.
- FOUND: the table existed in FOUR copies, already drifted: video_generation.SPACE_DEFAULT_MOVEMENT, vision_analysis._MOVEMENT_MAP (the one every URL draft really used: it overrides the scraper's after the photo analysis), listing_scraper._CATEGORY_TO_POV_MOVEMENT (outdoor = walk_toward) and the mirror in ui.html. Drift: "medium" was walk_in_gentle in video_generation/ui.html but walk_in_explore in vision_analysis. Also the scraper's fallback "gentle_arc" is not a real movement (the July 10 bug again).
- NOW: camera_plan.py holds SPACE_DEFAULT_MOVEMENT, ROOM_MOVEMENT, CATEGORY_MOVEMENT and movement_for(space, depth, room). The four users read it (same object, not a copy); ui.html keeps a mirror checked by test_camera_plan.py (T4); every movement named is checked against the UI list (T6) and the Luma prompt tokens (T7); a unit test lists the exact differences from before (D1-D4) and a source scan fails if a literal space->movement table reappears (N1).
- BEHAVIOUR CHANGES (the only ones): facade (room building_exterior, scraper category exterior, UI space "outdoor") -> approach_facade; garden / pool / other exterior / balcony / terrace (scraper category outdoor, UI space "elevated") -> outward_view; medium interiors -> walk_in_explore everywhere (the value URL jobs already got; the manual UI used walk_in_gentle - Michele to say if he wants gentle back); scraper fallback gentle_arc -> walk_in_explore. UI: two new options with Italian labels; reveal_pullback stays selectable but is labelled "sconsigliato" (it is a REVERSE dolly and invented a street in job 83ca6568).
- Drafts already created keep the movements they were created with (stored per scene at draft time): b13657de etc. need a NEW draft to get the new movements.
- NOT DONE: mirror recognition (reflective_surface) in the photo analysis and the large-mirror movement (separate package); the Florence fallback (no room known) gives "approach_facade" for any outdoor photo; vision_analysis._SPACE_CAMERA is a different, legacy concept (camera hints) and was left alone; eco-tier tables (_KLING/_VEO/depth_renderer) have no entry for the two new movements and fall back safely (.get with walk_in_explore / safe default).
- Tests (sandbox): test_camera_plan 20/20 (new), test_room_recognition 31/31 (4 expected values updated), test_camera_candidates 8/8 (C4 updated); all other suites unchanged and PASS, with and without the dictionary. NOT RUN: on the server, a new draft + one real generation (needs Michele's OK, about USD 7.2 + Sonnet QC about EUR 0.06).

### 2026-10-26 (after AH) open items from the 6dddfd66 review
- Luma fidelity: clip invents elements (dining chair) and leaves the space of the photo. Ideas: stronger prompt wording; end keyframe = crop of the photo. Needs a budgeted test on the living-room scene (EUR ~1.1-1.84/clip). Decision: Michele's budget approval pending.
- Job total: price each Luma clip by the real model used (clip_provenance, direct USD 1.20) instead of fal USD 2.00. Cost logic: needs Michele's explicit OK before code.
- Verbless sentences: VERB_RULE (prompt) is in AH; an automatic check (LLM on stored texts) is NOT built; measure first.
- Download endpoint has its own copy of the range-serving code (now only that one remains besides `_serve_mp4_file`): consolidate later.
- Preview cache `jobs/<id>/preview_cache/` is never cleaned (small); check against the `/diagnostics` auto-cleanup rule before adding any cleanup.

### 2026-10-26 Luma fidelity experiments (budget EUR 10 max, Michele)
- Goal: clip must not leave the space of the photo or invent items (dining chair on 6dddfd66 living room). Candidates: (1) stronger prompt wording; (2) end keyframe = crop of the photo. Test on ONE scene, 1-2 clips per variant (~EUR 1.1 each direct), stop at EUR 10 total; report cost after each run. Not started.
- (2026-10-26 AK) End-frame experiments: plan = same scene, variants base / strict prompt / endframe, then a second scene type; judge: no invented items, stays inside the photo, motion looks like a camera move not a digital zoom, price. Production switch (PVS_END_FRAME or UI option) only after Michele sees the clips.

## 2026-10-27 - anchor / camera direction (from the first full job 26d7a774)
- [open] Re-test the criteria v2 on a real job (cost about EUR 6.6): check that anchors are far, central, fixed and worth seeing, and that no door/fixture/railing is chosen.
- [open] Facade (approach_facade) is static: no camera move at all. Decide a movement for facades that cannot invent (anchor = the entrance / the building centre?), test.
- [open] Bedroom (walk_in_gentle) drifts toward a mirrored wardrobe: wire the mirror flag (reflective_surface) into the generation call, or test an anchor-based lateral/arc move whose anchor is never a mirror.
- [open] Outdoor/balcony: the anchor must be the distant view; if Claude answers a near object the filter drops it (today's outward_view text).
- [open] Clip QC with the anchor ("the camera should have moved toward X; is X closer and nothing new?").
- [open] Manual UI path does not carry the anchor (scenes created by hand keep today's movement).
- [open] Cost: the UI estimate is still a third copy of the backend rates (now equal, test-guarded); consider an endpoint that returns the estimate.
- [open] Preview of scene 5 did not start in the QC approval screen of job 26d7a774: diagnose preview_cache.
- [open 2026-10-27] Photo selection: check on real jobs that the bedroom pick now shows a bed directly; consider checking single-candidate categories and a pool larger than 6; empty apartments rely on page description.
- [open 2026-10-27] Fallback target (balcony/glass door in the centre) when no anchor: decide after the multi-property test.
- [open 2026-10-27] Multi-property test run to reach "good enough": several listings with different characteristics (furnished, empty, no balcony, villa, studio), review each clip.
- [open 2026-10-27] subtle_rotate leaves the first frame in bathrooms (villa e1dccbd4 scene 4): replace with a short anchor push-in when an anchor exists (test one clip first, about EUR 1.10).
- [open 2026-10-27] Selection backfill: when a category is missing the second photo comes from "exterior" first (two facades). Prefer an interior/view photo; needs the order of the backfill in select_photos_for_scene_count / premium.
- [open 2026-10-27] Premium: entrance/hall and stairs scenes (standard excludes them); photos labelled living but classified as hall are now dropped from standard.
- [open 2026-10-27] Narration single_text fallback is still forced onto the scene grid (long gaps, 0.16 s above the 32 s limit); decide whether it should be a plain continuous track.
- [open 2026-10-27] Re-run the villa-type listing (no sale/rent word) to confirm the per-scene / anchored mode now passes.

### AX - 2026-10-27 - testing strategy and open items
- Strategy: golden set of real listings checked at draft stage (cents), movement x room-type clip matrix only when camera rules change (about EUR 1.10 per clip), 2-3 full jobs per release as acceptance. Add one line to golden_listings.txt for every new listing type that shows a problem.
- TODO: temperature=0 (approved); outdoor window-view scene must use outward_view; backfill order must not give a second facade; UI wrong-job status and QC panels; UI costs; Generated with AI label; run-all-tests script; inspect hall check on empty flat c9099c46 scenes 0-1.

### 61 update 2026-10-27: label image replaced (see status AY). OPEN: check it on a real video, bright and dark walls; install Poppins or choose a font; decide darker grey if illegible on bright walls; check whether a second watermark copy exists in the reassemble path.

### AZ 2026-10-27: TTS cost rate by provider (OPEN, to confirm): one rate per TTS_PROVIDER used by cost_tracker (3 places) and the UI estimate; Google Chirp 3 HD USD 30 per 1M characters. Also: remove or fix immobiliare_it_claude.py (duplicate extractor).

2026-10-27 OPEN: job 9615333c, Luma invented a second foreground palm during a walk_in_explore push-in and changed the room. Clip QC returned reject (correct). Prevention not built: (1) A/B prompt test about 2.2 EUR, needs approval; (2) room analysis flag for large foreground vegetation near the camera path. Also open: label size, hall check protection by page caption, single infra forecast number.

2026-10-27 plant test, job 9615333c scene 0: variant still generated (1.10 EUR), result to be judged by Michele on the clip; no prompt change made in production yet. Infra cost is now read from the server (see BB in status.md). Open: decide whether tests count in the rolling job count; label size to verify on a real frame.

2026-10-27 label width 420 accepted for now by Michele on one real frame; darker grey only if it proves too faint. Plant test: the still clip showed no palm but a flat 2D movement, judged unusable by Michele; photo used by the clip being checked; target variant not run yet (1.20 EUR left of the 10 EUR cap).

2026-10-27 foreground risk rule deployed (see BD in status.md). Open: golden set run to count how often the flag fires; if it fires on many scenes decide whether to tighten the question wording; one clip is the only video evidence; label contrast unverified.

2026-10-28 DECISION: launch scope limited to reliable apartment types, empty apartments excluded if not reliable (see PRODUCT DECISION in status.md); detection method and partner-API reply to be scoped. Room recognition = label first, vision as fallback; open question: apply the same rule to the exterior/outdoor check. Open bug: vuoto draft voice 24.96 s below the 26 s floor (per_scene mode).


## 2026-10-28 — Launch scope v1 (draft) and the furnished question
- Draft scope: apartments including monolocali; villas and lofts stay in the pipeline but are not promised; listing photos must meet the acceptance rule (provisional minimum 12 photos, required rooms not yet implemented); room labels from the feed first, Claude vision only when the label is missing or other.
- Furnished requirement: SUSPENDED to measure-only on 2026-10-28. Reason: Michele estimates at least half of GIAL sale listings are empty, so rejecting them would remove most of the pilot feed. The gate stays in the code and is switched by PVS_FURNISHED_ENFORCE.
- To decide with data: (1) share of empty listings in the GIAL feed, measured with the measure-only field furnished_status; (2) one paid test video on an empty listing now free of the stairs bug (about EUR 6.6); then keep empty flats in, or enforce and tell the client up front.
- Relinx spec note: failure_code unfurnished and the message Annuncio non supportato: appartamento non arredato only appear when enforcement is on.
- Open: a posteriori failure policy (notify, hold for review, try again, close as not feasible); partner API reply text; exterior/outdoor label-first question; step_out_onto in production; temperature 0 for judgment calls; draft_check fix for refused drafts; gitignore for *.bak_*.


## 2026-10-28 — scene facts: open items
- Not done: second length pass in the per-scene fallback (option 1 of the earlier proposal); deferred because the facts fixed the vuoto case. Revisit if a thin listing still falls back below 26 s.
- Tighten: view facts should say what is seen (alberi, edifici, cielo), not what place it is (piazza, cortile); add more materials to the banned words (cemento, pietra, mattoni).
- Consider adding material stems (terracott, cotto, graniglia) to the validator feature list in scene_script so a material that is in neither the listing nor the facts is rejected.
- Larger sample before calling it stable (more listings, repeated runs); measure the cost of the facts call on its own; decide if a stronger vision model is worth it.
- Show scene_facts in the review UI so a person can compare them with the photos.


## 2026-10-28 — decisions and open items after the scene facts
- Decision for Michele: accept or reject curato nei dettagli and similar emphasis when the listing does not say it (stem curat). Today it is accepted.
- Facts: the cheapest vision model still describes views loosely (vista luminosa); consider a stronger model once the cost of the call is measured on its own.
- Next area: partner error paths on the fake instance (port 8001, faults.json): not enough photos, narration failure, clip failure with the fallback off, provider quota. Check the four invariants of the test plan on each.

## 2026-10-28 (sera) — difetti del primo video a pagamento e punti aperti
- P1 (requisito concordato con Michele, NON costruito): un job con clip fallite non assembla mai parzialmente. Si ferma in revisione con l'elenco delle scene fallite e le scelte; una guardia all'assemblaggio rifiuta una clip mancante. Niente fermo-immagine (non accettabile). Test: clip fallita -> stato visibile, nessuna scena persa in silenzio.
- P2 (concordato, NON costruito): dopo il tetto di 300 s di Luma continuare a seguire la STESSA generazione (fino a 900 s) invece di abbandonarla; registrare l'id; il costo reale deve includere le generazioni perse/fatturate.
- P3 (concordato, NON costruito): movimento di default per spazio esterno non riconosciuto = minimo/lento (quasi fermo o lento verso un'ancora); approach_facade solo per la vera prima facciata.
- P4 (concordato, NON costruito): viste aeree/drone e monumenti non visti dall'immobile non contano come spazio esterno privato ne' come scena di chiusura (prompt del classificatore).
- Aperto: foto senza etichetta: la regola "living solo con divano" del prompt del classificatore manda le stanze vuote in "other". Irrilevante finche' Relinx invia le etichette; rischio per altre fonti.
- Aperto: chiedere a Relinx conferma di etichette e una sola versione per foto nell'API, risoluzione degli originali, se arrivano mai duplicati.
- Aperto: limite voce 26-32 s senza tolleranza (32.008 s fallisce); errori di plurale (camere per una camera) non intercettati dal validatore; frasi riempitive quando l'annuncio e' scarno; fallback per_scene senza controllo di lunghezza.
- Aperto: confronto Luma vs altri modelli su 2-3 foto problematiche (facciata con alberi, ecc.), circa 8-12 EUR, DOPO P1-P4.
- Aperto: riconciliare la fattura Luma con cost_actual (le chiamate perse sono fatturate).
- Aperto: backup dei job: conservare per capacita' invece che 30 giorni (prima leggere backup_jobs.sh e le dimensioni degli archivi).
- Aperto: batch immobiliare: 6 annunci non ancora creati (limite 5 job/ora per IP); video completi su d8ba3cf0 e sulla bozza vuota eed70d53 in attesa di P1-P4.
- Aperto: rilevamento duplicati per contenuto; test_partner_errors (W2/W3); decisione sullo stem `curat`; criterio arredato solo in misura (PVS_FURNISHED_ENFORCE=0).

## 2026-10-28 (sera, aggiornamento) — P1-P4 costruiti, NON verificati su video reale
- P1, P2, P3, P4 sono nel codice (dettagli in status.md BJ) e provati solo con test e risposte finte. Restano aperti finche' un video a pagamento non li conferma: prossimo passo = un video reale (d8ba3cf0), poi controllo di cost_actual contro Luma.
- Aperto (nuovo): se Luma fattura una generazione in stato "failed", oggi non e' contata; verificare sull'estratto conto.
- Aperto (nuovo): un job con fallback fal attivo che passa a fal dopo un timeout Luma paga due chiamate e la prima non e' contata (in produzione FAL_FALLBACK_ENABLED=false, quindi caso non attivo).
- Aperto: il minimo per un esterno non riconosciuto e' subtle_rotate; se fosse ancora poco curato, valutare un lento avvicinamento a un'ancora (PVS_ANCHOR) dopo il confronto con altri modelli.


## BK — 2026-10-29 — voci aperte emerse dalla causa radice dell'albero sbavato
- Calibrare il giudizio di qualita' Claude vision (measure-only) sulle foto reali: confrontare i verdetti salvati in selection_report.photo_quality con la qualita' dei clip; solo dopo, valutare PVS_QUALITY_ENFORCE=1. Prerequisito per scartare: sostituire una foto scartata con un'altra candidata della stessa categoria (oggi la scena resterebbe corta). Soglia 800 px (lato lungo) e' una scelta mia, da confermare.
- Upscale aura-sr: provare un job GIAL completo con upscale_images=False e confrontarlo coi video gia' fatti; poi decidere il default. Il flag e' oggi fisso a True alla creazione dei job da URL e partner (api_server): da rendere configurabile per la prova.
- Rimozione watermark per le foto da scraping: la nostra rimozione sbava le zone coperte (albero di cc33f8af). Da cercare un metodo migliore o accettare il watermark visibile solo in prova; non toccare il percorso API.
- Correzione luce: sposta i colori (ulivo verso il blu). Da migliorare piu' avanti; per ora resta.
- Percorso partner: in caso di foto insufficienti il job_dir viene cancellato con shutil.rmtree (api_server, flusso partner), mentre nel percorso da URL la patch L/M non cancella piu' nulla sotto jobs/. Divergenza tra i due percorsi: da allineare (decisione di Michele sul rischio).
- Pannello QC: numerazione scene 0-based contro elenco 1-based.
- Rifai: la rimozione watermark nel Rifai non riusa il file della prima generazione (nome per posizione, rischio scena spostata): puo' costare una seconda rimozione. Possibile ottimizzazione solo con un controllo certo che la foto sia la stessa.
- Filtro foto di Relinx/GIAL: lo scarto delle copie con bande esiste solo nello strumento di prova (relinx_pilot_check); il percorso API reale riceve foto pulite (verificato su cc2aead8), nessuna regola equivalente li' per scelta.


## BL — 2026-10-29 (pomeriggio) — voci aperte
- Motivo del fallimento esposto al cliente/partner: GET /v1/videos/{id} e il webhook "failed" portano solo lo stato; serve un campo con codice e frase leggibile (es. foto insufficienti per qualita'). Cambio al contratto API (campo opzionale, compatibile): in attesa di OK di Michele (lingua, nome del campo, da dire a Relinx).
- Calibrazione del giudice di qualita' sulle foto di tutti i job (Claude reale, pochi centesimi per circa un centinaio di foto uniche): vedere quali verdetti escono e confrontarli a occhio con le foto. In attesa di OK di spesa.
- Foto cattiva scartata nella selezione = meno candidate; se il filtro dovesse scartare troppo, si riduce con PVS_QUALITY_ENFORCE=0 senza cambiare codice.
- Prova senza upscale su un annuncio GIAL reale (1307, attico 110 mq, Albano): serve rendere configurabile il flag upscale_images alla creazione del job (oggi fisso a True per URL e partner). Preparare dopo questo deploy.


## BM — 2026-10-29 (sera) — voci aperte
- Comunicare a Relinx i due nuovi campi (failure_code, failure_message) con l'elenco dei codici; il messaggio di "unfurnished" e' in italiano mentre gli altri sono in inglese: decidere la lingua dei messaggi pubblici.
- Calibrazione del giudice: lanciare prima la simulazione (nessuna spesa), poi --run --max ~120 con tetto, guardare i fogli di miniature insieme a Michele. Nota: il giudice usa Haiku 4.5 (il modello economico); se i verdetti sono deboli, provare un modello piu' forte solo per questo giudizio.
- Prova GIAL 1307 con upscale spento: avviare l'istanza di prova 8002 con PVS_UPSCALE_DEFAULT=0 e lanciare l'annuncio con relinx_pilot_check; confrontare con i video gia' fatti. Nessuna spesa reale senza OK di Michele.


## BN — 2026-10-29 (sera) — voci aperte
- Lanciare la prova di controllo (--degrade-test 6 --run, circa 0.03 EUR, 24 chiamate) e leggere i risultati con Michele; solo se le copie peggiorate sono riconosciute e gli originali non danno falsi allarmi, riattivare PVS_QUALITY_ENFORCE (rimuovere la riga =0 dal .env) per soft/blocky.
- Rivedere con Michele il ruolo di portal/agency dopo il lavoro reale GIAL (provvisorio). Il prompt del RANKING penalizza ancora il watermark sul soggetto: coerenza da decidere.
- Il test sulle foto di job passati non contiene foto cattive vere: raccogliere esempi reali di foto sfocate/a blocchi (da annunci futuri) per una calibrazione piu' onesta.


## BO — 2026-10-29 (sera) — voci aperte
- Rilanciare la prova di controllo con il nuovo prompt (stesse foto, circa 0.033 EUR). Soglia per riattivare lo scarto (proposta, da confermare con Michele): copie peggiorate riconosciute in blocco >= 16 su 18 e 0 falsi allarmi sui 6 originali. Se la pixelazione resta invisibile al giudice: provare un modello piu' forte solo per questo giudizio (costo da stimare).


## BP — 2026-10-29 (sera) — voci aperte
- Confrontare altri modelli come giudice con la stessa prova (--model claude-haiku-5-5, poi claude-sonnet-5-5 se serve): scegliere il modello solo se supera la soglia (16/18 e 0 falsi allarmi su 6). Usare un modello diverso in produzione per il solo giudice richiede un costo per modello nel contatore Claude (oggi un solo prezzo, quello di MODEL): da fare PRIMA di cambiare il modello del giudice, altrimenti il costo mostrato sarebbe sbagliato.


## BQ — 2026-10-29 (sera) — voci aperte
- Rilanciare la prova con la riga ANSWER su tre modelli: claude-haiku-4-5-20251001 (produzione), claude-haiku-5-5, claude-sonnet-5-5 (costo totale stimato circa 0.13 EUR). Se solo un modello non-default supera la soglia: prima il conteggio del costo per modello, poi il cambio.
- Lettura troppo permissiva del JPEG a blocchi da parte di Sonnet: se resta dopo la riga ANSWER, rafforzare la definizione di "blocky" (banding o blocchi visibili al ritaglio a 100% anche se lievi) e ripetere la prova, controllando i falsi allarmi sugli originali.


## BR — 2026-10-29 (sera) — voci aperte
- Rieseguire la prova di controllo con il codice a due modelli (python3 calibrate_quality.py --degrade-test 6 --run --cap 0.15, circa 0.05 EUR): attesi 18/18 e 0 falsi allarmi; se confermato, proporre a Michele di togliere PVS_QUALITY_ENFORCE=0 dal .env (riattiva lo scarto di soft/blocky).
- Controllare il costo dei calcoli Claude di vision_analysis.py: chiama ls._track_claude(resp) (conteggio al prezzo del modello predefinito) E somma il proprio costo per use_model in usage_out: possibile doppio conteggio o prezzo sbagliato (non toccato, solo segnalato).
- Provare altre foto reali cattive quando capitano, per allargare il campione (oggi 6 foto con danni sintetici).


## BS — 2026-10-29 (sera) — voci aperte
- Lanciare python3 calibrate_quality.py --blockiness (gratuito) e leggere la distribuzione sulle 101 foto vere: fissare PVS_BLOCKINESS_MAX tra le foto vere e le copie a blocchi (la 5f44c77a deve risultare sopra il limite, nessuna foto vera buona sopra).
- Michele guarda i 12 "soft" delle 101 foto vere: se sono davvero sfocati il giudice e' affidabile sulla sfocatura; se alcuni sono buoni, valutare di far scartare solo se i DUE modelli concordano, accettando di perdere recall.
- Poi: ripetere la prova di controllo (--degrade-test 6 --run, circa 0.05 EUR) e, se la copia 5f44c77a viene presa e i falsi allarmi restano zero, proporre a Michele di togliere PVS_QUALITY_ENFORCE=0.


## 2026-10-29 (BT) - Quality judge: next steps after p14
- Rerun control test (~0.05 EUR, needs OK): criterion >=16/18 recognised and 0 false alarms on originals; then decide on removing PVS_QUALITY_ENFORCE=0.
- Michele to check the 12 real photos flagged 'soft' (real_sheet_soft_1.jpg) -> real false-alarm rate.
- Tell Relinx about failure_code / failure_message (language of messages to decide).
- GIAL 1307 with upscale off: not run.


## 2026-10-29 (BU) - Open after p15
- Rerun the 64 test-instance photos with the fix; if false alarms are gone, switch enforcement on again and run 1307 end to end (upscale off).
- Band detector (relinx_pilot_check._content_box): found bands on 25 of 25 photos of the 1307 page, Michele sees none on the site. Check per photo (size, content box).
- Batch of GIAL listings with report and links to the videos; then e2e automation, parallel runs, live report (to be scoped).


## 2026-10-30 (BW) - NEXT MILESTONE (Concurrency + Operator Dashboard): requirements refined by Michele
This REFINES the existing "NEXT MILESTONE - Concurrency + Operator Dashboard" entry and its "Dashboard design principles"; it is not a second feature. One shared queue for all sources, no separate path for API jobs.
Decided 2026-10-30:
1. Goal: a system that manages the queue of API requests on its own. Michele watches ONE live screen.
2. Parallel jobs: configurable ceiling (not a fixed number). Luma is the suspected bottleneck; the real fal/Luma/ElevenLabs concurrency limits are NOT yet measured. Start low, raise by test; on a provider rate-limit answer, back off and retry, never fail the job for that.
3. Approval levels, chosen from the dashboard: L0 every job waits for Michele (as today); L1 jobs start by themselves unless flagged (QC risk, over threshold, unfurnished, few photos); L2 autonomous, only errors and escalations reach Michele. Start at L0 and loosen step by step. The approvals are temporary scaffolding to be removed as trust is earned.
4. Spend limits: per job and per day, configurable from the dashboard (starting daily ceiling EUR 50). When a limit is reached the queue PAUSES and asks Michele to approve raising the threshold; it does not return an error to the partner and does not drop the job.
5. QC and hallucination risk in autonomous mode: (a) automatic rework within limits (attempts and cost), (b) if the risk stays, flag the risk to the customer, (c) if rework does not work yet, escalate to Michele. Rework automation comes AFTER the QC has been validated on 4-5 more listings; those validations are part of the normal test runs (Relinx API listings), not separate runs.
6. Live dashboard (single screen): queue and state of every job, items needing action (approvals, flags, errors) with click-through actions, cost situation (per job, per day, vs thresholds), infrastructure and model health, and the controls for approval level and thresholds. Notifications appear on this screen.
7. Maintenance and checks that come out of the FMEA run inside the automation: infrastructure (disk, memory, services, backup freshness, certificate expiry), provider balances, model availability and behaviour (periodic judge calibration control test), stuck-job watchdog. Anything the automation cannot handle becomes a notification on the dashboard.
8. Security note: the access key of the UI/app is 7 characters; settings changed from the dashboard (thresholds, approval level) need a stronger key before this goes live.
Open: real provider concurrency limits; where the dashboard lives (inside the app behind the key vs separate page); how a risk flag to the customer is worded and delivered through the partner API; language of failure messages (unfurnished message is Italian, others English).
## 2026-10-30 (BW) - Narration is generic (Michele, after watching 1337 and 1290)
Phrases read as generic, not specific to the flat. Not yet analysed: need the saved narration text and the listing description of one job to see whether the facts are missing or ignored. Related: scene facts feature (colours only, no materials, no place names).
## 2026-10-30 (BW) - Rental listings (affitto) never tested
GIAL has 10 rentals (2 residential: 1251 Albano 170 mq, 1321 Marino 90 mq). The pipeline has not been tested on a rental: price per month, wording "in affitto", contract type field in the Relinx API (asked in the message to Relinx). Risk: a rental narrated as a sale.


## 2026-10-30 (BX) - Parameters for the dashboard (NEXT MILESTONE)
- Partner limit per agency per 24h (PVS_PARTNER_AGENCY_LIMIT_24H now; 2 at launch, higher for the pilot): to be editable from the dashboard.
- Notifications: the mobile push already exists (ntfy via maintenance_scheduler.send_notification, same call as the email). The dashboard must reuse that single path, no second notification system.
- The test instance (port 8002) listens on 127.0.0.1 only (start_test.sh), so its screen cannot be opened from outside by design. Michele wants to see test jobs: solve inside the dashboard (a test-instance view) instead of opening the port.
- New-job email: mark jobs from the test instance or with a T- external_ref as [TEST].


## 2026-10-30 (BY) - Video library: open points
- Reuse rules still to decide with Michele: which videos may be handed over to the agency (voice before the GIAL pronunciation fix, test with page copies of photos), expiry of listings that are sold, labelling.
- Add the library folder to the nightly backup; show the library in the dashboard (agency view, review buttons, publish link).
- Classification is by agency name; sale/rent and zone are not fields yet.

### 2026-10-30 - Fotogramma finale "regista" (end frame) per Luma [SCOPED, sperimentale, NON costruito in produzione]
- Obiettivo: eliminare alla radice le allucinazioni/animazioni di Luma (tenda fantasma, secondo rubinetto) e l'accelerazione, con affidabilita' massima; il rework passa dalle clip (circa 1.1 EUR) ai fotogrammi (circa 0.08 USD).
- Metodo (direzione approvata da Michele): per ogni scena Claude (visione) decide il bersaglio (fisso, lontano, nel terzo centrale; mai porte/tende/specchi/schermi/persone/piante/acqua/sanitari) e la scala in base a profondita' e carattere della stanza (non in metri); Nano Banana 2 (fal-ai/nano-banana-2/edit) disegna il fotogramma finale a partire dal PRIMO FOTOGRAMMA REALE (enhanced_lit), colori allineati; controllo Claude + controllo geometrico (scala >= 1.2, punto di espansione <= 0.2 dal centro, rotazione <= 2.5 gradi, dentro >= 0.97: soglie PROPOSTE); max 3 tentativi; poi Luma con start_frame + end_frame e prompt breve in positivo; poi il QC clip esistente. Il ritaglio come fotogramma finale e' ESCLUSO (zoom 2D, Michele).
- Decisioni e perche': uni-1 scartato (upscaling 2784x1504, meno contrasto); Nano Banana 2 provvisorio (Pro simile, costo doppio); generazione via fal (stessa chiave gia' in uso), in produzione si puo' aggirare fal (Google diretto circa 15% in meno ma serve una nuova chiave; uni-1 solo se migliora); il fotogramma intermedio (video.keyframes) solo se l'accelerazione resta (bagno 2.42).
- Architettura (sweep fatto sul codice): `_generate_luma_direct` accetta gia' end_frame_url; end_frame.py + PVS_END_FRAME (coppia di ritagli, spenta di default) e' un SECONDO percorso per lo stesso slot: va sostituito/ritirato, non affiancato. L'analisi anchor (vision_analysis.analyse_input) e' una sola: il regista riusa camera_plan.ANCHOR_UNSAFE_STEMS per la sicurezza dei bersagli.
- Aperto: (1) batteria di validazione con criteri fissati prima (nessun elemento nuovo, scala >= 1.2, espansione <= 0.2, ultimo/primo secondo < 1.5, QC clip ok) su 6 scene del 1312 + un secondo annuncio, circa 7 EUR di clip per annuncio, DA APPROVARE; (2) tende reali statiche in inquadratura: provare apposta; (3) cosa fare dopo 3 tentativi falliti (proposta: comportamento attuale con segnalazione al QC, mai in silenzio); (4) prompt di produzione con circa 15 negazioni: riscrittura in positivo da testare a parte; (5) registrare per ogni clip prompt esatto, generation id e X-Request-Id; (6) mail a Luma (bozza pronta, non inviata); (7) costo per video con fotogrammi (stima +0.5-1 EUR, da misurare); (8) integrazione nella pipeline dietro flag: piano tecnico da concordare prima del codice.

### 2026-10-30 (sera) - Esito fotogramma finale e direzione "lean + valutazione del clip" [DA DECIDERE]
- Esito: il fotogramma finale ha ridotto l'accelerazione nella scena 1 e il regista passa spesso entro 3 tentativi, ma i clip con fotogramma finale hanno mostrato zig-zag e deformazioni (n=1 ciascuno), e nessun controllo sul fotogramma le ha previste. Non e' una soluzione affidabile al 100% come singolo espediente.
- Proposta di Michele (da confermare): Luma con prompt ottimizzato in forma positiva (le attuali circa 15 negazioni non funzionano: la documentazione di Luma consiglia di descrivere cosa si vuole), valutazione del clip prodotto con geometria + Claude (tenda/oggetti apparsi, accelerazione, deriva), rigenerazione se fallisce, dopo 3 tentativi movimento prudente + segnalazione nel report.
- Da costruire prima di decidere: (1) valutatore di clip (profilo di velocita' dal flusso ottico per secondo; Claude su fotogrammi chiave per oggetti nuovi), VALIDATO a costo quasi zero sui clip gia' esistenti, compresi quelli originali con tenda fantasma e accelerazione; (2) prova A/B del prompt positivo contro quello attuale su scena 1 e scena 4 (circa 4 clip, circa 4.4 EUR, da approvare); (3) politica di uscita: tentativi massimi, tetto di spesa per scena, movimento prudente, segnalazione. Tutto con architettura unica: nessun secondo percorso accanto a quello esistente; end_frame.py / PVS_END_FRAME da ritirare o riutilizzare, non duplicare.
- Il fotogramma finale resta come leva opzionale (flag spento) solo se il valutatore mostrera' che risolve un difetto specifico (accelerazione).
- Aperto: log per clip di prompt, id generazione Luma, X-Request-Id (non ancora fatto); email a Luma non ancora inviata da Michele; documento di progetto unico (rischi, test, stato, backlog) richiesto da Michele per dopo questa fase.

### 2026-11-02 - [PARKED] Riprovare piu' avanti la prevenzione delle allucinazioni nel motore image-to-video (Luma)
- Perche' parcheggiato: nelle prove del 2026-10-29/30 nessun espediente ha eliminato in modo affidabile tenda fantasma, secondo rubinetto, accelerazione e deformazioni; Michele ha scelto di partire con l'assetto lean (Luma senza fotogramma finale + valutatore del clip + rigenerazione con tetto + movimento prudente e segnalazione) e di riprovare dopo.
- Cosa e' stato provato (n piccoli, vedi status.md): fotogramma finale da modelli d'immagine (nb2, uni-1, Pro, Kontext, Qwen Angles, Next Scene, depth render) e ciclo del regista (5/6 giri PASS entro 3 tentativi ma clip con zig-zag/deformazioni); metrica di incoerenza (non separa); ritaglio come fotogramma finale (escluso: zoom 2D).
- Da riprovare quando: (1) il valutatore di clip e la rigenerazione sono in produzione e danno dati reali sui difetti ricorrenti; (2) prompt in forma positiva al posto delle circa 15 negazioni (mai provato, A/B su scena 1 e 4 circa 4.4 EUR); (3) video.keyframes (fotogramma intermedio) per l'accelerazione del bagno; (4) fotogramma finale come leva SOLO per l'accelerazione, se il valutatore la mostra come difetto dominante (dato attuale: 1.35-1.9 contro 3.5-7.6); (5) nuove versioni/funzioni di Luma e domanda a Luma support (email non ancora inviata da Michele); (6) ricostruzione 3D con rendering da posa (Marble, SpAItial Echo, Lyra 2 su fal) se arriva un endpoint che restituisce l'immagine, oppure insieme alla funzione di visita 3D richiesta da Relinx; (7) compensazione dell'accelerazione in montaggio (rimappatura di velocita'), non provata, rischio di scatti.
- Vincoli: nessun secondo percorso accanto a quello esistente (end_frame.py / PVS_END_FRAME da ritirare o riutilizzare); ogni test con criteri fissati prima; licenze da verificare prima di qualunque modello in produzione (FLUX.1 dev non commerciale per i pesi, Stable Virtual Camera e Lyra non commerciali).
### 2026-11-02 - Assetto lean con valutazione del clip [IN CORSO]
- Da fare: (a) rendere affidabile il controllo di contenuto (12 fotogrammi + inventario degli oggetti: prova pronta, da eseguire) e decidere cosa fare dello zig-zag, che il movimento non vede; (b) soglie del movimento (accelerazione, scatto) fissate su clip con difetto noto prima dell'uso; (c) politica: tentativi massimi, tetto di spesa per scena, movimento prudente dopo 3 tentativi, segnalazione nel report; (d) log per clip di prompt, id generazione Luma, X-Request-Id; (e) nessun codice di produzione prima di concordare il piano.

### 2026-11-02 (sera) - Valutatore di clip in modalita' osservatore [PROPOSTO, in attesa di approvazione]
- Obiettivo: raccogliere dati reali sull'affidabilita' del controllo (movimento + contenuto) senza agire: salvataggio nel job (job_meta), riga nel report, nessuna rigenerazione/scarto. Poi decidere soglie e azioni (rigenerazione con tetto, movimento prudente dopo 3 tentativi, segnalazione) sui dati.
- Da progettare prima del codice: punto di aggancio unico dopo la generazione del clip (nessun secondo percorso: sweep frontend/backend, manuale/scraper, legacy/corrente), costo per job, interruttore di spegnimento, log per clip di prompt/id Luma/X-Request-Id, regola fisica sul bordo e gestione dell'occlusione (parallasse) nel prompt del controllo, ripetizione del controllo per ridurre il rumore, criteri di precisione/richiamo fissati prima.

### 2026-11-02 - Elementi coerenti emergenti accettati + disclaimer al cliente [DECISO, testo da definire]
- Decisione di Michele: con una sola foto per ambiente, Luma puo' mostrare elementi coerenti ma non presenti nella foto (es. un tavolino dietro il tavolo). Sono accettabili. Al cliente si invia un disclaimer che lo dice. Da definire: testo (IT/EN), dove compare (report/email/API partner), eventuale campo nel payload Relinx. Il QC di produzione non deve rifiutare un clip solo per questo (da verificare con le regole di clip_qc_verdict).
### 2026-11-02 - Seconda foto vera come fotogramma finale [PARCHEGGIATO]
- exp_pairs.py: 0/6 sul job 91056c3e. Rivalutare solo se su altri annunci (lancio gratuito di exp_pairs) emergono coppie con >= 40 punti condivisi. Con una sola foto: nessun fotogramma finale e disclaimer. Un eventuale clip di prova A->B costerebbe ~1.1 EUR e richiede l'ok di Michele.
### 2026-11-02 - Retention della library basata sulla capacita' del disco [CODICE SCRITTO, NON DEPLOYATO]
- Requisito: i video possono servire per GIAL; non devono sparire. Regola in retention_policy.py (vedi status.md). Soglie 80/65/14 giorni = proposte, da rivedere col volume giornaliero. Flag keep + bottone Tieni nella library. Aperto: il backup in /var/backups/pvs_jobs pesa 32G e cresce piu' dei job (snapshot giornalieri, 30 giorni): controllare la crescita prima che riempia il disco; il cleanup non lo tocca. Aperto: nessun soft-delete (spostare nella stessa partizione non libera spazio): il recupero dopo una cancellazione e' il backup notturno.
### 2026-11-02 - Prompt positivo con descrizione come standard [CODICE SCRITTO, NON DEPLOYATO]
- Requisito di Michele: standard dal prossimo video, attivo di default. Dettagli in status.md. Da fare dopo il deploy: un video completo end-to-end su un annuncio, giudizio a occhio di Michele accanto al verdetto del QC, costo reale della descrizione, test su scene outdoor/elevated.
### 2026-11-02 - Test di automazione completa: almeno 5 video senza interferenza [RICHIESTO, NON SCOPERTO]
- Requisito di Michele: produrre almeno 5 video in sequenza, senza che lui intervenga, con qualita' accettabile. Aperto: cosa fa il sistema quando il QC segnala (flag/reject) oggi si ferma in awaiting_scenes e serve /approve; serve la regola di scarto e rework automatico (1 tentativo poi escalation, rework_policy) o l'accettazione automatica dei flag; criterio di "qualita' accettabile"; quali 5 annunci; budget massimo; come si riceve il report finale. Parallelismo: per ora una coda di job (la milestone coda/dashboard autonoma esiste gia' in backlog); non si prevede generazione parallela delle clip dello stesso job.

### 2026-11-02 - Principio di progressione dei movimenti (Michele) [DECISO, nessun lavoro ora]
- Prima imparare a CONTROLLARE i movimenti semplici (avanzamento dritto), poi definire come introdurre i movimenti piu' complessi. La rotazione leggera (oggi subtle_rotate nelle stanze piccole) potra' essere reintrodotta in una fase successiva, se il sistema funziona, usando un dettaglio sul lato della stanza al centro del frame esistente che permetta di andare dritti e girare leggermente dentro il frame iniziale. Da capire poi se e dove questa rotazione e' fattibile senza rischi aggiuntivi. Per ora non si lavora sulla rotazione.
### 2026-11-02 - Prompt positivo + descrizione dell'inquadratura finale: prossimo passo [PROPOSTO]
- Scena 1: provare lo stesso prompt (regole positive + descrizione) con un token di movimento positivo e dritto (STRAIGHT_MOTION in exp_prompt.py) al posto di walk_in_explore ("moving through the room"), 2 clip circa 2.2 EUR. Se vince, STRAIGHT_MOTION sostituisce camera_plan.CENTRE_MOTION (una sola implementazione). Poi eventuale integrazione in produzione dietro interruttore, con piano e commit di rollback concordati.

### 2026-11-02 - Scena 0 (facciata): velocita' e cancello vicino alla parete [APERTO, NON verificato]
- Osservazione di Michele sul video 91056c3e: il clip della facciata (approach_facade, prompt vecchio) avanza troppo veloce e supera un cancello molto vicino alla parete. Passo: rigenerare la scena con il prompt positivo + descrizione (ora standard) e giudicare a occhio; se la velocita' resta il problema, e' un'accelerazione di Luma (misurata altrove), non del prompt. Le scene outdoor/elevated non sono mai state provate col prompt positivo.
### 2026-11-02 - Test vivi sull'istanza di produzione [REGOLA]
- test_batch_redo.py (e ogni test che chiama 127.0.0.1:8000) crea job veri e spende: solo con ok esplicito di Michele, mai in blocchi di verifica generici. Da valutare: spostarlo sull'istanza di test o proteggerlo con una conferma.

### 2026-11-03 - Fattibilita' a priori dell'annuncio e verbale delle selezioni [DECISO, CODICE DEPLOYATO come p39, NON provato su annunci reali]
- Requisito di Michele: filtrare in anticipo le proprieta' senza foto utili (stanze vuote senza etichetta, solo render o illustrazioni) e comunicare alle agenzie motivi OGGETTIVI. Decisioni: stanze vuote CON etichetta = fattibili; SENZA etichetta = fermate (non si riconoscono le stanze); facciata mancante: si usano altri esterni, poi un soggiorno in piu' (metodo gia' esistente, nessun requisito nuovo); si conserva il verbale dei motivi per capire se i filtri funzionano.
- Fatto: photo_audit + excluded_counts nel selection_report; messaggio di rifiuto con i conteggi; codice unlabeled_empty_rooms; test_feasibility F1-F10 PASS (sandbox e server). Codici di rifiuto ora: insufficient_photos, unfurnished (solo con PVS_FURNISHED_ENFORCE=1), unlabeled_empty_rooms.
- Aperto: (1) validare il giudizio "vuoto" della visione su annunci reali (falsi positivi con arredo minimo); (2) definire i testi per le agenzie (IT/EN) e dove compaiono nel webhook/partner API, e se altri codici (only_renders, low_quality) vanno separati da insufficient_photos; (3) mostrare il verbale nell'interfaccia dell'operatore (oggi solo nel job_meta); (4) una "label" in produzione con l'API Relinx e' la categoria fornita dal partner: da confermare che arrivi sempre; nel pilot le foto non hanno categoria, quindi il pilot tende a fermare piu' annunci di quanto fara' l'API reale.

### 2026-11-03 - Movimenti, foto, narrazione: miglioramenti iterativi in corso (p29-p39) [IN SVILUPPO]
- Direzione di Michele: non sono "debug", e' sviluppo della soluzione; continuare test e miglioramenti subito dopo gli aggiornamenti dei documenti.
- Da provare (idee del supporto Luma, A/B sul tier draft 360p a 0.06 USD per clip): togliere "move/moving/down" dal testo di base; "Stationary view ... Locked off camera" per i clip fermi; keyframe intermedio (indice 60 su 120) per la velocita' sulla facciata. Un confronto alla volta e con lo stesso fotogramma.
- Da verificare su clip reali: p34 (facciata molto lenta), p37 (target centrale), p38 (vista dall'alto = aerea), p33 (gate sul rework).
- Narrazione: dopo p36/p37 verificare su nuove bozze che la localita' sia nominata, che al massimo una frase parli di luce e che le frasi abbiano fatti di struttura; il filtro per frasi vietate e' un cerotto (lista di frasi): valutare una regola piu' generale se compaiono nuove formule vuote.
- Annunci per i prossimi test: non usare i 12 annunci dell'API Relinx (1307, 1299, 1019, 1305, 1328, 1101, 1033, 1046, 1334, 1346, 1251, 1321) ne' quelli gia' prodotti (1337, 1290, 1312, 1186, 1249, 1310, 1189, 1252); controllare SEMPRE la cartella test-scratch e i job di produzione prima di scegliere. Candidati rimasti: 1336, 1119; 1030 rifiutato correttamente (3 tipi di ambiente).
- Rinomina dei job GIAL: gial_rename.py (dry-run eseguito: 6 da rinominare, 6 senza etichetta: 1186, 1249, 1272, 1312 e due job "crm-"); da decidere l'--apply e i nomi per gli annunci senza etichetta.
- Tooling: i blocchi di commit devono sempre usare il controllo "nessun .env nello staging" (incidente del 2026-11-03); iPad: il drag-and-drop dei file su GitHub non funziona, si usa il pulsante di selezione o Cmd+A nell'editor.
- Requisiti gia' in elenco e invariati: barra di avanzamento con ETA, coda/dashboard autonoma, documento unificato di progetto, mail a Luma (la risposta del supporto e' arrivata il 2026-11-03: da valutare Enterprise per limiti e contatto tecnico), ricontrollo kernel Hostinger, verdetto dell'operatore accanto al verdetto del QC, test automatico di almeno 5 video solo dopo un flusso completo riuscito.

## 2026-11-04 - Prompt di Luma (Priority 1): requisiti e stato
- Obiettivo di Michele: eliminare la CAUSA RADICE degli outlier che accelerano (non solo controllarli in QC). Controllo di velocita' in QC resta una rete di sicurezza prima del cliente.
- Decisioni gia' prese: bersaglio vicino del direttore (N) e clausola senza "moves" (B) come standard; `PVS_DIRECTOR_NEAR=0` / `PVS_LUMA_NOMOVE=0` come uscita di emergenza. Scartati: C, D, F, G (motivi in status.md).
- Aperto: (1) giro 4: N1 (vista finale neutra) e N2 (regole corte) contro N; (2) giro completo a 1080p con 3 annunci (circa 12 EUR l'uno) con B+N accesi prima di dichiarare chiuso; (3) riavvio produzione a job fermi; (4) misura di velocita' come controllo prima del cliente, con rifacimento automatico: soglie da calibrare su piu' clip e su 1080p (le soglie di oggi sono su 360p); (5) mail a Luma: guida ufficiale per camera ferma/locked off, parametro per velocita', stabilita' dei keyframe, contatto Enterprise, esempio di allucinazione (ombrello blu); (6) verificare che 50472245 scena 0 (illustrazione) sia un residuo precedente a p38.
- Domande aperte: tetto di spesa per i test di prompt (oggi 9 USD per il giro 4, poi da rivedere); se la casualita' residua di Luma e' accettabile come tasso (oggi: N circa 6% veloci su 18 clip) o se serve altro (clip piu' lunga? seed?).

## 2026-11-04 - Scene risk registry (shadow mode built; use of it NOT built)
**Requirement (Michele):** prevent, do not react. A dynamic file of risky scenes that learns on its own: when QC finds a problem that survives rework, it is recorded; the selector must know risky scenes and avoid them; when there is no alternative, use a minimal low-risk prompt; automatic rework is only the last resort. Michele wants to be detached from it as soon as possible. No weekly summary: the information goes into the report of the autonomous management of the Relinx API (the live operator dashboard, NEXT MILESTONE).
**Done (shadow mode, 2026-11-04):** scene_risk.py records every clip-QC verdict (first generation and after rework, successes too) into scene_risk_events.jsonl; summary() gives counts by category, movement and both, and a "risky" flag (n>=10 scenes, >=3 reworked, persistent rate >=25%) that is informational only.
**Not done / open:**
1. Dashboard/report integration: expose summary() in the autonomous-management report (live dashboard item). Nothing reads the registry yet.
2. Photo features: category and plan type do not predict risk (risk_table). Describe the 21 test photos with Claude vision on a fixed checklist (windows with sky, reflections, people, perspective, far background) and compare the 6 risky scenes with the rest; first check the existing foreground-risk feature in vision_analysis/movement_director to avoid a duplicate. Estimated under 0.5 USD; the script must print the cost and need --go.
3. Selector use (prevention): prefer the lower-risk photo of the same room while keeping the acceptance rule (5 photos, 4 rooms); only after enough data and Michele's review of the report. Touches the main path: note the rollback commit first.
4. Low-risk minimal prompt for risky scenes with no alternative: which prompt is safest is unknown; needs a test on the six risky scenes (about 3 USD, cost shown before launch). Candidate: our static micro-parallax prompt (2/2 ok on e7f516e3:4 with C0, but 0/2 with an identical prompt in C2, so noise is large).
5. Operator approval of a flagged scene is a strong false-alarm signal and is not recorded yet; operator rejection likewise.
6. Detector in production QC: the Claude judge plus motion measures run only in experiments; about 40% false alarms. Estimated judge cost about 0.005 USD per clip (0.5 USD for 96 clips, to be verified). Needed to feed the registry with motion problems the current QC does not see. Never auto-rework on it alone.
7. Closed-loop bias: avoiding risky scenes stops data collection on them; keep a small exploration share (draft-tier tests).
8. The registry file is not in the nightly backup (backup_jobs.sh covers jobs/ only): add it.
9. Representativeness: risk learned at 360p draft may not hold at final resolution; ask Luma (see item below) and compare on a few scenes.

## 2026-11-04 - Prompt policy after rounds 1-5
Decisions: stop tuning wording (differences between reasonable prompts are smaller than Luma's randomness); keep the production prompt chain with B+N1+NEAR+EYE; do NOT adopt Luma's "Locked off camera" static phrase on current evidence (one scene); do not use camera-only prompts (rush). The 3 USD hold-out confirmation (C0 vs C2, new scenes) is not worth running: it cannot resolve a 2-clip difference.
Open: static-plan problems (window/terrace views e7f516e3:3,4,5; bathroom mirror/person); facade lateral cases; narration length bug (1312); band detector false positives on 4096 px photos; OOM risk.
Questions for Luma (Douglas) only after our tests: is 360p draft representative of 1080p behaviour, is there a seed, can people/cars be frozen, does "locked off" combine with a slow push-in, mid keyframe/end-frame test.

## 2026-11-04 - Photo selection
- Sharpness (lap/detail) is measured and stored; collect it over the GIAL population before choosing a threshold; compare soft vs sharp at 1080p (needs cost approval).
- Replace the hard "soft" quality cut with a per-category ranking (plain-language confirmation and rollback commit first); the quality verdict was inconsistent on soft photos.
- Facade photos are classified as "parti comuni dell'edificio" (hypothesis: _VISION_OTHER_PROMPT mentions shared street/courtyard).
- Floor plans need their own sub-category.
- Acceptance count (types counted before the quality filter) differs from the selection count.
- Portrait photos mixed with landscape ones in a listing: no rule in the scraper; decide whether to discard them when at least 5 landscape photos over 4 rooms exist.
- Open items kept: partner limit back to 2 at launch; GIAL videos kept for now (reuse decision later); gial_rename --apply not done.

---

## 2026-11-05 - Clip acceptance standard (QC) [SHADOW BUILT, VALIDATION RUNNING, REJECT NOT ACTIVE]
**Requirement (Michele):** black and white reject on agreed, clear quality states; reports/flags are fine only during validation. Acceptable new content at the frame edge is measured as AREA of the frame outside the original field of view (not a count of objects, not a rotation angle), over sampled frames. Anything appearing/changing inside the already visible area is a reject.
**Done:** clip_standard.py in production, shadow mode (see status.md). **Open:**
1. Validation batch result (90 clips) and the go-live decision; threshold 0.20 and the judge rule are in-sample.
2. Activate reject + one retry per scene (touches the main path: note the rollback commit first, plain-language confirmation first).
3. Consolidate with the existing analyse_output Claude check (two Claude calls per clip today: duplicate cost) once the standard is trusted.
4. Speed rule from measured thresholds (accel_last_over_first >= 11.8 or drift_y_std >= 4.5) is NOT in v0; decide after validation.
5. Feed the measured number to the judge (PVS_STANDARD_FEED_NUMBER): needs its own validation.
6. Measure the real judge cost per clip (estimate 0.04 USD).
7. standard_shadow_events.jsonl is outside the nightly backup (backup_jobs.sh covers jobs/ only), same as scene_risk_events.jsonl.
8. Identify risky environments from the validation data (needs >= 10 scenes per category) and feed scene selection (avoid scenes such as e7f516e3:4); keep an exploration share.

## 2026-11-05 - Narration check that replaces nonsense sentences [REQUIRED, NOT BUILT]
**Requirement (Michele):** an automatic check (Claude) that finds nonsense sentences in the narration and REPLACES them with specific facts from the listing or from the photo analysis; it does not remove them and the operator is not in the loop. Interesting results go to the dashboard notifications. Do NOT change the text-to-image pairing. Window descriptions that come from the photos are legitimate; a car space may be an internal garage.
**Evidence:** job 1321 (Claude paraphrased a typo; misplaced "completano"). Chain: NARRATION_PROMPT (listing_scraper.py) then SHORTEN_PROMPT / EXTEND_PROMPT. **Before building:** search for the same logic in the manual-upload path and in the URL-scraper path (architecture discipline). Log a `narration_check` field.

## 2026-11-05 - Other open items
- Table of discarded photos per job, facades included (read-only); investigate duplicates and missing exteriors in 1339, 1294, 1321.
- Dashboard corrections: 1305 is not part of the overnight batch; recompute spend and KPIs; add notifications for Luma auto-reload and narration checks.
- Luma spend reconciliation (needs the earlier billing pages).
- Auto-reload risk: the Luma balance can drain by 50 USD steps unattended; a spend alert is needed (see the provider spend cap item).
- Sequence agreed with Michele: validate the QC standard, put the new workflow in production, then the automatic management of the whole pipeline (queue, approval levels, dashboard). 3D reconstruction only after reporting and automation.
- Four flagged scenes of the overnight jobs not yet reworked.

---

## 2026-11-05 - Clip acceptance standard (QC) [MEASURED RULE ENFORCED; JUDGE SHADOW ONLY] (replaces the earlier entry's status)
- Decision: enforce ONLY the geometry reject (limit 0.20). Why: validation showed v0 unreliable (52% caught / 17.9% false rejects). Judge and verification stay record-only.
- Open: (1) 1080p judge behaviour; (2) recall of the standard (more labelled passes needed); (3) speed rule: zoom_rate limit 0.28 provisional, needs labelled fast clips + archive check; (4) content hallucinations at the edge not detectable with current measures; the only structural answer is a real second view or 3D (after reporting + automation).
- Rule from Michele: do the detection myself, he checks only disputed clips; keep what works, no heavy new layers.

## 2026-11-05 - Automatic first rework on measured reject [BUILT, OFF, NOT TESTED ON A REAL JOB]
- Scope: only jobs whose whole stop is measured rejects; one auto rework per scene; then pause for the operator (option A). Switch PVS_AUTO_REWORK (default off).
- Open decision: extend to MIXED jobs (also flagged scenes) - needs a "hold" parameter in the shared _run_redo/_rework_qc_gate so pending stops are kept and reassembly is blocked; higher risk (shared path used by every rework). Not done. Michele to choose after seeing real triggers.
- To do: first real run with switch on; verify (a) message "Rework automatico", (b) rework cost in the total, (c) one notification only.

## 2026-11-05 - Feature registry and promotion process [PROPOSED, NOT BUILT]
- Michele: "parcheggiamo tante feature senza usarle". Proposal: features.json (name, switch, state off/shadow/on, owner metric, promote criterion, review date) + read-only status command; a feature moves shadow -> on only with measured evidence and a rollback commit. Review dates must come from Michele (19/11 was a 14-day default of mine, not a decision). Awaiting his OK.

## 2026-11-05 - Other open items (carried)
- Narration check that replaces nonsense sentences (spec above, not built); table of discarded photos incl. facades; scene-risk-based selection (needs data; registry in shadow); dashboard corrections (1305 not overnight, KPIs, Luma auto-reload and narration notifications); Luma older spend reconciliation; optional model switch for high-risk scenes; partner limit back to 2 at launch; 5th test listing not already done in production; speed archive check.

## 2026-11-06 - Workflow automation (queue + operator dashboard) [BUILT, RUNNING ON TEST; PRODUCTION AUTO-START OFF]
- Michele's decisions: delivery to the agency stays manual; "release mode" switch manual/automatic in the dashboard (default manual); auto-start cap 30 EUR/day and max 2 jobs generating; automatic first rework on any rejected scene; minor flagged scenes auto-approved with notification and review list; test instance reachable on port 8002 with the UI key.
- To do before switching PVS_AUTO_START on in production: first real production run watched; set PVS_AUTO_START_NOT_BEFORE; confirm release stays manual; partner limit per agency (PVS_PARTNER_AGENCY_LIMIT_24H=40 now) back to 2 at launch.
- To do: save the photo audit also for jobs refused at intake (dashboard input panel); show 360p test jobs at their real price; define the single voice-length criterion (minimum and maximum) from real data and use it in draft_check AND production; unify clip speed/buffer absorption notes; listing registry of Relinx/GIAL listings already tried (job id, outcome, cost) to avoid repeats; dashboard KPIs/trend/mobile (2026-11-05 request); Luma spend alert.
- Renders decision (OPEN): trial on 1327 showed interior renders alone do not satisfy the 4-environment rule. Options: A keep excluding renders; B accept interior renders only when the listing has no real photos (needs the rule on environments reconsidered); C accept always. No new label for renders (Michele, 2026-11-06).
- Narration still open: minimum acceptable voice length (candidate 22-32 s, no short-voice data yet); optional per-sentence Claude check only if filler still leaks; replace (not remove) unsupported sentences.
- 3D (World Labs Atlas beta access obtained): only after automation and reporting.

## 2026-11-08 - Backlog entries
- **Speed control (priority):** baseline of motion per category from all job clips (read-only), propose thresholds, Michele confirms, then detection in QC (no extra Claude calls) + slowdown of the first part of the clip, apply to job 93432cd3 and future jobs. Test again at 1080p.
- **Narration root cause:** find why anchored/block narration fails ~1/3 of jobs before touching per_scene. Open: run blocks regeneration on past failed jobs with the current model vs a stronger one (no video, small cost, estimate first). Consider a hard gate for sentence-vs-scene mismatch.
- **Job event history** in job_meta (who/what/when per state change) to explain re-approvals.
- **API feedback** "input ridotto a causa di xx" (field or webhook not scoped).
- **Bring GIAL videos to production** under agency GIAL/Relinx with `gial_consolidate.py`.
- **1080p redo:** only 1291 and 1363 lack a 1080p video; at production switch, redo tracking at high resolution.
- **Registry:** collapse rows with same job id (prod copy + test original) in `listing_registry.scan`.
- **Annunci per i prossimi test:** see annotated relinx_listings*.txt; battery 1271, 1254, 1003, 1345, 1273, 1327 all failed/draft at 360p.
- Premium extra-category ideas (not built): ingresso, scale, cantina, parcheggio, piscina (most reliable), plus ripostiglio, cabina armadio, balcone/terrazzo/giardino, sala da pranzo, bagno padronale, cucinino, mansarda, lastrico solare, palestra, locale tecnico, cortile, vista panoramica.


## 2026-11-09 - Pace fix: director/anchor-guided limit (BACKLOG, not built)
- Michele wants the camera DIRECTOR (which sees the whole image) to drive the pace control: the allowed travel of a clip is its planned move (target/anchor, planned end scale 1.05-1.4, already capped by scene depth) and a clip that goes beyond the plan is slowed proportionally to arrive at the anchor, not past it.
- Why not now: the judge anchor-progress curve (6 frames) came out almost identical for every clip (START 26) so it carries no information; director plans exist only for recent clips (2 of 15 judged clips); zoom vs plan is not validated.
- Next: keep collecting data per clip (planned scale, measured zoom_net, motion_peak, Michele judgment) with clip_pace.py review; compare a plan-based limit with the global limit 15 before replacing it.

## 2026-11-09 Pace fix: interpolation + outdoor naming (decisions)
- Judged by Michele on 93432cd3:2 and 91056c3e:1 (factors 0.8/0.7/0.65): blend slowdown is NOT acceptable (jerky); mci is acceptable. Final renders must use mci. NOT YET BUILT.
- Open: mci cost at 1080p (77-105 s per clip at test resolution, measured under load; clean timing at 1080p still to do). Proposal pending OK: search the factor with blend (1-3 s), one final mci render.
- Measurement noise ~2 peak points, non-monotonic vs factor (91056c3e:1, 31d0ae6f:5): the closed loop cannot be trusted below ~2 points.
- Outdoor naming (5f6a2fe0): narration said "terrazzo" over a garden photo; the Whisper check only matches category outdoor. Approved fix: name terrace/balcony/garden only if photo analysis confirms it, otherwise "spazio esterno"/"zona verde". NOT YET BUILT; isolated change, do not touch other narration logic.

## 2026-11-09 evening - open items (scoped, NOT built unless stated)
1. QC recalibration on Michele's labels (ok / segnalare / respingere + reason): human figure left after a rework, people in mirrors, invented structures rated minor (door), rotation that reveals new content (use the existing new_frac/pan_frac measures, no new path). Needs more labelled scenes.
2. Speed: no automatic signal found (peak, judge word, physical estimate all about AUC 0.7). Decision: measure the OUTCOME instead - record per clip peak, factor, QC verdict, rework, and after about 50 clips compare slowed vs not slowed. Limit 26 is provisional.
3. Narration cascade (Haiku 4.5 -> anchored fails -> per_scene): store timeline_fallback_reason in job_meta first; then run _block_narration on the same listings with Haiku 4.5 vs Sonnet 5.5 (runtime MODEL override, TTS call cap). Michele said yes; NOT started. Never change narration as a side effect.
4. Outdoor naming (approved): say terrazzo/balcone/giardino only if the photo analysis confirms it, else "spazio esterno" / "zona verde" (5f6a2fe0 said terrazzo over a garden).
5. Listing tracking: per listing all attempts, outcome and cost in the dashboard search (1254 had 2 failed attempts and one done draft).
6. Aerial photos: why 8d16bad9:6 (aerial) became the closing scene.
7. mci cost about 90 s per slowed clip; re-measure the share of slowed clips with limit 26.
8. Drafts: re-create 1252, 1299, 1030 from the URL (drafts predate the November selection rules); 9 recent drafts were run on the test instance 2026-11-09.
9. Director-guided pace limit (anchor/plan) stays as scoped earlier.

## 2026-11-09 (night) - listings tracking and narration test status
- Listing id = number in external_ref (T-<id>-...). Of the 48 in gial_all_listings.txt: 24 have a done job; 22 only failed (21 ineligible by rule, e.g. 1114/1258/1259/1260 empty rooms; 1298 9 photos but 3 environments and 1292 5 photos but 3 environments are borderline = Michele's decision); 1215 failed only on photo download (retry candidate). 1252 and 1272 have a PRODUCTION job awaiting approval: never start draft 01d4545e. 1299 and 1030 not eligible.
- [open] Narration model test (Haiku 4.5 vs Sonnet 5.5, 12 listings, /tmp/narr_exp.py): NOT valid. Haiku fails on content rules; Sonnet replies came back empty or not JSON (suspect max_tokens 1200 in _block_narration or a rejected parameter). Stopped by Claude on purpose (pkill) to diagnose Sonnet empty replies; to resume after speed. No result yet.
- [open] clip_arrival monitoring (read-only), QC with anchor, QC recalibration with Michele's labels, store timeline_fallback_reason, outcome-based speed evaluation after ~50 clips, "illustrazione" defect check.

## 2026-11-10 - R&D after the automation is finished (Michele's request)
- [open, R&D, AFTER automation] Evaluate Claude Fable (current Fable 5.1) for: building a 3D model of a property from the photo, room navigation, or video. In addition to World Labs Atlas/Marble and the other options (see the 3D walkthrough area). Feasibility NOT assessed: nothing is known yet about what Fable can output for 3D; first step is a small, cheap feasibility check, not a build.

## 2026-11-11 - Backlog: automazione senza interruzioni (requisiti, decisioni, domande aperte)
### Guardiano unico dei duplicati + consolidazione in produzione [COSTRUITO E APPLICATO 2026-11-11, vedi status.md; restano i punti sotto]
Requisito: un solo controllo nel registro (listing_registry) che consideri anche le bozze aperte, usato da relinx_pilot_check.py, gial_drafts.py e gial_start.py (oggi bozze aperte e pilot_check non hanno guardia). Evitare duplicati nel test, nella produzione e tra i due. Mai cancellare. Consolidazione dei job GIAL fatti dal 2026-11-02 in produzione: mantenere il nome agenzia GIAL, segno "tieni", prima prova a secco (gial_consolidate.py ha gia' dry-run e .bak_p28). I video a 360p NON vanno confusi con quelli a 1080p per Relinx: flag di risoluzione (campo luma_resolution nel job, scritto da run_pipeline dal 115f519; i job vecchi ne sono privi e la risoluzione viene stimata). DA DECIDERE (Michele): blocco o solo avviso alla consegna di un video non 1080p; riempimento dei job vecchi; etichetta nella interfaccia.
### Recupero automatico di una clip non generata [FATTO NEL CODICE d5cb862, NON PROVATO SU JOB REALE]
Decisione: ripetizioni nel caricamento (3), poi un solo rework automatico per scena (stessi budget e cicli del rework esistente), avviso unico se non basta. Aperto: (a) controllo che una scena approvata abbia il file della clip (economico, non costruito, non c'e' prova che serva); (b) perche' video_clip_paths[5] resta vuoto nel job 1101 con video finale corretto.
### Narrazione: stanza mostrata e fatti generali [FATTO 6a2df1b, 1 CAMPIONE PER ANNUNCIO]
Aperto per decisione di Michele: accettare i fatti da foto su balcone/terrazzo/giardino solo se l'annuncio li nomina (1334 dice ancora "Camera da letto con balcone" non visibile); unificare le tre copie della regola di tono in scene_script.py (rischio medio, scegliera' Michele); divieto di "tu" solo nel prompt, senza controllo automatico.
### Batteria Relinx (12 annunci) [PARZIALE]
Con video: 1307, 1305, 1321 a 1080p in produzione; 1046, 1251 a 360p; 1101, 1334 generati il 10-11 a 360p. Non fattibili oggi: 1299, 1019, 1346 (regola dei 4 ambienti, scelta di Michele; il verdetto di 1019 e' instabile), 1328 (foto lette come render: Michele verifica), 1033 (404: chiedere a Relinx). 1291: velocita' alta della facciata (velocita' = test only, pace fix spento in produzione).
### Altre agenzie e affitti [DA FARE, SERVONO I SITI]
La popolazione GIAL ha 48 annunci: 46 vendita, 2 affitto. Per provare gli affitti e' necessario passare ad altre agenzie: servono le loro liste o siti (non disponibili).
### Altri aperti
Produzione: narrazione ancora Haiku e pace fix spento (scelta di abilitare Sonnet: Michele). Ricalibrazione QC con etichette (lampadina intermittente di 1252 non vista). Documento di passaggio per Opus da scrivere dopo l'aggiornamento dei documenti.

## 2026-11-11 (sera) - Decisioni di Michele su consegna e consolidazione; cosa resta
- DECISO: consolidare in produzione solo i 18 video finiti (non le bozze, non i falliti); scrivere luma_resolution solo nelle copie (misurata dalle clip); bloccare con messaggio chiaro la consegna a Relinx di un video non 1080p (force a mano). Tutto eseguito e verificato (status.md, 2026-11-11 sera).
- Il blocco vale solo sull'istanza configurata a 1080p (produzione). Il test a 360p non e' bloccato per scelta di progetto (altrimenti la prova dell'API partner non finirebbe).
- [APERTO] Guardia duplicati sull'API partner (/v1/videos, /jobs/from-url): nessuna oggi. Da decidere con Michele la politica: Relinx puo' legittimamente rinviare lo stesso annuncio (idempotenza per external_ref?), quindi NON replicare la regola degli strumenti interni senza decisione.
- [APERTO] Bozze doppie gia' esistenti (5 su 1336, 3 su 1119, ...): non toccate; sotto jobs/ nulla si cancella, la scelta e' di Michele.
- [APERTO] Job vecchi in produzione senza luma_resolution (la risoluzione si stima/misura); registro Relinx: 1299 ha 2 bozze aperte, la nota "respinto" va verificata.
- [DA VERIFICARE da Michele] avviso email/push "Consegna bloccata" ricevuto una volta.


## 2026-11-12 (notte) - decisioni di Michele e punti aperti
- Decisioni: i termini poco chiari ("salone quadruplo") restano se vengono dall'annuncio; regola anti-ripetizione si' (fatta: prompt + controllo su luogo/via); dashboard di test lasciata com'e', corretta solo la data del segno gial_consolidated; fatti da foto su balcone/terrazzo/giardino solo se l'annuncio li nomina (fatto e testato).
- Aperto: matrice dei guasti per provider (Claude, controllo qualita', timeout; la voce Google non e' simulabile; ElevenLabs superato) con lo stato reale di ogni riga; recupero dopo clip mancante da provare su un job intero sull'istanza finta con fal_upload.
- Aperto: elenco annunci Relinx: serve un export di Relinx (ID, URL, agenzia), poi un campione di 100-150 annunci (stima 15-25 EUR, non misurata) per contare gli idonei.
- Aperto: le batterie fatte prima del 12/11 sul simulatore Relinx con testi oltre 500 caratteri usavano testi tagliati: rileggerle con cautela.
- Aperto: etichette QC = note di Michele sulla batteria dei 5 video (scena, tipo di difetto, gravita'); gia' segnalati: camino di 1132 da foto, frasi deboli di 106.

## 2026-11-13 - dopo il test Relinx: cosa resta (dettaglio in status.md 2026-11-13)
- [APERTO] Prova generale in produzione con payload proprio sul canale vero: callback, stato, comportamento 429, notifiche; e verificare se Relinx riceve motivo/failure_code per una bozza non idonea (1346). Decisione di Michele: se ne parla con Relinx.
- [APERTO] Riportare PVS_PARTNER_AGENCY_LIMIT_24H a 2 all'inizio del pilota ufficiale (ora 20).
- [APERTO] Target del director: verificato su 5 piani + 1 clip; osservare le prime generazioni vere con Relinx. Eliminare dopo il test la logica ancora duplicata del target (anchor vs director) con un'unica via sicura (disciplina architettura).
- [APERTO] Token "static" (micro-parallax 10 gradi) vs consiglio Luma "stationary / locked off": rimandato, stanze piccole non toccate.
- [APERTO] Foto alternativa: stato "rejected_again" fuorviante (copre reject e flag); URL firmati Relinx a 3 giorni; il primo rifiuto del test era forzato.
- [APERTO] Comando per forzare un rework anche su job gia' done senza passare dal gate; mostrare nel job il piano del director e il motivo misurato; start.sh con nome screen esatto; limite MAX_ANCHORS duplicato nel builder; riga di prompt "vista sugli alberi" in attesa dell'OK di Michele; eventuale NEW_MAX_LIMIT 0.15 solo con dati (clip_standard.record registra new_max per clip); 1336 accettazione non deterministica.
- [APERTO] Chiusura capitolo narrazione: Michele deve ascoltare i video 360p con la nuova narrazione.

## 2026-11-16 - decisioni di Michele sul feedback al partner e cosa resta
- DECISO: tre codici di errore verso Relinx (input_not_suitable, generation_failed, rejected_by_operator), tutti i messaggi in italiano; il dettaglio tecnico resta interno (job, log, rework_events). Il rifiuto manuale al rilascio esiste (Rifiuta). Un rework fallito o un crash non porta il job a failed e non conta come tentativo. FATTO e in produzione (status.md 2026-11-16).
- DA DIRE A RELINX: i tre valori di failure_code (cambiano da insufficient_photos, insufficient_photo_quality, unfurnished, narration_failed, internal_error), webhook failed anche per errori in generazione e rifiuto manuale, messaggi in italiano, campo facoltativo language. Domanda: il vostro sistema agisce in base al valore di failure_code (mappa o elenco ammesso) o mostra solo failure_message?
- [BACKLOG] Lingua del parlato e dello scritto sul video per clienti stranieri (es. Polonia): oggi l'italiano e' fissato in piu' punti (voice_generation DEFAULT_LANGUAGE it-IT e voci Chirp italiane, prompt della narrazione, regole di tono, correzione lessicale italiana, sottotitoli, testi sul video, pronunciation_fixes.json). Prima un elenco completo di questi punti e una prova con una lingua vera (voce da scegliere); la scritta "Generated with AI" resta sempre in inglese. Il parametro language per job esiste gia' (messaggi al partner).
- [BACKLOG, non urgente] Stima dei tempi di consegna da comunicare al partner.
- [DA FARE] Pronuncia dei nomi agenzia (pronunciation_fixes.json): elenco di relinx.it/it/network/: BUILDINGCASE BOLOGNA IMMOBILIARE, ETICASI, GIAL IMMOBILIARE, IMMOBILI DI PRESTIGIO, THRINAKIE GROUP; chiesta a Relinx la lettura di THRINAKIE (risposta attesa).
- [DA FARE] Provare dal vivo: rifiuto manuale (Rifiuta) e webhook di errore in generazione; rilascio con webhook completed e video_url; agenzia di prova "GIAL test" per le prossime prove (il job c032532b e' ancora sull'agenzia ag_fa2fd9fb "PVS DRYRUN": spostarlo o rinominare solo con conferma, scrittura sullo stato del job).
- [DA FARE] Sicurezza: disattivare la chiave fal "Property Video on Calude" se non serve; valutare di sostituire la chiave del server (Full access, senza scadenza) con una di tipo API con scadenza, in un momento tranquillo.

## 2026-11-16 - Requisiti emersi dal job reale 748be538 (NON implementati, nessuna modifica in produzione durante i test Relinx senza OK)
1. Stanze inventate attraversando porte aperte (scena 4): prevenzione nel director (non avanzare verso/attraverso una porta aperta o uno spazio non visibile; fermarsi prima della soglia, corsa piu' corta/lenta o statica). Opzione successiva: tagliare in montaggio la parte finale inventata usando i fotogrammi indicati dal QC. Da decidere: soglia di rilevamento "porta aperta" e se tagliare o rigenerare.
2. Ombra/figura di due persone debole (scena 5): non grave, da evitare; annotare per il prompt e per il controllo persone.
3. Falso positivo QC scena 6 ("camera moved" su avanzamento diritto) e scena 1 (29% fuori campo senza uscita visibile): raccogliere casi, ritarare solo con dati (NEW_MAX_LIMIT, giudice).
4. Testi QC troncati: correzione 160->500 pronta, da distribuire e verificare nella dashboard.
5. Decisione da confermare: attivare PVS_AUTO_APPROVE_FLAGS in produzione (flag minori approvati dal sistema ed elencati per revisione umana; i rifiuti misurati dello standard restano separati).

## 2026-11-17 (sera) - requisiti nuovi e stato di quelli aperti
Regole di Michele: (1) NESSUNO step manuale nel flusso: escalation = notifica/automatismo, mai un fermo in attesa di un suo clic ("io non sarò nel loop"); (2) nei job partner fuori TUTTE le foto con watermark o logo agenzia; watermark/logo come funzione = backlog; (3) il portrait al momento non e' supportato; (4) niente zoom della foto al posto della generazione; (5) pronuncia "Gìal" (accento sulla i) e logo GIAL su Marino.
- [FATTO, da verificare dal vivo] Classificazione foto con Sonnet 5.5 + seconda occhiata (render falsi); scarto banner; scarto watermark/logo nei job partner. Verifiche mancanti: render vero positivo, foto 8 emptyroom, costo reale per annuncio, watermark su foto vera.
- [FATTO] Voce allineata riregistrabile (endpoint revoice-anchored, 1d3b1ec). APERTO: far chiamare questo endpoint da "Rigenera narrazione" sui job con narration_mode anchored (oggi quel pulsante azzera la timeline); eseguire il controllo parole-stanza sull'audio finale; unificare il calcolo con _block_narration (oggi duplicato: estrarre una funzione condivisa, prima un test che confronti i due percorsi).
- [APERTO, PRIORITA' ALTA] Director: (a) JSON con stringa finale non chiusa -> riparare la chiusura e riprovare UNA volta prima di ricadere su safe_plan; (b) piano "statico": il token subtle_rotate fa ruotare Luma; proposta: formulazione senza rotazione ("locked-off camera", come consiglia Luma) e prova su 3 varianti (token attuale, locked-off, spinta in avanti molto breve) sulla scena 2 di Marino, circa 3,3 EUR, serve l'OK di Michele; (c) capire quale regola di clean_anchor scarta bersagli ragionevoli; (d) etichetta "max 15 gradi" vs 10 reali. Michele ha una call con un contatto Luma tra un paio di giorni: preparare domande su movimento statico/locked off, rotazioni involontarie, watermark e testo sovraimpresso, porte aperte e spazi non visibili, limiti di durata, prompt consigliati.
- [APERTO] Guardia stanze principali mancanti dopo gli scarti (soggiorno, cucina, camera, bagno) senza passi manuali: avviso/notifica automatica, nessun blocco in attesa. MIN_ENVIRONMENT_TYPES=4.
- [APERTO] Open space/monolocali: Relinx ha chiesto come trattarli; risposta di Michele: elementi distintivi per foto (angolo cucina, zona giorno, notte nella stessa stanza ma foto diverse) = scene diverse. Da fare: il controllo "stessa vista" oggi vale solo dentro una categoria (soggiorno e cucina della stessa stanza possono ripetersi); la voce non deve descrivere piu' stanze come separate; usare rooms=1 dall'annuncio. Nessuna regola dedicata scritta.
- [APERTO] UI: "Rigenera solo audio" deve funzionare senza pannelli rework aperti (o con "tutte le scene"); nei job ancorati non ha senso (nessun audio per scena): nascondere o instradare al revoice.
- [APERTO] Dashboard operatore (P5): collegamento al job, azioni, numerazione scene 0/1-based (decisione di Michele), reset del budget rework.
- [APERTO] Narrazione con i dati Relinx (listing/poi/intelligence): attende risposte; prima prova sull'istanza di test. Mai prezzo, telefono, email, coordinate.
- [APERTO] Domande a Relinx: pronuncia THRINAKIE; failure_code/failure_message; fonte certa tra testo e campi strutturati; categorie poi e chiavi intelligence; payload fresco di Marino per il test di domani (URL firmati scaduti).
- [DEBITI] deploy_relinx_prod.sh stampa un rollback sbagliato; tabella LABEL_TO_CATEGORY inutilizzata in immobiliare_it.py; store_logo_png deve salvare percorso assoluto; audit foto senza campo overlay; altre chiamate visive ancora su Haiku 4.5 (temperatura 0 non provata); agenzie duplicate per partner (stesso id esterno = record diversi: i job del partner di test non hanno il logo senza copia manuale); git add -A ha incluso file non previsti in 1d3b1ec.
- [A INIZIO PILOTA] PVS_PARTNER_AGENCY_LIMIT_24H da 20 a 2.

## 2026-11-19 - highlights fermati, voce, guardia, prossimi passi
- HIGHLIGHTS (FERMO, requisiti NON confermati, Michele 19/11): Relinx vuole che l'agenzia possa scegliere il testo da dire "come ispirazione". Proposta nostra, senza risposta: campo opzionale `highlights`, 0-4 espressioni brevi (2-5 parole, massimo 60 caratteri), tutte facoltative, accodate alla descrizione come "Punti da valorizzare". Pronto nel sandbox (partner_api.py, api_server.py, test_highlights.py 14/14), NON rilasciato, non va applicato (rb6_commands.md). Domande aperte per Relinx: frasi o parole chiave, quante, se il testo e' libero, cosa succede se contraddice l'annuncio. Fino alla loro risposta non si tocca.
- VOCE: Aoede e' ora la predefinita (decisione Michele 19/11, "rendila default"). Feedback Relinx atteso; Relinx aveva trovato la voce precedente artefatta. Cambio di voce = solo PVS_DEFAULT_VOICE in start.sh.
- GUARDIA STANZE: FATTA come solo avviso (ae684f1). Se in futuro servisse uno stop in "da rivedere" per 2 o piu' stanze mancanti, e' una decisione di Michele; per ora no.
- REGISTA PROMPT STATICO (aperto): il token subtle_rotate fa ruotare leggermente la camera in Luma ed e' anche il predefinito per stanze piccole e bagni, quindi non e' una modifica locale. Serve il via libera di Michele (circa 3.3 EUR) per un test a 3 varianti: token attuale, camera bloccata, spinta in avanti molto breve. Domande da portare alla call Luma (tra un paio di giorni): camera ferma, rotazioni non volute, testo o filigrana generati, porte aperte e spazi invisibili, limiti di durata, prompt consigliati.
- Breve termine ancora aperto: "Rigenera narrazione" su job ancorati deve usare il revoice (oggi annulla la timeline); "Rigenera solo audio" non funziona per i job ancorati; dashboard (link, numerazione, azzeramento del budget rework); clean_anchor che scarta target ragionevoli; testo narrazione con i dati Relinx (in attesa delle loro risposte); regole per spazi aperti e monolocali; debiti piccoli (rollback sbagliato nello script di deploy, LABEL_TO_CATEGORY inutilizzato in immobiliare_it.py, etichetta "max 15 gradi" contro 10, percorso assoluto di store_logo_png, campo overlay mancante nell'audit foto); verificare che il taglio testo QC 160->500 sia in produzione.
- Verifiche dal vivo ancora mancanti: regola corridoio, banner, filigrana, rifiuto verticali, agency_text_removed, webhook di errore, logo su un video Relinx.
- All'avvio del pilota: PVS_PARTNER_AGENCY_LIMIT_24H da 20 a 2.

## 2026-11-19 (10:15) - nuove voci
- TEST 360p come filtro di rischio (da fare, proposto da Michele, non ancora eseguito): il draft 360p NON e' un'anteprima del 1080p (Luma non ha seed, ogni generazione e' diversa). Ipotesi da misurare: le scene che falliscono a 360p sono le stesse che falliscono a 1080p (nei round 5-6 i difetti tornavano sulle stesse scene). Disegno: 4-6 scene note come rischiose + 2 sicure, 3 draft 360p (0.06 USD) e 2 clip 1080p ciascuna, etichette di Michele, correlazione per scena. Costo stimato circa 1-2 USD. Se la correlazione non c'e', niente filtro. Michele chiede prima a Luma se il 360p e' rappresentativo.
- PARTNERSHIP LUMA (idea di Michele, 19/11): proporre un go-to-market congiunto per il settore immobiliare. Da definire dopo la call: forma (prezzi dedicati, supporto, co-marketing, case study), referente, capacita' dedicata con SLA su preventivo.
- clean_anchor: valutato 19/11, NON modificato. Le radici vietate sono confronti per inizio parola ("bath" blocca "bathroom", "door" blocca "doorway", "counter" blocca "countertop"), scelta voluta di prudenza; quando scatta il regista ripiega sul centro dell'inquadratura, che e' sicuro. Costo del difetto: un bersaglio meno specifico, non un video rotto. Si tocca solo con un esempio reale di scena peggiorata.

## 2026-11-19 (14:45) - dopo la call Luma
- LUMA FOLLOW-UP (email a Douglas, Chris in CC, a cura di Michele): 4 domande. (1) quale modello della app Luma consigliano per ridurre elementi inventati e movimenti non voluti, su interni ed esterni, da usare a mano per le foto che falliscono sempre; (2) uso commerciale delle clip generate via API e via app (e con quale piano), incluso il white-label tramite partner; (3) altri modelli o versioni Ray futuri nell'API, accesso anticipato per un pilota; (4) un segnale nella risposta di generazione che correli con contenuto inventato (confidenza o flag), oppure se e' in roadmap. Gia' coperte e NON da richiedere: seed, "locked off", keyframe, limiti, 360p non identico. Il benchmark dei nostri test e' gia' stato offerto in una email precedente.
- TEST 360p (proposto, NON eseguito, in attesa del via libera di Michele sul costo): disegno nel backlog del 19/11 10:15. Prima di eseguirlo si guarda la risposta di Douglas.
- RIPIEGO MANUALE CON MODELLI DELLA APP (idea, dipende dalle risposte): per le foto che falliscono sempre si genera la clip nella app e la si carica; richiede conferma sull'uso commerciale, e un punto di ingresso per una clip esterna in un job (non esiste oggi). Non iniziare prima delle risposte.
- IMPEGNO ENTERPRISE LUMA: non prioritario ora. Da riaprire quando ci sono ricavi o volumi del pilota. Chiarire la cifra minima per iscritto.
- NUMERAZIONE SCENE: decisione di Michele 19/11: da 1 per ogni testo che una persona legge, con il tag tecnico (scene_000). Fatto nel rilascio 10.

## 2026-11-19 - nuove voci (tutte da fare, nessuna codificata)
1. Pronuncia per agenzia (Michele 19/11): una voce per agenzia (nome, pronuncia, stato validata/non validata); ricerca senza distinguere maiuscole, anche nome parziale (es. solo Thrinakie); le voci delle agenzie escono dal file globale (un solo meccanismo). Nuova agenzia = non validata.
2. Scheda dashboard "Nuove agenzie da validare": nome come arriva, pronuncia proposta modificabile, pulsante Ascolta (frase breve in voce vera), Conferma; controlla anche il logo. Una sola notifica all'operatore alla prima creazione (pronuncia da validare e/o logo mancante). Logo mancante = solo avviso (senza logo il video esce con la sola etichetta AI). Finche' la pronuncia non e' validata: nessun rilascio automatico; il rilascio manuale resta sempre possibile e vale come validazione dell'annuncio. Aperto: dove salvare lo stato.
3. Stampatelli contro acronimi (problema separato): prima misurare sui copioni veri quali parole tutte maiuscole compaiono. Nessuna regola generale sulle 5 lettere (rischiosa, decisione Michele).
4. POI in narrazione: un solo highlight, priorita' bassa; da intelligence.highlights o nearest con minuti; niente nomi di esercizi, mai coordinate/indirizzo; numeri come nell'annuncio; prima nell'istanza di test.
5. Webhook: salvare esito e ora di ogni consegna sul job.
6. Audio con le pronunce delle agenzie per Relinx: parcheggiato; elenco Relinx reale non disponibile (certe: GIAL, THRINAKIE). Sara' sostituito dal pulsante Ascolta.
7. Difetto narrazione: "angolo cottura ... cucina con zona pranzo" (contraddizione).
8. Regola operativa: l'istanza di test (8002) muore a ogni deploy di produzione: rilanciare ./start_test.sh.
9. Luma: test 360p-vs-1080p dopo la risposta di Douglas; chiarire per iscritto il minimo "1000k/month" (importo ambiguo); idea partnership go-to-market registrata.
10. Debiti: link dashboard-job; punto di ritorno sbagliato in deploy_relinx_prod.sh; LABEL_TO_CATEGORY inutilizzata in immobiliare_it.py; etichetta "max 15" gradi invece di 10; store_logo_png percorso assoluto; campo overlay nell'audit foto; PVS_PARTNER_AGENCY_LIMIT_24H da 20 a 2 all'avvio del pilota.

## 2026-11-19 sera: cosa resta dopo il deploy di 2f4f46c (in ordine)

1. ANNUNCIO THRINAKIE DA RELINX VIA API (Michele lo chiede a Relinx): THRINAKIE GROUP, Piazza Verbano 16, Roma Coppede', 39 foto, con agency_logo_url, etichette, POI e descrizione. Serve per provare tutto il percorso reale: nuova agenzia, logo da URL firmato, notifica, scheda di validazione. Incoerenza mq nell'annuncio: 87 mq nel titolo e 104 mq netti nella scheda tecnica; Michele informa Relinx e dice che usiamo solo la descrizione (da verificare nel video, non provato). Stato: non ancora chiesto.
2. AUDIO PRONUNCE PER RELINX: ascolto di Michele di agenzie_relinx.mp3, poi invio a Relinx (lo invia Michele). Dubbi aperti sul suono: ETICASI, IMMOBILI DI PRESTIGIO (nessuna regola IPA verificata).
3. PRIMO VIDEO REALE DI UN'AGENZIA NUOVA: osservare il blocco del rilascio automatico (non provato dal vivo) e la scheda a schermo sull'iPad.
4. POI NARRATION: un solo highlight a bassa priorita' dal campo POI/intelligence di Relinx (nessun nome di negozio, mai coordinate o indirizzo, numeri come nell'annuncio). Decisione: non chiedere a Relinx un nuovo campo "highlight". Non ancora codificato.
5. STAMPATELLO vs SIGLE per il testo in generale (fuori dalle agenzie): problema separato, nessuna regola "5 lettere" (troppo rischiosa); prima misurare.
6. TEST DA AGGIORNARE: test_tts_sanitize G3, E1, U10; test_selection_report C1, C3 (fallivano gia' prima di 2f4f46c). Indagare anche i FAIL C2/C3 del draft check sulla bozza fefb978c.
7. PROVE ANCORA APERTE: generation_failed (chiave Luma sbagliata), "Rifiuta" + webhook, controlli a livello di foto (corridoio, banner, filigrana, verticali, render, bande); risultato del webhook di consegna non memorizzato.
8. DEBITI NOTI: hash di rollback sbagliato nello script di deploy (si scrive a mano prima), LABEL_TO_CATEGORY inutilizzato, "max 15 gradi" contro 10, store_logo_png con percorso assoluto, campo overlay nell'audit foto, PVS_PARTNER_AGENCY_LIMIT_24H 20 -> 2 all'avvio del pilota. Luma: test 360p contro 1080p dopo la risposta di Douglas, chiarire "1000k/mese".
9. LIMITE DELLA SCHEDA: la pronuncia digitata dall'operatore e' testo semplice. Se servisse IPA anche li', va esteso lo stesso meccanismo [[ipa|parola]] alla pronuncia per-agenzia (oggi vale solo per il file globale).

- 2026-11-20 DECIDERE: accendere PVS_FACT_MASK_AGENCY=1 anche in start.sh (produzione) prima di accogliere agenzie con parole come Nuova, Vista, Mare, Parco, Box, Unica nel nome; richiede un deploy con produzione ferma (nessun job in corso). Ricordare: la modifica e' gia' nel codice, serve solo la riga in start.sh.

- 2026-11-20 AGGIORNAMENTO: la decisione sull'interruttore PVS_FACT_MASK_AGENCY e' presa e applicata in produzione (vedi status.md). Resta da verificare sul primo video reale con un nome agenzia che contiene una parola vietata.

## 2026-11-20 - aggiornamenti dopo l'incidente 401 e il difetto del prompt (voci nuove e correzioni)

1. CHIAVI PARTNER, CONSEGNA E ROTAZIONE (da decidere, nulla e' codificato): (a) registro delle consegne nei documenti (chi, quando, canale, MAI la chiave); (b) canale sicuro: gestore di password per Michele e link monouso per il partner, non WhatsApp ne' email con altro testo; (c) funzione di rotazione che sostituisce l'impronta dentro lo stesso partner (partner_id e storico restano): opzione A proposta; opzione B: nuovo partner e vecchio disattivato (storico diviso, limite 24h riparte da zero). Decisione di Michele in attesa. Tocca il modulo di autenticazione: prima requisito confermato, poi codice, test e prova; (d) notifica dopo 401 ripetuti dallo stesso indirizzo, solo sull'ingresso API partner (proposta, NON approvata); (e) regola pratica: non lasciare variabili PVS_* esportate nella sessione del terminale.
2. 401 RELINX: in attesa dell'esito del rilancio (leggere le righe [PartnerAuth], blocco L2). Domanda aperta: l'indirizzo reale di Relinx dietro nginx non e' nel log (X-Forwarded-For non usato).
3. PROMPT DEI BLOCCHI: corretto e in produzione (commit 1fb1140, verificato con test_prompt_placeholders 11/11 sul codice vivo). Resta da misurare l'effetto sulla qualita' su un video completo: il primo video reale e' la prova.
4. TEST VECCHI ANCORA DA SISTEMARE: G3/E1 (aspettativa da aggiornare: la regola di pronuncia voluta cambia Engel e Voelkers), C1/C3 (simulazione superata: il test patcha requests.get ma la classificazione passa da _describe_photo). U10 e' chiuso dalla correzione del prompt.
5. WEBHOOK: memorizzare il risultato del webhook di consegna. Tocca lo stato del job: requisito da confermare con Michele prima del codice.
6. PROVE DAL VIVO ANCORA APERTE (istanza di test): generation_failed con chiave Luma sbagliata, "Rifiuta" + webhook, controlli a livello di foto (meglio con le foto THRINAKIE).
7. CORREZIONI A RIGHE PRECEDENTI: il test 360p e' stato proposto da Douglas (Luma), non da Michele: il risultato va comunicato a Douglas. PVS_PARTNER_AGENCY_LIMIT_24H e' un'impostazione di lancio (20 oggi, 2 al lancio), non una voce di backlog. Le righe "DA FARE" sulla pronuncia (voci nuove, IPA) sono superate dal lavoro del 19-20/11.
8. ALTRE VOCI APERTE trovate rileggendo il backlog, NON ancora discusse con Michele: nessuna guardia duplicati sull'API partner (idempotenza per external_ref, serve una decisione); prova generale in produzione (callback, 429, notifiche, failure_code); Director: riparazione JSON con un nuovo tentativo; guardia per stanze principali mancanti; "Rigenera narrazione" su job ancorati cancella la timeline; sicurezza: disattivare la chiave fal inutilizzata e sostituire la chiave del server con una a scadenza; riconciliare la fattura Luma con cost_actual; retention dei backup; domande aperte a Relinx; ascolto dei video 360p da parte di Michele per chiudere il capitolo narrazione; test 360p contro 1080p e "1000k/mese" con Luma.

- 2026-11-20 CORREZIONE alla riga "Guardia duplicati sull'API partner ... nessuna oggi": per POST /v1/videos esiste dal 2026-10-02 la guardia per partner + external_ref (api_server.py, controllo prima della creazione): un job non fallito con lo stesso external_ref viene restituito invece di crearne uno nuovo; un job fallito puo' ripartire. Verificato leggendo il codice, NON con un test: non c'e' un test che lo copra (da scrivere). Restano scoperti: stesso annuncio con external_ref diverso (serve decisione di Michele) e /jobs/from-url. Il limite di agenzia (20 in 24 ore oggi, 2 al lancio) limita comunque il danno.
- 2026-11-20 TEST VECCHI CHIUSI: test_tts_sanitize 19/19 (G3/E1 ora usano un nome che le regole di pronuncia non toccano) e test_selection_report 33/33 (C1/C3 simulano la risposta con la riga ANSWER). Restano da fare: il test della guardia duplicati, il salvataggio dell'esito del webhook, le prove dal vivo sull'istanza di test.

## 2026-11-20 pomeriggio - stato delle voci dopo il deploy f088cce

1. CHIAVI PARTNER: (c) rotazione = opzione A decisa (stesso partner, chiave nuova, storico e limiti restano, la vecchia smette subito, la vecchia resta riconosciuta come "rotated-out" nel log e nell'avviso). Funzione rotate_partner_key e test RK1-RK11 pronti SOLO in sandbox, NON applicati al server: Michele ha deciso di aspettare la risposta di Relinx prima di generare o ruotare qualsiasi chiave. (d) avviso dopo 401: FATTO e in produzione (21619f7), push da confermare. Restano: (a) registro delle consegne, (b) canale sicuro, (e) regola sulle variabili PVS_*.
2. 401 RELINX: ancora aperto, in attesa di Relinx (nessuna richiesta sul server dopo le 09:56 UTC).
3. WEBHOOK: FATTO e in produzione (f088cce): 4 tentativi (subito, 1, 5, 15 minuti), esito salvato nel job, un solo avviso se falliscono tutti, ripresa dopo riavvio. Resta da provare dal vivo un fallimento vero e la ripresa dopo riavvio.
4. DUPLICATI (decisione di Michele 20/11): stesso annuncio con external_ref DIVERSO -> si crea il video e Michele riceve un avviso con i due job (stessa agenzia e stesse foto); non si blocca mai Relinx; il limite per agenzia nelle 24 ore resta. DA COSTRUIRE. Da fare anche il test della guardia per external_ref uguale (esiste dal 2 ottobre, nessun test la copre).
5. TEST VECCHI: chiusi (test_tts_sanitize 19/19, test_selection_report 33/33).
6. ANCORA APERTE (nell'ordine di rischio proposto): prova completa con la nuova narrazione su un video vero; prove dei percorsi di errore sull'istanza di test (generation_failed, "Rifiuta" + webhook, input non adatto); verificare che il controllo dei job bloccati e il tetto di spesa giornaliero (30 euro) avvisino davvero e una volta sola; Director: riparazione JSON con un nuovo tentativo; guardia per stanze principali mancanti; "Rigenera narrazione" su job ancorati cancella la timeline; sicurezza (chiave fal inutilizzata, chiave del server a scadenza); retention dei backup; riconciliare la fattura Luma con cost_actual; limite partner a 2 al lancio (impostazione, non backlog).


<!-- agg-2026-11-20 -->
### 2026-11-20 - Decisioni di Michele
1. Webhook: 3 nuovi tentativi (1, 5, 15 minuti) poi UN avviso all'operatore (confermato dal test).
2. Doppioni: il video viene creato e l'operatore e' avvisato.
3. Consegna all'agenzia: manuale finche' Michele non decide diversamente.
4. Tutte le clip fallite: il job resta in attesa per Relinx, operatore avvisato. Rischio accettato il 2026-11-20 ("Lascia com'e").
5. Due mail per lo stesso problema di clip mancanti: lasciare cosi' (2026-11-20). Difetto minore.
6. Relinx 401: aspettare Relinx, nessuna rotazione di chiave.
7. Documenti (status.md, backlog.md, AUTOMATION_TEST_PLAN.md): aggiornati una volta al giorno.
8. Notifiche: tutte nella dashboard con le azioni importanti aperte in cima (fatto, befba69).

### Voci aperte
- Criteri di rilascio automatico (punto 10): proposta da fare a Michele, decide lui.
- Avviso per il monitor di arrivo clip: da decidere se serve.
- Tetto di spesa: 100 EUR in produzione, valore di lancio da decidere.
- Soglia job fermi 45 minuti provvisoria: rivedere dopo i primi video reali.
- Test P1e del file fake_partial_clips.py da correggere (deve cercare l'oggetto reale della mail e aspettarsi 2 avvisi, non 1).
- Test 360p contro 1080p: attendere il risultato e dirlo a Douglas; considerare in un secondo giro scene note come sicure per misurare i falsi allarmi.
- Segreto di firma dei webhook: chiedere a Relinx.
- Video completo con la nuova narrazione (THRINAKIE, circa 9-12 EUR, rilascio manuale).
- Riparazione JSON del Director con un nuovo tentativo; guardia per stanze principali mancanti; "Rigenera narrazione" cancella la timeline sui job ancorati.
- PVS_PARTNER_AGENCY_LIMIT_24H da 20 a 2 al lancio; consegna sicura della chiave; chiave fal inutilizzata e chiave server con scadenza; retention dei backup; riconciliare la fattura Luma con cost_actual.

### 2026-11-23 - Decisioni di Michele
1. Soglia di allarme Luma: allineata alla ricarica automatica di Luma (sotto 30 USD ricarica 50 USD); scelta 8.000 crediti (circa 24 USD) proposta da me e adottata.
2. Watchdog del battito: approvato ("Ok per ora"), soglia 30 minuti, ripetizione al massimo ogni 6 ore; frequenza giusta (la manutenzione gira ogni 5 minuti).
3. Rilascio automatico: decisione nostra, non di Relinx; proposta dei criteri da fare quando saremo stabili e chiusi i punti chiave.
4. Relinx 401: NON sappiamo se serve una nuova chiave: nessuna offerta di chiave finche' non c'e' un fatto che lo dica (Michele, 2026-11-23: "Facciamo casino. Fermati."). Prima del chase: Michele lo ha gia' fatto, nessuna risposta alle 19:00. Se arriva Relinx: mettiamo in attesa il resto.
5. Test scene sicure: via libera di Michele a procedere senza la sua revisione cieca ("Fai i QC solo in automatico, senza di me. Se possibile."), con la correzione di metodo scritta sopra.
6. 3D: Michele non intende Atlas (Marble e' discontinuato) ma uno strumento economico per costruire una nuvola di punti da una foto. Fattibile: profondita' da fal-ai depth-anything v2 (gia in depth_renderer.py, circa 0,001 EUR a immagine) + proiezione 3D con numpy/OpenCV.

### Voci aperte (nuove o cambiate)
- **Controllo di rotazione con nuvola di punti (3D economico)**: dopo il risultato del giro scene sicure. Test minimo: un clip buono e uno cattivo del primo giro (etichette di Michele come verita'), nuvola dalla foto d'origine, verificare se i fotogrammi in cui la camera gira mostrano contenuto fuori dalla nuvola; costo atteso circa 1 EUR o meno, una sessione. Limiti noti: una sola foto = solo il visibile; focale e scala stimate; profondita' sbagliata su vetri/specchi e ai bordi. Criterio di riuscita da scrivere prima: il numero deve separare i clip buoni dai cattivi. Prezzi di Atlas/Marble: non servono (Marble discontinuato).
- **Integrazione del controllo 360p nelle scene a rischio**, fasi: (1) secondo giro su scene sicure (in corso), (2) modalita' ombra (registra, non decide), (3) azione. Il controllo di rotazione a Claude va tarato sui falsi allarmi prima di (3).
- Watchdog: prova dal vivo con manutenzione ferma >30 minuti non fatta (non la facciamo senza ok di Michele).
- Correggere il commento "USD 18" in credit_monitor.py al prossimo commit.
- Casella "Da fare": chiudere l'avviso disco superato.
- Documenti: applicare agli stessi tre file (status.md, backlog.md, AUTOMATION_TEST_PLAN.md) i testi del 20/11 e del 23/11.
- Voci del 20/11 ancora aperte: criteri di rilascio automatico, tetto di spesa 100 EUR, soglia job fermi 45 minuti, test P1e, segreto di firma dei webhook (da chiedere a Relinx), video THRINAKIE, PVS_PARTNER_AGENCY_LIMIT_24H da 20 a 2 al lancio, chiave fal inutilizzata, retention backup, fattura Luma da riconciliare con cost_actual.
- Domani 24/11 alle 9:00 promemoria: controllare snap_2026-11-24 piccolo, riga Backup verde, riga Disco aggiornata, quando cancellare a mano jobs_2026-11-23_0300.tar.gz; domenica 29/11 alle 9:00: prima mail automatica cifrata.

<!-- DOC-2026-11-24 -->
### 2026-11-24 - Requisiti e decisioni emersi il 23/11 sera
- **QC unico (decisione di Michele)**: una sola chiamata a Claude, al massimo un segnale misurato, una sola funzione di decisione. Nessuno strato in piu'. Candidata: domande extra (N o X) piu' new_max>0.05 (12/15 e 3/25 su 40 clip, soglia scelta sugli stessi dati: indicativa). Stato: NON progettato.
- **Regola per ogni funzione "in misura"**: scadenza o limite di video, poi si rilegge il log e si decide produzione, ricalibrare o togliere. Extra del giudice: 40 clip o 14/12/2026 dall'accensione. Accensione di PVS_STANDARD_EXTRA solo con ok di Michele; prima confronto distribuzione verdetti prima/dopo.
- **plan_check**: togliere dal prompt entro il 7/12 salvo uso emerso. **Nuvola di punti**: scartata, 3D low-cost non perseguito per ora.
- **Relinx**: chiedere quale chiave API usano (attiva pt_54820049); log del 19/11 non disponibile. Segreto di firma webhook e criteri di rilascio automatico ancora da definire.
- **Da fare**: aggiornare E3; correggere commento clip_standard.py ~281 e "USD 18"; riguardare hyf e sdl; promemoria 29/11 09:00 (prima mail cifrata, partita alle 04:30); decidere a mano quando cancellare jobs_2026-11-23_0300.tar.gz; impostazioni di lancio (limite partner 20 a 2, tetto, soglia job fermi 45 min).

<!-- DOC-2026-11-24b -->
### 2026-11-24 (09:56) - Aggiornamento delle voci aperte
- **Fatto 24/11 (cb9c25b)**: test E3 aggiornato, commento clip_standard.py, commento soglia Luma in credit_monitor.py. Domande extra accese in misura, conto alla rovescia dal 24/11 09:52: 40 clip o 14/12/2026.
- **Soglia job fermi 45 minuti**: misurata su 53 sessioni, nessun blocco vero, tenuta; rivedere dopo i primi video reali. Da fare se serve: capire la pausa di 19,7 minuti del job 3844bb19 e controllare che il monitor non scatti durante le pause di rework.
- **In attesa (pilota senza data)**: impostazioni di lancio (limite partner 20 a 2, passaggio ad automatico e soglia piu' alta durante il pilota). fal.ai in ricarica automatica. Relinx in migrazione: nessuna richiesta (chiave API, segreto webhook, criteri di rilascio) finche' non riprendono i contatti.
- **Tue**: etichette di hyf e sdl; cancellazione manuale del tar.gz dopo il 29/11; promemoria 29/11 09:00 impostato e verificato nella lista dei compiti.

<!-- DOC-2026-11-24c -->
### 2026-11-24 (10:10) - Dashboard: collegamento con l'app principale e KPI con andamento (requisiti di Michele, NON progettati)
- **Collegamento dashboard-app (debito gia' elencato il 19/11, voce P5).** Stato verificato nel codice: la dashboard (/operator-page, operator_page.html) mostra per ogni job "Guarda" e "Scarica" (anteprima e download) e "Dettagli/Rivedi scene" dentro la dashboard stessa; "Apri il job" negli avvisi filtra solo la dashboard. L'app principale (ui.html, "/") non ha nessun link alla dashboard e non legge parametri dall'indirizzo (nessun hash o query): un link diretto a un job nell'app NON esiste. Da decidere: (a) pulsante "Apri nell'app" per ogni job (richiede che ui.html apra un job da indirizzo); (b) link dall'app alla dashboard; (c) dove vive la dashboard (aperto dal 30/10).
- **KPI in stile Hostinger**: tessere con il valore attuale e il grafico di andamento in una finestra di tempo scelta (24 ore, 7 giorni, 30 giorni), come la pagina Overview del pannello Hostinger (CPU, memoria, disco, traffico). Richiesta di Michele: 2-3 KPI di esecuzione e di salute. Candidati da confermare: (1) job completati e falliti nel periodo [esecuzione]; (2) durata di generazione per job in minuti [esecuzione]; (3) disco e memoria [salute]. Vincoli: un solo campionatore, estendere health_kpi (oggi ha 14 giorni di campioni del disco) senza una seconda copia; dati nella cartella dati, mai sotto jobs/; nessuna nuova via di notifica. Aperto: scelta definitiva dei KPI, finestre, posizione nella dashboard, durata di conservazione dei campioni. Stato: NON progettato, nessun codice.

<!-- DOC-2026-11-24d -->
### 2026-11-24 (10:30) - Stato delle voci dashboard e debiti
- **Collegamento dashboard-app**: parte (a) e (b) FATTE e pubblicate (aaf8748): "Apri nell'app" dal cruscotto, pulsante "Cruscotto" nell'app. Prova dal vivo di Michele ancora da fare. Aperto: dove vive la dashboard (c). **KPI stile Hostinger**: invariato, non progettato.
- **Debito "punto di ritorno sbagliato in deploy_relinx_prod.sh"**: CHIUSO (34828b5), da riconfermare al prossimo deploy reale.
- **Debiti ancora aperti**: LABEL_TO_CATEGORY inutilizzata, etichetta "max 15" gradi, store_logo_png percorso assoluto, campo overlay nell'audit foto, plan_check (entro 7/12).

<!-- DOC-2026-11-24e -->
### 2026-11-24 (pomeriggio) - Stato e nuove voci
- **Link dashboard-app**: patch d999966 (avviso "Apro il job", anteprime mancanti segnalate, SESSION_KEY in cima). Prova dal vivo di Michele da fare. Causa del primo caricamento con punti interrogativi NON stabilita.
- **Prova end-to-end con provider finti**: fatta e PASS fino al webhook dopo il rilascio (vedi status.md). Debiti: (1) e2e_fake.py generato con sed da prod_dryrun.py, da decidere se metterlo in repo; (2) il finto Claude deve produrre narrazione con fatti dell'annuncio e invito finale, altrimenti l'avvio automatico rifiuta la bozza (C2/C10) e il ramo "avvia da solo" non si prova; (3) start_fake_auto.sh (istanza finta con valori di produzione) generato con sed da start_fake.sh, non in repo.
- **QC unico (requisito aggiornato)**: tre esiti, non due: passa, rifai, chiedi a Michele. Le "allucinazioni passabili" (HYF, SDL: tenda plausibile con rotazione) vanno a Michele, non si decidono in automatico.
- **KPI dashboard stile Hostinger**: richiesta di Michele (esecuzione e salute, finestra di tempo); non progettata.

<!-- DOC-2026-11-24f -->
### 2026-11-24 (sera) - Indicatori KPI: richiesta di Michele, stato reale e cosa resta
- **Requisito di Michele (24/11)**: sette tessere, ognuna con un grafico del valore nel tempo e finestra 24 ore / 7 giorni / 30 giorni: video completati, falliti, tempo di generazione, costo medio per video, % rework, job fermi, salute (disco e memoria). Clic su una tessera apre il dettaglio: costo degli ultimi N video, ultimi N job con rework, job fermi adesso, salute porta alla schermata salute, completati e falliti portano alla lista; percorso a clic con "Indietro", N di partenza 20. Storia 30 giorni (Michele ha chiesto "perche' 14 giorni?": portata a 31 giorni di campioni). Poi: anteprima dei grafici sul cruscotto principale, perche' grafico e notifiche sono la prima cosa che guarda quando gestisce le operazioni.
- **Stato: FATTO e IN PRODUZIONE dal 24/11 18:31 (cb8457b); fascia sul cruscotto verificata da Michele dal vivo.** Dettaglio in status.md (DOC-2026-11-24f). Non arrotondato: il tempo di generazione e' vuoto finche' non finiscono job nuovi; job fermi e memoria hanno storico solo dal deploy; gli orari dei job precedenti sono approssimati (data di creazione).
- **Decisione presa e perche'**: la fascia parte da 30 giorni, non da 24 ore o 7 giorni, perche' in produzione non ci sono job da 7 giorni (pilota fermo) e gli altri due sarebbero sempre vuoti; la scelta e' ricordata nel browser. Un solo calcolo (kpi_stats.py) e un solo grafico per fascia e pagina completa, nessuna seconda versione.
- **Aperto, priorita' bassa**: layout delle 7 tessere (Michele non lo ama); etichette dell'asse (inizio intervalli, non "adesso"); tessera "tempo di generazione": non so ancora come approfondirla (domanda di Michele: nessun dettaglio deciso, esiste solo la lista dei tempi dei job nuovi); valore di N modificabile gia' (10, 20, 50, 100).
- **Domande aperte**: avere un avviso quando un indicatore supera una soglia (non chiesto, non progettato); mostrare i KPI anche per agenzia (non chiesto).
- **Debiti non toccati**: LABEL_TO_CATEGORY inutilizzata; etichetta "max 15" gradi vs 10; store_logo_png con percorso assoluto; campo overlay nell'audit foto; plan_check da togliere entro il 7/12; QC unico a tre esiti non progettato; ricarica automatica fal.ai; impostazioni del pilota in attesa (limite partner 20 -> 2, cap, soglia job fermi 45 minuti); tempo Luma caso peggiore non misurato; pausa di 19,7 minuti del job 3844bb19 non spiegata; conto alla rovescia domande extra in misura (40 clip o 14/12/2026).

<!-- DOC-2026-11-24g -->
### 2026-11-24 (notte) - Ciclo di apprendimento: requisito di Michele e stato
- **Requisito (Michele 24/11):** niente deve dipendere da lui; il QC e' solo il backup se il sistema e' difettoso; si previene, non si controlla; la sua idea: un ciclo di apprendimento su scene, risultati e comandi/selezione scene; Claude vision con la domanda giusta trova piu' di lui, quindi le etichette vengono dal sistema. Richiesta: impostare il ciclo per allucinazioni video e narrazione.
- **Decisioni prese e perche':** (1) niente secondo registro: si estende il registro scene a rischio (la richiesta originale del 4/11 era "un file dinamico che continua a imparare"); (2) divisione per job e verifica su dati tenuti da parte, perche' le scene di un annuncio sono correlate; (3) il ciclo puo' cambiare solo vincoli morbidi (movimento, specificita' dell'ancora, foto alternativa), mai il testo dei prompt; (4) ogni regola applicata ha interruttore, scadenza e ritorno automatico.
- **Stato:** fase 1 offline e sola lettura costruita e provata in sandbox (L1-L12), non eseguita su dati veri; fasi 2 (registrazione), 3 (in ombra, scadenza 40 scene o 14/12/2026) e 4 (applicazione) non iniziate. Dettaglio in LEARNING_LOOP.md.
- **Domande aperte:** volume di dati sufficiente (con il pilota fermo e 116 eventi in due settimane la prima lettura dira' "non abbastanza dati"); seme dai clip etichettati delle prove; quale seconda lettura indipendente della narrazione (costo da misurare); se la scheda fatti con riferimenti aggiungerebbe qualcosa a PVS_SCENE_FACTS (NON confrontata, quindi non proposta).
- **Rischi nuovi individuati (proposte, non ancora nel FMEA con punteggi):** stato interno (status_log) visibile nell'API dei job e forse in quella partner (non verificato per i percorsi partner); deploy che cambia in silenzio PVS_AUTO_START_NOT_BEFORE; fascia KPI vuota nei giorni senza job letta come guasto (risolto con default 30 giorni); nessun avviso di memoria piena; test sul server fuori sincrono con GitHub.

<!-- DOC-2026-11-25h -->
### 2026-11-25 - Documentazione in inglese per un contractor (PIANIFICATO, NON INIZIATO)
- **Requisito (Michele 25/11):** tutti i documenti tradotti in inglese, perche' la gestione di questo sistema sara' probabilmente affidata a un contractor straniero.
- **Ambito da censire (nulla tradotto finora):** status.md (circa 390 KB), backlog.md (circa 255 KB), AUTOMATION_TEST_PLAN.md (circa 137 KB), QUALITY_CRITERIA.md (circa 14 KB), LEARNING_LOOP.md, V2_TEST_PLAN.md, QUALITY_SPEC_FOR_RELINX.md, RELINX_QUESTIONS.md, DPA_DRAFT.md; i documenti del Project (claude/*.md); le istruzioni del Project; commenti e messaggi in italiano dentro il codice. L'interfaccia dell'operatore e' in italiano: tradurla e' una decisione a parte, fuori ambito finche' non decisa.
- **Vincoli:** non tradurre codice, comandi, percorsi, hash di commit, nomi di file e variabili (PVS_*); conservare date, stati e la distinzione "non eseguito"/"eseguito"; controllo automatico che nulla vada perso (stesso numero di sezioni datate, di hash, di righe di tabella prima e dopo); un glossario unico dei termini del dominio (flag, reject, rework, ancora, scena, rilascio manuale, ecc.) deciso PRIMA di tradurre; nessun segreto; gli originali italiani non si cancellano (regola del progetto).
- **Proposta (da confermare):** (1) prima di tutto un documento di onboarding breve in inglese (architettura, deploy, regole assolute come "mai cancellare sotto jobs/" e il flusso con produzione e istanza finta), perche' e' la parte che serve al contractor per iniziare; (2) poi la traduzione completa per sezioni datate, in lotti, con la verifica automatica sopra; (3) dalla data di passaggio l'inglese e' la versione di riferimento e le nuove voci si scrivono in inglese, gli originali italiani vanno in docs/it/; (4) si traduce prima un campione (circa 20 KB) per misurare costo e qualita' e farlo leggere a un madrelingua o al contractor.
- **Costo e tempo: NON misurati.** Solo i tre documenti principali sono circa 780 KB di testo; il costo vero si misura sul campione.
- **Domande aperte:** la repo e' PUBBLICA e i documenti contengono nomi di partner, agenzie, identificativi di chiavi partner e costi: prima di dare accesso a un contractor decidere se i documenti vanno in una repo privata (la traduzione inglese li renderebbe leggibili a piu' persone); il contractor avra' accesso al server? (se si', le regole assolute su jobs/ e sul deploy vanno nell'onboarding); chi mantiene i due livelli durante la transizione; se tradurre anche l'interfaccia.

<!-- DOC-2026-11-25i -->
### 2026-11-25 - Passaggio a un contractor: riservatezza e accessi (PIANIFICATO, NON INIZIATO)
- Requisito (Michele 25/11): la gestione sara' probabilmente di un contractor straniero. Va pianificato insieme alla traduzione (voce 25h) PRIMA di dare qualsiasi accesso.
- Riservatezza dei documenti: la repo e' PUBBLICA. status.md e backlog.md contengono nomi di partner e agenzie, costi, identificativi di chiavi partner (pt_...), indirizzo IP del server, indirizzi email e dettagli commerciali. Decisione proposta: repo PRIVATA prima di condividere o tradurre. Rendere privata non cancella la storia: chi ha gia' clonato la repo la conserva; per questo i segreti, se mai finiti nella storia, vanno RUOTATI, non solo nascosti.
- Controlli da fare (NON eseguiti): ricerca di segreti nella storia git (chiavi, token, password, file .env mai tracciati ma forse committati in passato); elenco di cosa contiene la repo di sensibile; verifica che .env, file password dei backup e file di configurazione partner restino fuori dalla repo.
- Accessi, principio del minimo privilegio: niente accesso root alla VPS di produzione per il contractor all'inizio; utente separato; deploy solo con deploy_relinx_prod.sh; accesso alla produzione dei job (jobs/) in sola lettura o nessuno; l'istanza finta (porta 8001) come ambiente di lavoro sicuro. Regola assoluta da scrivere nell'onboarding: nessun comando che cancella sotto jobs/.
- Chiavi e servizi da ruotare quando il contractor lascia, e da non consegnare in chiaro: Luma, fal.ai, Claude API, Google TTS, chiavi partner Relinx, segreto di firma dei webhook (oggi non impostato), accesso a hPanel, GitHub. Per ogni servizio decidere se il contractor usa chiavi sue di test.
- Contratto e legale (non sono un avvocato): riservatezza (NDA), cessione della proprieta' intellettuale del codice scritto, dati personali (foto e annunci delle agenzie, dati di agenzia): DPA_DRAFT.md esiste gia', da rivedere con un consulente prima di coinvolgere un esterno.
- Ordine proposto: (1) controllo segreti e repo privata; (2) onboarding breve in inglese con le regole assolute; (3) accessi minimi e chiavi di test; (4) traduzione completa (voce 25h).
- Domande aperte: il contractor avra' accesso al server di produzione? chi approva i suoi deploy? un secondo controllo sulle cancellazioni? sorveglianza degli accessi (log)?

<!-- DOC-2026-11-25j -->
## DOC-2026-11-25j - Da fare dopo fasi 2-4 del ciclo di apprendimento
- Deploy in produzione di fasi 2-4: prima prova end-to-end sull'istanza finta con un job, poi deploy_relinx_prod.sh. Fino ad allora la registrazione dei motivi di rifiuto NON raccoglie dati reali. Stato: non fatto.
- Collegare `learning_apply.py check` a un cron (o al campionatore health) PRIMA di accendere PVS_LEARN_APPLY. Stato: non fatto.
- Rilancio periodico di `python3 learning_loop.py jobs` per produrre learning_rules.json (oggi solo a mano). Stato: non fatto.
- Fase 1b: caricare come seme i clip delle prove gia' etichettati (jobs/_test_scratch). Stato: non fatto.
- Tier non noto in pianificazione: decidere se applicare le regole con tier in un secondo punto (scelta del modello) o lasciarle in ombra. Domanda aperta.
- Ri-valutare le righe FMEA toccate (narrazione, registro scene, movimento) e proporle a Michele. Stato: non fatto.

<!-- DOC-2026-11-25k -->
## DOC-2026-11-25k - Dopo il deploy delle fasi 2-4
- Osservare il primo job vero: controllare narration_rejections, learn_shadow e i campi scena nel registro. Stato: non fatto.
- Hold-out troppo piccolo (18 scene): le regole non si possono confermare finche' non cresce; non abbassare le soglie. Stato: in attesa di dati.
- Seme da prove etichettate (fase 1b) per accelerare: non fatto.

<!-- DOC-2026-11-25l -->
## DOC-2026-11-25l - Rivedere complessita' dei moduli e workflow paralleli (richiesta di Michele, 2026-11-25)
- Problema: per ogni piccola modifica si e' aggiunto un modulo invece di aggiornare quelli esistenti. Per un'AI o un umano (contractor) capire cosa succede e mantenerlo diventa sempre piu' difficile, in modo non lineare.
- Gia' emersi: tre copie dello stesso calcolo, due funzioni 'assembla il video', tre meccanismi di rework (vedi disciplina architetturale). Il 25/11 il ciclo di apprendimento ha aggiunto 7 moduli (scene_kinds, narration_log, learning_apply, learning_loop, learning_replay, learning_seed, learning_cycle): da riesaminare anche questi.
- Da fare, nulla fatto: (1) mappa di sola lettura: moduli, righe, chi li importa e chi li chiama; (2) cercare workflow paralleli (manuale/URL, vecchio/nuovo, frontend/backend); (3) per ogni modulo piccolo: fondere in uno esistente, o motivare per iscritto perche' resta separato; (4) regola per il futuro: prima cercare il modulo esistente dove va la modifica, un modulo nuovo richiede una riga di motivazione in status.md; (5) 'mappa dei moduli' in inglese per il contractor (collegata alla voce 25h).
- Vincoli: il percorso di generazione si tocca solo con punto di ritorno e prova end-to-end; nessuna rifattorizzazione senza test che dimostrino lo stesso comportamento.
- Domanda aperta: priorita' rispetto al pilota. Proposta: fare prima la mappa (solo lettura) e decidere dopo.
<!-- DOC-2026-11-25m -->
## DOC-2026-11-25m - Regole del ciclo di apprendimento: permessi, soglie, scheda di approvazione (proposta, NON costruito)
- Livello 0 automatico (esiste): sceglie tra valori gia' esistenti (movimento). Livello 1 chiede una volta: nuovo input (rifare l'ancora, foto alternativa prima). Livello 2 chiede sempre: qualunque testo di prompt o narrazione; il ciclo propone, non scrive.
- Soglie: candidare almeno 10 scene e 5 job distinti (oggi solo scene: lacuna) e 1,5x la base; tenere hold-out almeno 10 scene, 1,3x e 10 punti; applicare in ombra almeno 10 scene, 7 giorni, 1,3x e 10 punti; testo: prova su 10 job senza peggiorare fatti e tentativi. Nessuna risposta in 7 giorni: regola spenta, pipeline mai ferma.
- Scheda sul cruscotto (as-is / to-be): regola in italiano semplice; numeri; 2-3 casi reali di oggi (clip o testo rifiutato con il motivo); cosa cambia (movimento: clip simili gia' fatti con quel movimento, eventuale 1 clip a 360p; narrazione: riga di prompt aggiunta + rigenerazione su 10 annunci passati, vecchio e nuovo affiancati con esito controllo fatti); pulsanti Approva con scadenza, Rifiuta, Servono piu' dati. Costo della prova: da misurare.
- Narrazione: ogni regola dei filtri deve stare gia' nel prompt (prevenzione, il filtro e' il backup). Verifica fatta solo per il prezzo (nel prompt: si). Da fare: verifica di parita' filtri-prompt, poi i codici di rifiuto reali dicono quali regole mancano nel prompt. Movimento: il confronto va fatto dentro la stessa categoria di stanza (oggi e' globale: da correggere prima di accendere).

<!-- DOC-2026-11-25n -->
## DOC-2026-11-25n - Misurare l'ambiente della scena (strada B scelta da Michele, 2026-11-25) - NON costruito
- Perche': secondo Michele il rischio dipende dall'ambiente (profondita', ostacoli, altre stanze visibili come un corridoio, specchi o vetri, bordi scuri), non dalla stanza. Oggi si registrano solo profondita', ancora e lato, tipo di spazio. Specchio non e' nel job_meta; aperture su altri ambienti e bordi scuri non sono registrati.
- Decisione: chiamata separata alla visione, solo registrata, nessun effetto su video, ancora o prompt di produzione (un prompt di produzione non si tocca per fare una misura). Scartata: aggiungere campi alla domanda unica (nessuna chiamata in piu' ma puo' cambiare le risposte sull'ancora).
- Da definire prima di costruire: i campi (specchio o vetro, apertura su altro ambiente, oggetto ingombrante vicino, bordi scuri); costo per foto, da misurare (nessun numero oggi); dove salvarli (job_meta della scena e poi nel registro); una volta per foto, con cache; accordo tra due formulazioni della domanda prima di fidarsi (il giudice cambia verdetto sul 34% dei clip).
- Collegamento: le caratteristiche misurate diventano condizioni delle regole e contesto del confronto tra movimenti (learning_apply.pick_alt_move). Nessuna regola puo' usarle prima di avere dati.
- Stato: non fatto. Domande aperte: priorita' e costo.

<!-- DOC-2026-11-25p -->
## DOC-2026-11-25p - Cosa resta dopo l'implementazione del ciclo di apprendimento
- Osservare il primo job vero in produzione (narration_rejections reali, learn_shadow, campi scena nel registro) e il primo giro del ciclo con la versione attuale (26/11). Stato: non fatto.
- Scheda di approvazione sul cruscotto (livello 1 e 2, as-is / to-be), verifica di parita' filtri-prompt della narrazione, misura dell'ambiente (voce 25n), cron o avviso per i guasti del ciclo: non fatto, vedi voci 25m e 25n.
- Seme fase 1b: ritrovare le chiavi dei round 1103-1105 (leggere il tar da 7,5 GB senza timeout, in background) oppure chiudere. Stato: aperto.
- Spiegare l'aumento del tasso di scene difettose da circa 0,20 a 0,35 (cambio di condizioni?). Stato: non indagato.
- Ri-valutare le righe FMEA toccate e proporle a Michele. Stato: non fatto.

## 2026-11-25 (DOC-2026-11-25q) - open items from the production test job da983c2e
- OPEN (decision needed): when the only photo of a core room (kitchen) is excluded, the fill rule duplicates the living room. Choose: pick another environment, or keep. Not decided.
- OPEN: record the model used per Claude call in claude_usage (today aggregated); decide on temperature 0 for narration (not set, default; unproven benefit; Sonnet 5.5 may reject the parameter).
- DEFERRED by Michele 2026-11-25: historical or architectural facts of a listing rendered without context ("La facciata e' a graffito"); he does not want another prompt rule now.
- OPEN: re-run the same listing in production to verify kitchen present, no furniture, "110 metri quadri"; costs real money, needs Michele's ok.
- OPEN: a real watermark photo is needed to test the new overlay prompt in the opposite direction.

- CORRECTION 2026-11-25 (DOC-2026-11-25q): the OPEN item "fill rule duplicates the living room when the only kitchen photo is excluded" is CLOSED. select_photos_for_scene_count already backfills missing categories in PRIORITY_ORDER (outdoor first when there is no facade). In job da983c2e it filled with a 2nd exterior and a 2nd living only because the kitchen was wrongly excluded (wall notice read as watermark, fixed). No policy decision needed (Michele 2026-11-25).

## 2026-11-27 (DOC-2026-11-27a) - photo ingest fix and QC failure
- DONE+DEPLOYED 2026-11-27: photo_format.py open_upright() is the ONE place a photo is opened. It applies EXIF orientation and converts RGBA/palette/other modes to RGB (alpha over white). Fixes HTTP 500 "cannot write mode RGBA as JPEG" (Zen PNG upload) and the sideways bathroom (EXIF was never applied). Used by trimmed_size and normalize_photo_to_format, so upload, add-scene, redo-batch and scraper are covered. Tests: test_photo_ingest.py 12/12 PASS on the server; before the fix the RGBA case raised OSError (reproduced). Rollback commit 603bd8e. NOT proven: a real Zen upload end to end; JPEG bytes may be stored under a .png extension (pre-existing, downstream effect unverified).
- HIGH PRIORITY, OPEN: clip QC failed on job 575efc11 (bathroom clip rotated 90 degrees with a hallucinated second toilet was accepted). Findings: QC compares the photo + first + last frame only; the photo was already sideways so nothing mismatched; no orientation check; Haiku (claude-haiku-4-5) and Sonnet both counted 1 toilet on 2 and 5 frames (disagrees with the human eye, not provable from frames); QC details are not persisted in job_meta.json; PVS_AUTO_APPROVE_FLAGS can auto-approve flagged scenes. To scope: more frames, orientation/geometry check, persist verdicts, model choice. Requirement must be confirmed by Michele before code.

## 2026-11-27 (DOC-2026-11-27b) - rework on existing jobs, wrong-job marker, small items
- HIGH PRIORITY, OPEN: adding/removing/replacing photos on an existing job must restart assembly (Michele: "permettere di far ripartire l'assemblaggio quando aggiungi o togli foto su job esistente"). Replace = remove + add. Bug: after removals the clip-to-scene map shifts ("Migrated legacy clip scene_NNN.mp4 -> sc_xxx" maps by index). Job 575efc11 kept the facade, lost the bedroom and scene metadata no longer matched the clips (verified 2026-11-27 from clip sizes and a contact sheet). Workaround used: manual ffmpeg concat (demo_v3), outside the app. The up/down arrows (moveScene) exist only before job creation: add them to post-generation rework in the same change. Touches job state: confirm the requirement first, note the rollback commit, PASS/FAIL test plan.
- OPEN: internal "wrong/test job" marker with NO partner webhook (operator reject sends a "failed" webhook) + dashboard filter; needed at ~100 jobs. da983c2e (relinx, done, kitchen missing) stays undelivered until decided.
- OPEN (small): progress text counts from 0 ("clip i of n-1", api_server.py ~4662, 4705, 4784, 4823): show i+1 of n; check ui.html and operator_page.html for the same. Dashboard often shows no scene previews (cause not investigated).

## 2026-11-27 (DOC-2026-11-27c) - automatic declutter (scoped, NOT built)
- Proven by hand on the 575efc11 kitchen: fal object removal + ESRGAN upscale of the whole result (not a mask composite, which left a shiny rectangle) gave a photo Michele approved.
- Workflow: 1) vision inspection lists clutter objects with position and separates clutter from furniture/fixtures; 2) auto-built removal prompt (object list + fixed "change nothing else"; a generic prompt cleaned only the right half); 3) nothing found: photo unchanged, no cost; 4) fal removal then ESRGAN upscale; 5) operator compares original vs cleaned and approves before any Luma spend; original always kept.
- Build ONE shared "remove objects" function with watermark_removal.py (its prompt is hardcoded "watermark").
- Open: fal output aspect 1.85 vs 1.78 (~4% stretch when resized back); per-photo cost cap and Michele's ok on spend; keep operator approval after the pilot (recommended: keep for the Relinx pilot, revisit with data); opt-in per scene vs automatic.
- OPEN: record the model used per Claude call. FMEA rows for QC, rework clip mapping and photo ingest NOT re-scored (S/O/D are proposals until Michele reviews).

## 2026-11-30 (DOC-2026-11-30a) - rework on existing jobs: decisions, step status; premium alignment
- DECISIONS (Michele 2026-11-30): a replaced photo = a NEW scene with a NEW clip (spend confirmed first). A job with 1 scene or few scenes stays valid (manual test / short run): operator's decision. Before generating, WARN (never block) when scenes or seconds are below the EXISTING standard minimum (listing_scraper MIN_SCENES=5 / 25 s; range 5-7 scenes = 25-35 s; nothing redefined).
- DONE+DEPLOYED 2026-11-30 (step 1): clip<->scene binding by id. clip_provenance.freeze_ids() copies scene_NNN clips/audio to their scene_id names and writes clips/.ids_frozen BEFORE any add/remove/redo-batch changes the scene list; after that the by-position fallback is off (a missing id file = no clip, the job stops in review). Assembly, preview and missing-clip check share one resolver. Tests: test_clip_id_binding.py 10/10 + test_clip_provenance.py 28/28 PASS on the server. Rollback 7fcc0b8. NOT proven on a real job yet; jobs already damaged (575efc11) are not repaired; a legacy job whose scenes have no saved scene_id cannot be frozen.
- READY, NOT YET DEPLOYED (step 2): warning below the standard minimum (GET /standard-video reads the existing constants; ui.html confirmBelowStandard before a new job or a draft starts generating). Not applied to rework of an existing video. Tests test_standard_warning.js 10/10 PASS locally. Risk: if the UI default durations are under 5 s a normal 6-scene video could trigger a false warning (unverified).
- OPEN (step 3): narration sync gate. If the narration does not match the scenes/durations (scene count or ids differ from what it was written for, a voice longer than its clip, anchored timeline not matching), neither generation nor reassembly starts until the operator uses "Rigenera narrazione" (pennies of Claude + TTS), or explicitly forces. Only for jobs WITH narration. Check in the existing _rework_gate, no parallel check.
- OPEN (step 4): replace photo (= remove + add at the same position) and the up/down arrows (moveScene) in post-generation rework, in the UI.
- OPEN: keep every attempt of a scene (code review 2026-11-30: a redo with the same scene_id appears to overwrite clip/audio; only previous_verdict is kept). Not verified by a test.
- OPEN, requested 2026-11-30: bring the PREMIUM video (11-13 scenes, ~1 min, URL-scrape only) up to the standard's level of development (id binding, standard-minimum warning, narration gate, rework flows). Premium needs development first; not covered by today's changes. Scope and priority to be decided.

## 2026-11-30 (DOC-2026-11-30b) - step 2 verified, step 3 design finding, repo cleanup
- DEPLOYED + VERIFIED IN THE UI (step 2): the warning below the standard minimum appears (confirm popup) when a new job with 1 scene is generated; OK starts the generation (job 4724f243, a test job, started on purpose by pressing OK), so it warns and never blocks. Server log shows GET /standard-video 200 from the page. NOT tested: pressing Cancel; a normal 6-scene video with the UI default durations (false-warning risk); the other creation paths (narration-first draft, from-url): not covered unless they go through the generate button.
- FINDING (step 3, narration gate): the by-hand remedy for a narrated job already exists in pieces: "Rifai audio" with no scene selected re-records the whole voice (anchored jobs, run_revoice_anchored), and POST /jobs/{id}/narration for manual jobs. But run_revoice_anchored builds the narration for len(job.scenes_config), i.e. the OLD scene list: after removing/replacing scenes the operator cannot re-voice for the NEW list before redo-batch saves it, and redo-batch would be the step blocked by a gate. Circular for anchored jobs. A clean gate needs revoice to take the target scene count (or the new list) and the text to be rewritten for the new scenes (narration text still talks about removed scenes). Not built; design to confirm with Michele.
- OPEN: repo cleanup and handover. 406 tracked files (177 tests, 139 py modules, ~76 patches/backups/experiment scripts, 17 md); api_server.py 5018 lines, ui.html 3709, listing_scraper.py 3486; no ARCHITECTURE.md (status.md 400 KB and backlog.md 275 KB are chronologies, not an entry point). Plan: 1) ARCHITECTURE.md (module map, main flows, entry points, safety rules; zero risk); 2) move patches/backups/experiments to archive/ (move only, no deletion, list kept); production modules are NOT moved (imports); tests to tests/ only after path fixes are proven; 3) splitting api_server.py only after the Relinx pilot, own plan.

## 2026-11-30 (DOC-2026-11-30c) - step 3 (narration gate) WITHDRAWN; narration rules unchanged
- DECISION (Michele 2026-11-30): the narration blocking rules for rework stay IDENTICAL. A gate was built (narration.narration_gate: speech vs total scene seconds, +2 s / -4 s, plus anchored scene-count check; 409 at redo-batch / add scene / reassemble; POST /jobs/{id}/narration/remove) and tested locally (23/23 PASS) and on the server (read-only run over 89 narrated jobs: 86 in order, 3 blocked, all 25 s of voice on 30 s of scenes), but NEVER restarted into production and then reverted (commit 7e309ba; restore point before it a700a22). Code stays in the GitHub history.
- WHY WITHDRAWN: the gate was a SECOND, cruder sync rule next to the real mechanism (speed-ups, slow-downs, lead/trail buffers, fade in/out, sentence alignment in narration.py / scene_timing.py / listing_scraper.py). It ignored that flexibility and broke the architecture rule "no parallel logic". Lesson: never add a narration rule outside that machinery.
- STILL OPEN (unchanged): on an anchored narration job, removing/adding scenes makes the assembly fall back silently to the normal assembly (one log line, run_reassemble_only: timeline targets != scenes != clips). Next step, only if Michele asks: READ-ONLY study of how the existing sync decides and where a job with a different scene list leaves it, then a warning that REUSES those decisions. Possible separate small item: "remove narration" (video without audio) as an operator action, not a rule.
- BUG NOTED, NOT FIXED: DELETE /jobs/{job_id}/scenes/{scene_id} (api_server.py delete_scene) has no scene_id parameter in its signature, so it raises NameError; the UI does not call it (rework uses redo-batch). Verify before touching.

## 2026-11-30 (DOC-2026-11-30d) - rotation: FAILED CHANGE; other items found while deploying
- FAILED CHANGE - recognising a rotated room/object in photos (Michele 2026-11-30: "the app is not able to recognise a rotated environment"; left here, not pursued now). What was built and deployed: a third answer word (upright/sideways/inverted) in the per-photo description prompt, used only by the manual-workflow feedback (`selection_feedback`); the URL/Relinx selection parses it but ignores it. Evidence: simulated rotations of 16 job photos (no bathrooms): 14/16 detected, 0/16 false positives, run-to-run stable 16/16; REAL bathrooms (two photos, rotated 90 and 180 degrees, no EXIF): 0/2 detected (log: orientation=upright, describe_ok=True). Known root cause of the original incident (job 575efc11 scene 5): neither the selection nor the clip QC has an orientation rule; the clip QC compares frames with the photo, so a photo that is already sideways is never contradicted.
- IDEAS, none tried, none decided: (1) relative judgement: send the photo plus its 90/180/270 rotations in ONE call and ask which one is upright (about 3-4x the image cost per photo); (2) explicit cues in the prompt block for small rooms (fixtures rest on the floor) and more reasoning room; (3) an orientation field in the clip QC verdict (`clip_qc_verdict` ignores free text today) as the last net; (4) a "rotate photo" button for the operator. Any attempt needs a measurement on a sample WITH bathrooms/small rooms (photos must be on the server), the LETTURA entry, Opus review, and Michele's ok. Do not touch the text sent to Luma.
- Manual-workflow feedback limits: the block is UI only (a direct POST /jobs/ is not stopped); categories the URL selection drops (aerial, shared areas) are NOT reported in the manual flow (default, Michele did not answer); no "rotate photo" button.
- Orientation in the URL/Relinx selection (discard/replace sideways photos BEFORE narration, K3): NOT done and not advisable until the detection works.
- Per-photo room kind is decided by two different prompts (`_VISION_DESCRIBE_PROMPT` in the URL selection, `ROOM_PROMPT` in `analyse_input`): consolidate ("one question per photo"). The manual flow now calls both for each photo (about 3 model calls per photo: room analysis, description, quality; second look only for renders).
- Log: `selection_feedback` now logs one line per photo; the log has no timestamps; the real cost per `/analyse-image` photo is not logged (add to the existing Claude cost counter).
- Server runs in `screen` (not systemd): fix ARCHITECTURE.md/status.md wording and decide one supervisor. Configuration lives in three places (start.sh 3b, /root/pvs_overrides.env, .env); one place for switches, .env only for secrets, endpoint/script showing effective values (plan P: pvs-status).
- Job 4724f243: cancelled at 35% but job_meta says `running` at 5%; "expired job" requirement (hung jobs reach a final state, Relinx can resubmit the same external_ref) before the Relinx launch; 6 jobs stuck in awaiting_approval 13-27 days.
- Correction of an earlier statement: clip-QC details ARE persisted (`job["qc_results"]` in job_meta.json, index-based, a rework replaces the previous result); "QC uses Haiku" is false: the clip QC uses claude-sonnet-5-5. PVS_QUALITY_MODELS in .env has only Haiku 4.5.
- Small items seen: low-resolution stored images in job 575efc11 (scene_000 620x348, scene_006 600x337); old `KeyError: 'RGBA'` traceback (see status.md); Opus requests R2 (job 4724f243 log lines) and R3 (flag/reject QC table) not run.
- PROCESS: the one-line log addition (commit 3503b7c) went to main without a LETTURA entry or a branch/Opus review (declared in the register); every code change must go to a branch first (Opus rule N3).

## 2026-11-30 (DOC-2026-11-30e) - plan P: what is left
- P7 part 2: Michele logs Claude Code in as pvsdev (browser step), starts it in tmux with `claude --remote-control "PVS"`; then the Opus session drives it. Check that the session can read the project docs (claude/controlli-opus.md, claude/registro-operativo.md) or decide how to give it the sections it needs.
- Run `pvs-deploy` once for real on a docs-only release and register the result (not proven yet); test its refusal path with a job in progress on the fake instance, never on a real job.
- GitHub ruleset on `main` (pull request required) so the pvsdev token cannot push to main; the release runs main as root.
- P11: fake instance as pvsdev (own folder, own venv, no real keys), tests through the API; spending only with Michele's ok.
- P10 (return): remove /etc/sudoers.d/pvsdev, /usr/local/bin/pvs-deploy and pvs-status, `apt remove claude-code` and /etc/apt/sources.list.d/claude-code.list, user pvsdev (its home holds only its working copy and token; revoke the GitHub token first). Do NOT revert .env to 644.
- Update `ARCHITECTURE.md`: server in screen (not systemd), plan P scripts, `.env` mode.

## 2026-11-30 (DOC-2026-11-30f) - after P11
- P11: built and tested on a branch, waiting for Michele's merge. Local access from the iPad is not decided; port 8001 must not be opened to the internet.
- OPEN, numpy: `requirements.txt` pins numpy 1.26.4 but the production venv has 2.5.1, so a rebuild from requirements.txt would not reproduce production. Neither was touched. Decide which version is right and test it before changing either.
- OPEN, fake network leak: `agency_logo.py` (fetch_logo_bytes) downloads with urllib, which `fake_providers` does not replace (it covers `requests`, fal_client, anthropic, smtplib). An `agency_logo_url` on the fake instance makes a REAL outbound request. Own LETTURA needed; until then no logos in fake tests. Same check for other network libraries (the Whisper model download).
- OPEN: the word-timing checks need the Whisper model for pvsdev (free download, to be decided); until then they are NOT RUN, never PASS.
- OPEN: test_data_dir D3 fails (it expects one module to read PVS_DATA_DIR, several do); failed before P11 too. Decide: fix the code or the expectation.
- STILL OPEN: P1e in fake_partial_clips.py (since 2026-11-20); fake_failure_paths T1 still expects `failed` while the job stays awaiting_approval (risk accepted 2026-11-20): align the test with the decision.
- OPEN, privacy: `maintenance_alert_emails.json` is tracked in the public repo and holds an e-mail address. The alerts read it, so moving it is a change of its own; it stays in the git history anyway.
- OPEN: CLAUDE.md still says the register is only in the claude.ai project: point it to `registro-operativo.md`. ARCHITECTURE.md update: see DOC-2026-11-30e.

## 2026-12-01 (DOC-2026-12-01a) - low-priority entries (no code), alert recipient, register path
- CLOSED, several reference photos per room: Kling was disappointing in Michele's tests (reported by Michele, results not in the repo). 2-3 photos of the same room cannot be guaranteed: labels missing or wrong, several rooms of the same category, empty rooms that look alike.
- [R&D] PRIORITY: TEST BEFORE 2027-01-06 (Michele 2026-12-10; was LOW PRIORITY), 3D and tour. Test (Michele 2026-12-11): a navigable reconstruction from the photos of Michele's London apartment. The real development sequence is UNCHANGED: 3D comes after automation and reporting. Previous text: Marble is discontinued; the World Labs Atlas beta is in progress (Michele 2026-12-01). The Relinx tour, possibly in line with the floor plan, comes AFTER the base service is stable with Luma (agreed with Relinx, reported by Michele). This updates the 3D line of 2026-11-06 and point 6 of 2026-11-23, which was about the cheap point cloud (dropped on 2026-11-24).
- LOW PRIORITY, common prerequisite of Atlas and the tour: recognise the rooms, i.e. group the photos of the same room and link them to the floor plan. To be studied READ-ONLY on existing jobs once the base service is stable. Related entries: "Floor plans need their own sub-category" (2026-11-04), open space / one-room flats (2026-11-17). Nothing built, cost not estimated.
- DECISION (Michele 2026-12-01): the address in `maintenance_alert_emails.json` is Michele's, is used for notifications on purpose and is the recipient for ANY alert. Alerts go through the single existing path (`maintenance_scheduler.send_notification`, recipients from `load_alert_emails`): no second list, no second sender. This closes the "OPEN, privacy" line of DOC-2026-11-30f as a separate item; public repo exposure stays under DOC-2026-11-25i (private repo first).
- DONE: the register is now `docs/registro.md` and CLAUDE.md points to it (this closes that part of DOC-2026-11-30f). The ARCHITECTURE.md update stays open (DOC-2026-11-30e).
- OPEN, for Michele: one check on the notification settings; details given in chat, not here.

## 2026-12-01 (DOC-2026-12-01b) - open items after the read-only checks
- OPEN, job state: save `stopped` when the user stops the first generation (LETTURA A, block 84, one line proposed). Needs Michele's confirmation of the requirement, then code on a branch, fake-instance tests S1-S5, a new sub-agent on the diff and Opus's review with the pull request number. This is one cause of hung jobs, not the whole "expired job" requirement of DOC-2026-11-30d, which stays open.
- OPEN, decision: what Relinx should see for `stopped` and `interrupted` (today `processing`, because they are not in the partner mapping).
- OPEN, decision: job 748be538, released but back in review. First find out whether Relinx already has the video. Do not approve, rework or change it until Michele decides. Separate requirement: what may happen to a job after its release.
- OPEN, decision: five other jobs in `awaiting_approval` (0fb0ec48, 10e6e3b5, a49a2b7d, 3fcff5a9, 50472245). No file under `jobs/` is to be deleted. Related: the "wrong/test job" marker (DOC-2026-11-27b).
- OPEN, decision: `plan_check` is due for removal by 7/12, but it is in the same prompt as the extra questions measured until 40 clips or 14/12. Proposal: remove it after that measure is read (LETTURA B, block 85).
- R2 of DOC-2026-11-30d is CLOSED. R3: a first table is in block 83, waiting for Opus.
- STILL OPEN: protection of `main` (DOC-2026-11-30e). A rule that requires a pull request does not by itself prove that only Michele can merge: check the token's limits too.

## 2026-12-01 (DOC-2026-12-01c) - after the saved-stop review
- WAITING: Opus's review, then Michele's merge, of the saved stop. Before any release decide the two points below. No release without Michele's explicit ok.
- OPEN, decision: should a stopped job count as waiting for the operator, at least a partner job, and what does the partner get (status, webhook, new request with the same external_ref, "Rifiuta")? The "possible duplicate" alert tells the operator to stop the job, so this can really happen.
- OPEN, decision: a saved `stopped` job can become deletable earlier (disk above the threshold, no "keep"). More generally, both automatic deletions, old jobs (decision of 2026-11-02) and `_test_scratch`, conflict with the rule of never deleting under `jobs/`.
- HIGH PRIORITY, OPEN: stop the automatic deletion in `jobs/_test_scratch` (LETTURA D, block 90); Michele to confirm the behaviour, Opus too if it touches job data. Until then put nothing there that must be kept. Restoring from the daily copies is a separate decision; those copies are kept for 30 days.
- OPEN, judge: confirm who made the 20 labels, approve or refuse the test (LETTURA C, about 1.6 EUR, cap 3 EUR) and decide how it runs. Until then `plan_check` stays: Michele asked for data first, so the 7/12 date is on hold.
- OPEN, small: overlapping saves between `/stop` and the pipeline; jobs without `cost_actual` count as zero in the 24-hour cap; a first generation can stay `queued` on disk, where the stuck-job check does not look.
- 748be538: Michele is fairly sure it was a test, but its data shows the Relinx partner and an external callback. Leave it as it is.

## 2026-12-01 (DOC-2026-12-01d) - automated agents (Michele), partner states, test files, judge
Agents requested by Michele, NOT designed, no code, priority and cost to be decided:
- AGENT 1, customer service: automated support in the customer's local language for levels L1-L2, with escalation to an operator at L2-L3. To define: the boundary inside L2, channels, languages, what it may read or promise, personal data and privacy, how the escalation reaches the operator.
- AGENT 2, bug log and minor bugs: records bugs and handles the minor ones, with escalation to the operator or the CTO. To define: what "minor" means and who may approve. The review rule, branches, pull requests and "no release without Michele's ok" in CLAUDE.md stay valid.
- AGENT 3, full maintenance: connected to the dashboard data. It also runs a regular assessment to reduce the complexity of the architecture and simplify the workflows, duplications included. Simplicity is already a working principle, but a regular simplification and clean-up check is wanted. Any correction goes through the EXISTING lists and action plans (backlog, bug fixes): no parallel list and no direct change by the assessment.
  - Existing pieces to extend, not copy: `maintenance_scheduler`, `health_kpi`, `kpi_stats`, `operator_inbox` and the single notification path. Related: DOC-2026-11-25l (module complexity and parallel workflows), repo cleanup (DOC-2026-11-30b), contractor access (DOC-2026-11-25i).
- Common to all three: few alerts, as stable and autonomous as possible (Michele 2026-12-01). The absolute rules on `jobs/`, spending and releases apply to agents too.

Decisions and open items:
- DECISION (Michele 2026-12-01), partner states: the partner sees `processing` until the video is released or the job fails; a stopped job is `processing` too. LETTURA E, block 93, no code. Before the code: Michele confirms the details. Before the release: Relinx is told that `in_review` is no longer sent. OPEN: a released job that goes back to review.
- BACKLOG: time limits for jobs that stay in `processing` too long (Michele: to be decided later). Same topic as the "expired job" requirement of DOC-2026-11-30d.
- OPEN: should a job stopped by the operator stay in the pending list, with an alert for partner jobs? Proposed, no explicit answer yet; Opus is asked in pull request 3.
- REQUIREMENT (Michele 2026-12-01), test files: the automatic clean-up stays, with few alerts. Proposal in LETTURA F, block 94: move to a recovery folder outside `jobs/`, then delete there after an expiry (proposed 14 + 30 days, to be confirmed). Copying the old files from the backups: plan ready, not run.
- APPROVED by Michele, NOT RUN: judge test, cap 3 EUR (`exp_rejudge_prod.py`, block 92). Michele starts it as root. OPEN: who made the 20 labels. `plan_check` stays until the results are read.
- 748be538: no partner request in the app log, but the log starts after the job. Its data points to the real Relinx channel and shows no sign of a simulation (block 91). Only Relinx can confirm whether it was their test. Not touched.

## 2026-12-01 (DOC-2026-12-01e) - delivery control, retention, judge
- HIGHEST PRIORITY, OPEN: fix the delivery control defect (LETTURA H, point 1, block 100; details out of the public repo until the fix). Needs Michele's confirmation, a new sub-agent and Opus. Proposed before the next release that touches Relinx.
- HIGH PRIORITY, OPEN, decision: rework after the release (LETTURA H, point 2): what the partner sees and whether the new video needs a new release. Includes 748be538.
- OPEN: one rule to choose the right job for GET by external_ref, duplicates and repeated requests (LETTURA H, point 3).
- WAITING, partner states: Opus's review, then Michele's merge. Relinx must be told before the release. Opus and Michele: does the Phase B exit rule count only `completed`?
- OPEN, decision: one table of retention times (photos, videos, links, test data, backups, test instances), agreed with Relinx where it concerns their data, then the code (LETTURA G, block 97). Includes the early deletion of jobs when the disk is full and the manual tar file of 2026-11-23, which has no expiry. The DPA draft needs a legal review.
- ON HOLD: the test-file clean-up of LETTURA F (14 + 30 days) and the copy from the backups, which needs its own expiry. Until then the 3-day deletion stays active. The first daily copy that holds these files expires around 2026-12-23.
- OPEN, small: the operator dashboard counts waiting jobs with its own rule (no `stopped`, no `interrupted`); the help text of the library banner does not mention stopped jobs; "Rifiuta" does not accept `stopped`.
- Judge: results to be read when the test ends. The 20 labels cannot decide anything until Michele confirms them or watches the clips again.

## 2026-12-01 (DOC-2026-12-01f) - decisions for Michele, and changes Relinx would see
- SUPERSEDED: the partner-state change of DOC-2026-12-01d/e (no `in_review`) is removed. It can only come back as a proposal to Michele, then to Relinx. Pull request 5 no longer waits for Opus.
- HIGHEST PRIORITY, OPEN: delivery control defect. Michele confirmed the requirement. The full solution (block 105) still needs Michele's decision, and Relinx's agreement where Relinx sees a change. No code yet.
- OPEN, rework after the release (LETTURA I, block 104): Michele agrees that a new release is needed. Proposed: same id and link, internal versions, v1 available until v2 is released, then a new `completed` webhook. Michele chooses what Relinx sees during the rework, then Relinx must agree.
- OPEN, "expired job" rule (Opus's opinion, not decided): after a time limit, a job that is still stopped becomes final and Relinx can request the same listing again. Michele decides the limit and the state, then Relinx must agree.
- OPEN, decision for Michele: one alert when a partner job is stopped (Opus's opinion) or no new alert (Michele's earlier answer). Today: no alert.
- OPEN, decision for Michele: in the Phase B rule, count as success only a video delivered (`completed`) within the agreed time; failed, expired or stuck in review count against (Opus's opinion). The written rule is unchanged.

## 2026-12-01 (DOC-2026-12-01g) - decisions by Michele
- APPROVED, TO DO: one alert when a partner job is stopped, none for the other jobs (not visible to Relinx). LETTURA before the code.
- APPROVED, LETTURA first: delivery control defect, operator side (block 105). The partner side waits for Relinx's agreement.
- APPROVED by Michele, WAITING for Relinx: a new release after a rework, with v1/v2 and `completed` during the rework (LETTURA I, block 104).
- APPROVED by Michele, WAITING for Relinx: a job stopped for 7 days becomes `failed`, and Relinx can request the same listing again. The LETTURA must define the failure code, the webhook, the start of the 7 days and what happens to the clips (nothing is deleted).
- DECIDED: the Phase B rule counts as success only `completed` within the agreed time; failed, expired or stuck in review count against. OPEN: the time. Until it is set, the rule cannot be applied. SUPERSEDES "completed/in_review" in the Phase B exit rule.
- Judge: read the single answers (block 7) to see the direction of the 14 verdict changes, then propose what to do with `plan_check`. The labels still cannot decide anything.

## 2026-12-01 (DOC-2026-12-01h) - stop alert
- BUILT, waiting for the merge: the stop alert for partner jobs. Opus's review is not needed.
- OPEN, small, existed before: the property name is not escaped in the operator mails; the alert mail has no explicit time limit; `/stop` accepts any status, and a draft stopped earlier stops again before its first clip; the inbox entry for a stopped job stays open after a resume.
- OPEN, delivery control defect: the private reading for the operator side is ready (LETTURA K). Michele chooses the duration and whether clips and photos are included; then Opus reviews it. No code.

## 2026-12-01 (DOC-2026-12-01i) - on hold and open
- ON HOLD by Michele, NOT sent: the message for Relinx, which also covers retention. The partner-side delivery fix, v1/v2, the 7-day expiry and the retention times wait for it. Bring it up again when the Relinx work restarts.
- OPEN, low priority, no spend: Michele watches the 11 clips whose verdict was the same in both runs with the plan and changes without it, without seeing the answers. Then decide what to do with `plan_check`, which stays until then. The learning loop also reads these records, so changing the question would make old and new data not comparable.
- REQUIREMENT (Michele): the future operator will probably use a phone. Operator pages, players and downloads must work on a phone, and access must not depend on the IP address.
- DECIDED: the Phase B time (AUTOMATION_TEST_PLAN.md, DOC-2026-12-01i). SUPERSEDES "OPEN: the time" in DOC-2026-12-01g.
- OPEN: duration and scope of the temporary operator links (LETTURA K, private). Michele asked for an explanation; not confirmed, no code.

## 2026-12-01 (DOC-2026-12-01j) - access and delivery
- URGENT, waiting for the merge and the release: the operator key check (register blocks 110-111).
- HIGH PRIORITY, next: the remaining access cases and the temporary links for videos, clips and photos (LETTURA K, approved by Michele: 1 hour; the pages must not ask for the password at each action). The first version exists only locally; its review asks for changes. Needs a new sub-agent and Opus.
- DECIDED by Michele: the partner download works only after the release, without waiting for Relinx (SUPERSEDES the wait in DOC-2026-12-01g and DOC-2026-12-01i for this point only). Separate pull request, with a new sub-agent and Opus. Relinx will be informed.
- OPEN, small, existed before: `get_current_partner` uses `request.url.path` for logs and alerts, so an invalid Host may give an error instead of a 401, and the path is not escaped in the mail.
- OPEN, existed before: test_preview_proxy M5 and test_editjob_race fail on main.

## 2026-12-01 (DOC-2026-12-01k) - after the release
- CLOSED in code and deployed: the operator key check of register block 110 (SUPERSEDES "waiting for the merge and the release" in DOC-2026-12-01j). The remaining access cases and the temporary links stay HIGH PRIORITY, next.
- OPEN: Michele checks on iPad and phone that the job list opens. The first real stop must be checked: the saved state, the waiting list and, for a partner job, one alert.

## 2026-12-01 (DOC-2026-12-01l) - temporary links
- Waiting for Opus, the merge and the release: LETTURA K (SUPERSEDES "the first version exists only locally" in DOC-2026-12-01j). After the release: Michele reloads every open page and runs the 4 checks on iPad and phone (AUTOMATION_TEST_PLAN.md, DOC-2026-12-01l).
- NEXT: the partner download only after the release (separate pull request, new sub-agent and Opus).
- OPEN, low priority, from the reviews:
  - a good link answer is dropped if a newer request for the same element fails (fixed by the next check);
  - a video that was playing when its link expired can start again much later, when the page is shown; a tap on Play during an outage is forgotten;
  - a file that keeps failing waits up to about 10 minutes, also when the page is shown again;
  - clip_review: two link failures close together switch to the heavier original; if the shared script does not load, the message is misleading;
  - a "Guarda" tab shows raw error text after one hour or a restart; a new element for the same clip after a rework can show the old browser copy (existed before); HEAD passes the link check, but the routes answer 405.

## 2026-12-01 (DOC-2026-12-01m) - after the release 152dbe1
- CLOSED in code and deployed: the temporary links (LETTURA K) and the remaining keyless access cases (SUPERSEDES "waiting for Opus, the merge and the release" in DOC-2026-12-01l). OPEN: the 4 checks on iPad and phone.
- Waiting for Opus, the merge and a release ok: the partner download only after the release (register block 116; SUPERSEDES "NEXT" in DOC-2026-12-01l). Relinx must be told; the message is not sent. Rework after the release and the choice by external_ref stay open.
- HIGH PRIORITY, OPEN: the stop has no effect on a rework, which goes on and costs money (seen on 748be538). Also, `cancel_requested` stays saved after it. LETTURA first, with a proposal to Michele before any code (job state and cost).
- OPEN, decision for Michele, 748be538: scene 4 has a new clip rejected by the QC, which replaced the old one. A file with the same date and size as the old clip is in `video_before_trim_20261117_1819` (content not compared). Do not approve, rework or reassemble until it is decided.
- OPEN: in "Dettagli" the listing photos are empty. They come from external addresses (not changed by pull request 10). Cause not known.
- OPEN, low priority, read and not reproduced: `_save_job` logs a failed write but does not report it, so a release can be lost after a restart. Also, malformed job data can give 500 instead of 400 on the partner download (seen in the review).
- NEXT after the partner download: uploads over HTTPS (nginx limit, root block for Michele), then protection of `main`.

## 2026-12-02 (DOC-2026-12-02c) - end of day
- CLOSED in code and deployed (ca389d0): the operator page updates the status with "Dettagli" open; progress messages count scenes from 1 (register blocks 135-137). OPEN: Michele's check on the real page during a generation.
- CLOSED and deployed (4952821): release time and time per step (`released_at`, `kpi_stats.step_times`, `python3 kpi_stats.py JOBS_DIR`). First real data (job 0ad424d8): automatic 23.2 min, operator 4.5 min (register block 134).
- CLOSED: paid end-to-end partner test, P1-P6 PASS, 8.95 EUR (register block 134). Limit: public site photos (1024x768), not Relinx originals.
- CLOSED: nginx upload limit 420 MB on the HTTPS API (register block 137). NEXT: protection of `main`; then the proposals on the operator key and port 8000 (no firewall change without Michele's ok).
- DECIDED (Michele): delivery promised to Relinx "within 2 working days" while the release is manual; pilot 1 agency, 2 videos a day. Relinx message drafted and kept by Claude (not in the repo); Michele sends a short version once the flow is sure.
- DECIDED (Michele): videos belong to the agency, which pays; Relinx will send its existing data release (date unknown).
- OPEN, feature (Michele, extends "watermark/logo come funzione" of 2026-11-17): handling of banners and watermarks in the generation. Today the photos are excluded. Real case: Thrinakie listing 2, "idealista" on 15 of 17 photos, the job fails "0 foto utilizzabili".
- WATCH, no change: watermark false alarms. On 2026-12-02 the judge was right on 18 of 18 photos (the 3 doubted photos have a faint mark).
- OPEN, decision for Michele: the partner limit per agency in production is 20 a day (raised for the pilot); the value agreed with Relinx is 2.
- OPEN, existed before: test_editjob_race.js and test_preview_proxy fail on main; the operator page in "light" mode does not update links and the "Automatico" column until the panel is closed (by design).

## 2026-12-02 (DOC-2026-12-02d) - after the orientation work
- OPEN, MEDIUM (Michele): portrait handling (framing and camera moves for portrait photos/videos). Today portrait photos are discarded in the selection.
- OPEN, low: the manual workflow still uses the old orientation word (method A, 56/90) in `selection_feedback`; switch it to `photo_turn` (method B) if wanted.
- OPEN, low: the video cut (`photo_format.border_box` default) does not tolerate a JPEG-blurred frame edge; the orientation check does (`soft`). Decide whether the cut should too (it would change Relinx padding trims: measure first).
- OPEN, decision with Relinx: `unsupported_format` (job-level portrait vote, still in place) reaches Relinx as `generation_failed`; mapping it to `input_not_suitable` needs Relinx's agreement.
- OPEN, cleanup: `DELETE /jobs/{id}/scenes/{scene_id}` is broken and unused; `test_luma.py` is a paid tool, not a test; server address and emails in public files; test_data_dir D3.

## 2026-12-02 (DOC-2026-12-02f) - render recognition (Michele)
- OPEN, quality: improve render recognition. Michele has seen BOTH cases: (A) a render passed and reached a video; (B) a real photo was excluded as a render. Today: one Sonnet question per photo + a second look on interiors (since 2026-11-17); 49 of 821 Relinx photos excluded as "illustrazioni o render"; never measured. First step (free): check by eye the 49 excluded photos (false alarms) and the selected photos of finished videos (missed renders), as done for watermarks on 2026-12-02; then a measured prompt change if needed (Opus review).

## 2026-12-03 (DOC-2026-12-03a) - after the narration re-sync work (branch scenes-after-generation, NOT merged)
- NEW, to verify: reordering or replacing photos of an ANCHORED DRAFT (link/Relinx job before the first generation) may leave the narration written for the old order: the first generation's assembly is not `run_reassemble_only`, so the `narration_stale` mark is not used there. Check on the fake instance with a draft, then decide.
- NEW, small: the room of a replaced photo is inherited from the scene it replaces, not recognised (the classifier works on listing URLs only). A photo of another room on an anchored video would be narrated as the old room.
- Open for Michele: hide arrows / "Sostituisci foto" on partner videos already released (Relinx would see processing -> completed again)? Optional per-job rework spending cap (`PVS_REWORK_MAX_COST_EUR`, today off).
- NEW, medium (Michele 2026-12-03: "la narrazione deve avere la stessa tolleranza delle scene"): the anchored narration works only with 6 scenes (3 blocks x 2 sentences, `per = n // 3` in scene_timing / revoice_blocks / _block_narration). Today the standard selection always gives exactly 6 (backfilled), so the automatic flow is consistent; 5 or 7 scenes happen only when the operator removes/adds a scene on a generated video (refused on anchored jobs for now). To do: uneven blocks (2+2+1, 3+2+2) in the planner and the prompt; narration rules change -> LETTURA, Opus review, real test with Michele's ok (about 0.30 EUR per try). MIN_SCENES/MAX_SCENES 5-7 belong to the old single-text path.

## 2026-12-03 (DOC-2026-12-03c) - after the versioned-delivery release (a645de9)
- OPEN (Michele): the delivered copy (`delivered.mp4`) is today kept for EVERY delivered partner video, also when identical to the final video (double space). Make it temporary: create it only when a new version is started (or drop it when identical), remove it after the new version is released. Only Michele removes files under jobs/.
- OPEN (Michele): clean up operator-inbox items that reopen when `released` goes back to false on a new version (`operator_inbox.is_resolved`, not verified).
- DECIDED (Michele, "per ora tutto manuale"): new versions of delivered videos are released by hand. Before switching release to automatic: a phased analysis of which cases become automatic and which stay manual. If automatic mode is ever turned on before that, `release_rule.releasable` must exclude `delivered_count > 0`.
- OPEN, small (Opus PR 25): note in the `_sync_delivery_state` docstring that the file mtime is the version signal. Alert when a job with `narration_stale` is held after a restart (Opus PR 24).
- DONE, verified in production (Michele, 2026-12-03, job 8d16bad9, 360p, never released): reorder + «Sostituisci foto» on one scene -> one clip regenerated (Luma direct), narration rewritten for the new order (log: "narration rewritten for the new scene order ... Claude 0.0240 EUR", 6 targets), anchored timeline used, narration applied, status done, not released (manual mode), no webhook. Michele checked the video: ok.
- NEW, MEDIUM (Michele): the same portrait rule as the automatic selection on manual changes. On 8d16bad9 a portrait photo given with «Sostituisci foto» was accepted, cut to landscape, with a non-blocking low-resolution warning; the selection discards portrait photos. Apply the selection's portrait check (one shared function) to «Sostituisci foto», added scenes and manual uploads; LETTURA first.
- NEW, backlog (Michele): resolution choice in the single-job page (1080p default, 720p, 360p) for generated clips, instead of the server-wide PVS_LUMA_RESOLUTION; the chosen value goes in `luma_resolution` and in the cost estimate (720p price not measured yet: priced like 1080p until measured). Today a redo on a 360p job makes a 1080p clip (seen on 8d16bad9).
- PRIORITY NEXT (Michele chose option 1 over the single-text fallback): anchored narration for 5-7 scenes (see DOC-2026-12-03a), so scenes can be removed/added on generated videos.
- DECIDED (Michele, 2026-12-03): photos with watermark, logo or banner stay DISCARDED (no removal in the generation) until the quality of a removal is guaranteed (tree smeared by the removal on 2026-10-29, BK). A listing with too few clean photos keeps failing with "0 foto utilizzabili" (Thrinakie listing 2). The 2026-11-17 item "handling of banners and watermarks in the generation" is PARKED, not dropped.
- NEW, backlog (Michele): automatic declutter (remove clutter/objects from a room photo before the clip), if feasible. Same family as the "remove objects" item (one shared function with watermark_removal.py, whose prompt says only "watermark") and the furniture-removal proposal; same quality risk as the watermark removal: measure on real photos before any use.
- NEXT, in order (Michele ok): (1) the room of a replaced photo recognised instead of inherited (DOC-2026-12-03a), (2) anchored narration 5-7 scenes. Low, optional: merge the two overlapping vision questions (Sonnet banner, Haiku overlay).

## 2026-12-03 (DOC-2026-12-03d) - after the Relinx live test (job b263110d)
- DONE, verified in production: Relinx live API test. Request 16:07, auto-start, 1080p anchored, 6/6 scenes QC pass first time, release by Michele 16:31 (24 min from request), "completed" webhook delivered at the first attempt (HTTP 200), delivered copy made (count 1). Cost 8.875 EUR: Luma 6.62 (75%), infrastructure share 1.74 (VPS / jobs of the month), Claude 0.51.
- OPEN, decision for Michele/Relinx: webhooks are sent UNSIGNED (WEBHOOK_SIGNING_SECRET not set, root setting). Ask Relinx whether they want to verify a signature.
- NEW, plan (Michele + Relinx): one video per pilot agency, to show to the agencies.
- NEW, feature (Michele + Relinx): the agency proposes the pronunciation of its own name (today the operator validates it in the dashboard). Anything Relinx sees: agree the field/flow with Relinx first.
- NEW, PRIORITY (Michele: "il problema piu grosso è il costo"): reduce the cost per video (~9-10 EUR). Levers, to measure: 720p clips (Luma price to be measured; ~4x cheaper by Luma's list, quality lower), 720p + upscale to 1080p, a volume price from Luma, the infrastructure share falling with volume, the Claude calls (0.51).

## 2026-12-03 (sera) - aggiunte
- `scraper_site_requests.json` e' scritto dal server ("sito non supportato") ma e' tracciato nel repo: una richiesta blocca `pvs-deploy` (successo il 2026-12-03, blocco 161). Proposta: toglierlo dal repo (.gitignore) lasciando il file in produzione.
- Quota server (note Opus PR 29, decisione di Michele): (1) il job prezzato conta se stesso (N video = N parti; oggi 1,74 / 34,79 / 17,40 EUR con 0 / 1 / 2 altri video); (2) escludere i video di prova (simulatore, agenzia PVS DRYRUN) dal conteggio.
- 720p + ingrandimento Topaz: video intero fatto (9da3088e, blocco 160), differenza "leggerissima" per Michele, mandato a Relinx per parere. Predefinito resta 1080p. Eventuale prova di un ingrandimento meno aggressivo (altri modelli Topaz / ingrandimento semplice) su una clip nuova, circa 0,40 USD, solo con ok.
- Simulatore Relinx: per video da mostrare usare DRYRUN_AGENCY_NAME con il nome vero (e DRYRUN_AGENCY_EXT diverso, per non rinominare l'agenzia di prova).

## 2026-12-04 - cause dei rifacimenti (statistica in sola lettura, registro blocco 165) e azioni di prevenzione
Dati: 61 video con costo reale registrato (533 EUR in tutto, prove comprese); rifacimenti 30,2 EUR (5,7%), di cui clip 29,8 EUR e voce/testo 0,4 EUR. 17 video su 61 con almeno una clip rifatta; 27 scene rifatte su 340 (8%). Limiti: il motivo di un rifacimento manuale NON viene salvato; per ogni clip resta solo l'ultimo verdetto del controllo; il registro eventi (`scene_risk_events.jsonl`) parte dal 2026-11-04 (25 video, 154 clip).
Controllo clip alla prima generazione (154 eventi): 117 ok, 19 dubbi, 6 scartate (17% non ok). Per tipo di scena non ok: esterni/vista dall'esterno circa 30% (outward_view 8 su 22, exterior 5 su 18, outdoor 6 su 21); interni 8-17%.
Cause nei verdetti non ok (78 clip, una clip puo' averne piu' di una): struttura inventata ai bordi (porte, finestre, muri, scale) 48; arredo/oggetti inventati 20; "possibile figura umana poco chiara" 15 (meta' nei bagni, molte probabilmente falsi allarmi); deformazioni 9; insegne/scritte deformate circa 3; stanza diversa 3.
Narrazione: i rifacimenti costano poco (8 rifacimenti della voce, circa 0,10 EUR in tutto): pronuncia (fd52a881), nome agenzia di prova, nuovo ordine delle scene.
Azioni di prevenzione (NUOVE, da misurare prima di cambiare qualcosa; ogni prova a pagamento solo con ok):
- PREV-1 (prima per costo): esterni e viste dall'esterno. Misurare se un movimento piu' corto o piu' lento (meno spazio fuori dalla foto scoperto) riduce le strutture inventate; outward_view e' il movimento con piu' scarti (4 su 22).
- PREV-2: strutture inventate ai bordi. Verificare quanti casi vengono da movimenti che scoprono zone fuori dalla foto (walk_in_explore 7 su 43 non ok, subtle_rotate 3 su 31) e se una regola di movimento per tipo di foto li evita.
- PREV-3: allarmi "figura umana poco chiara", soprattutto bagni (specchi?). Contare quanti sono falsi allarmi (gratis, a occhio sulle clip esistenti); se lo sono, la domanda va resa piu' precisa (regole del controllo qualita': revisione Opus).
- PREV-4: salvare il MOTIVO di ogni rifacimento (scelto dall'operatore in una lista breve, oppure il verdetto del controllo che l'ha causato), cosi' la prossima statistica e' completa.
- PREV-5 (narrazione): pronuncia proposta dall'agenzia (gia' in backlog, da concordare con Relinx); tenere il nome vero dell'agenzia anche nelle prove (DRYRUN_AGENCY_NAME, gia' fatto).
- AGGIORNAMENTO 2026-12-04 (Michele: "scomponi meglio le cause di allucinazioni", registro blocco 165b): le 78 segnalazioni rilette una per una (testo completo del controllo) e assegnate a UNA causa probabile ciascuna:
  - C. dettagli VISIBILI nella foto cambiati o inventati (sedia in piu', frigo al posto di un mobile, colore del divano, mattoni diventati legno): 26 (1 scartata). Causa: il modello video "reinventa" i dettagli; peggiora con movimenti lunghi (walk_in_explore 11 su 26).
  - A. la camera SCOPRE zone fuori dalla foto e il modello le riempie (porta o finestra al bordo, "probably out of view"): 21 (2 scartate, entrambe per il limite del 20% fuori campo). Causa: movimento che esce dalla foto (walk_in_explore 8, outward_view 7).
  - B. la camera si sposta TROPPO: l'inquadratura finale e' un'altra (primo piano di un muro, vista a livello strada): 12 (4 scartate). Quasi solo esterni (8) con approach_facade (7) e subtle_rotate (4).
  - D. scena rotta / posto diverso: 5 (4 scartate). 4 su 5 in job vecchi senza categoria (foto "arancione"/campo grigio): probabile problema della foto di partenza.
  - G2. "figura umana poco chiara" da sola, nessun altro problema: 7 (0 scartate): probabili falsi allarmi (bagni, facciate). G1. persona/sagoma reale: 2 (scartate).
  - E. deformazioni/sbavature 2; F. insegne/scritte 2; non spiegata 1.
  - Clip con allucinazione (A-E) per movimento: outward_view 29% (13/45), walk_in_explore 23% (24/104), approach_facade 22% (9/41), subtle_rotate 17% (14/81), walk_in_gentle 6% (4/65).
  - Azioni (sostituiscono PREV-1/PREV-2 sopra, stessa priorita'): PREV-1 esterni (B): movimento piu' corto su approach_facade/subtle_rotate per le facciate. PREV-2 bordi (A): limitare quanto la camera esce dalla foto (oggi solo il controllo del 20% DOPO la clip). PREV-2b dettagli inventati (C): provare walk_in_gentle al posto di walk_in_explore negli interni (6% contro 23%), da misurare su poche clip con ok. PREV-3 resta (G2). PREV-6 nuovo: controllo della foto di partenza per i casi D.
  - Limiti: una sola causa per clip, scelta a mano leggendo il testo del controllo; per ogni clip c'e' solo l'ultimo verdetto; il confronto tra movimenti non tiene conto della stanza (gli esterni usano movimenti diversi dagli interni).

## 2026-12-04 (sera) - rifacimenti: la leva e' la FOTO (registro blocco 171)
Sintesi delle prove: con Luma il testo del prompt sposta poco (giri A/B 1-5: nessuna variante migliore in modo distinguibile dal caso; stessa scena difettosa con ogni prompt; il supporto Luma conferma che il modello inventa cio' che non vede). La foto e il movimento decidono. Dati nuovi (130 clip di prima generazione): foto "deep" 23% non ok contro 7% medium e 0% shallow (p=0,007); stanze con 4+ foto tra cui scegliere 5% contro 21% (p=0,02).
- LEARN-SEL-1 (prima, costo zero): la classifica delle foto premia oggi "un punto LONTANO dalla camera". Proposta da misurare: a parita' di stanza preferire una foto di profondita' media (non deep). Cambia il testo mandato a Claude per la classifica (non quello di Luma, non la narrazione): serve ok di Michele. Prima prova in ombra: registrare quale foto avrebbe scelto la regola nuova, senza cambiare la scelta.
- LEARN-SEL-2: profondita' delle candidate. Oggi la profondita' e' letta solo per le foto gia' scelte (analisi della scena). Per usarla nella scelta serve leggerla anche per le alternative (stessa chiamata, piu' foto: costo da stimare prima).
- LEARN-SEL-3: il ciclo di apprendimento (learning_loop / learning_apply) oggi impara solo il movimento. Aggiungere la foto come leva: registrare per ogni clip la profondita', il numero di candidate e la causa (PREV-4), e proporre regole "con foto deep in questa stanza scegli l'alternativa medium" con le stesse soglie gia' decise (5 job, hold-out, ombra, ritorno automatico).
- LEARN-SEL-4: foto alternativa automatica dopo due rifiuti (PVS_AUTO_ALT_PHOTO=1): scegliere come alternativa una foto NON deep quando c'e'.
- Esterni (B): con facciata "deep" accorciare il movimento resta PREV-1; outward_view 38% non ok alla prima generazione (8/21).

## 2026-12-08
- TEST-5SCENE: prova vera di una narrazione a 5 scene (prima generazione o togliendo una scena da un video esistente, ~0,30 EUR, serve ok). PR 35 e' in produzione dal 2026-12-08 senza che una narrazione a 5 scene sia mai stata ascoltata.
- LEARN-SEL-1: ok di Michele 2026-12-08 per la prova in ombra (registrare quale foto sceglierebbe la regola "profondita' media", senza cambiare la scelta). Da fare: LETTURA, poi codice, revisione, PR.
- TEST-5SCENE su cc33f8af (proposta Michele 2026-12-08): il video ha due scene esterne (1 esterno, 6 spazio esterno) con bassa risoluzione dovuta al watermark della foto. Togliere la scena esterna peggiore prova insieme la narrazione a 5 scene e toglie il difetto. ~0,30 EUR (voce + Claude, nessuna clip), serve ok di Michele al momento del lancio.
- AGENCY-PROFILE (idea Michele 2026-12-08, NON ora): impostazioni per agenzia raccolte all'iscrizione (via API partner o modulo), poi applicate in automatico a ogni video: (1) pronuncia del nome agenzia, confermata ascoltando un campione; (2) lingua della narrazione (it/en, poi altre): stesso flusso di oggi, la narrazione viene scritta direttamente nella lingua scelta e la voce e' presa dalla lingua (es. en-US-Chirp3-HD-Aoede); (3) testo in sovraimpressione si/no e stile (stanza + un dettaglio, solo fatti dell'annuncio o visibili nella foto, gia' presenti in scene_facts); (4) logo (oggi agency_logo.py, posizione e dimensione gia' gestite in video_assembly); (5) musica: libreria di 3-5 brani senza diritti, scelta dal regista per tipo di immobile, volume abbassato sotto la voce; (6) voce narrazione o "solo musica". Per Relinx: nuovi campi nell'API = cambio visibile, va proposto e concordato prima (regola 4). Prova fatta a mano il 2026-12-08 (registro 174): voce EN e testi sovraimpressi su 9da3088e.
- QUALITY-BITRATE (trovato 2026-12-08, Michele: i video demo "sembrano low res"): le clip arrivano a 1920x1080 a 20-25 Mbps (sia 1080p nativo sia 720p+upscale), ma il montaggio finale e' scritto a bitrate fisso 4000k (video_assembly.py, write_videofile bitrate="4000k"), quindi il file consegnato perde dettaglio (texture, movimento). Il bitrate finale misurato e' 4,2-4,4 Mbps. Proposta: qualita' costante (es. crf 18, max ~12 Mbps) e profilo colore BT.709 dichiarato (oggi assente sul finale, presente sulle clip). Tocca la consegna (dimensione file per Relinx): proporre prima, misurare peso e qualita' su 2-3 job reali.

## 2026-12-09
- LEARN-SEL-1 CLOSED (Michele 2026-12-09, register 182-184): offline test on 10 listings, 46 rooms, 1.40 EUR. The NEAR/EYE ranking text changes the first photo in 8/46 rooms, about the same as the model's own variability. Michele: far is better for interiors (too-near photos make Luma rotate); the far-target problem is only on exteriors (Luma rushes) -> stays in PREV-1. Ranking text unchanged.
- PHOTO-MIRROR-DUP (found 2026-12-09, register 183): the same photo mirrored left-right was two candidates for 83bf8b76 living; the duplicate rule (hash) does not catch mirrored copies. Proposal: also compare the hash of the mirrored image. Zero cost; code change, needs Michele's ok.
- TEST-LINKS: 23 of 33 past listings can no longer be re-ranked, because Relinx photo links expire. Any future offline test on photos must save its photos at selection time, or work on listings from the last few days.
- SSH: root login with a password is allowed from the internet (sshd_config.d from the provider). Move to keys only once Michele's Termius key works. NOT urgent.

## 2026-12-09 Capacità a volume (obiettivo 1.000-3.200 video/mese)
Solo definizione del lavoro (Michele, 2026-12-09): nessun codice ora. Test numerati T-V1..T-V4 in AUTOMATION_TEST_PLAN.md (sezione G), tutti NOT RUN; righe FMEA aggiornate: F22 (code/carico), F47 (costi), F12 e F41 (recupero, systemd), F21 (disco), F42 (backup), F05 (limite agenzia).
1. TEST misura tempi (T-V1): per ogni job registrare la durata di ogni fase (intake, narrazione, clip Luma, upscale, assemblaggio, QC, attesa operatore). Rapporto su 20 job reali: video/ora possibili con 2 in parallelo.
2. TEST limiti fornitori (T-V2): con clip a 360p e stima di costo prima (ok di Michele), parallelismo Luma/fal 2 -> 4 -> 8, poi Topaz, TTS e Claude; annotare i limiti reali e le risposte 429.
3. TEST carico (T-V3) con il simulatore Relinx in modalità fake provider (mai in produzione): 50 e 200 richieste, verificare le 4 invarianti (nessun job perso, nessun doppio costo, stato finale corretto e visibile, operatore avvisato una volta), CPU, RAM e disco.
4. TEST minuti operatore per video (T-V4) su 20 job (approvazione, revisione, consegna).
5. MODIFICHE da valutare dopo i test: tetto di parallelismo e tetto di spesa giornaliero e mensile per ogni partner; limite agenzia configurabile per partner; servizio sotto systemd; backup fuori dal server; tabella dei tempi di conservazione; narrazione inglese per gli USA; stima CPU del rallentamento clip prima di attivarlo (seconda macchina se serve); QC automatico per togliere l'approvazione manuale (voce 11).
6. FMEA: righe collegate aggiornate nello stesso commit (vedi sopra), test segnati "not run".

## 2026-12-10 (DOC-2026-12-10i) - end of day
- CLOSED (verified in the production code 2026-12-10): the "delivery control defect" (LETTURA H point 1, block 100/105, open since 2026-12-01 as HIGHEST): partner download only after the release (download_video_for_partner uses the _partner_status_payload rule), operator media through signed temporary links (GET/HEAD, exact paths), auth_middleware reads scope["path"] (Host header). Fixed in the 2026-12-01 releases; this backlog was not updated then.
- CLOSED (Michele ok): "the stop has no effect on a rework" (DOC-2026-12-01m): fake test rework_stop 15/15 and test_rework_stop PASS in every regression since.
- DEPLOYED 2026-12-10 (5c49d38): provisional risk criteria in the selection (PR 55 + 56). NEXT: check the first real job's selection_report and checklist cost before its delivery.
- PR 58 OPEN (DUPLICATE-HOLD): a possible duplicate partner request is not auto-started; the operator starts it. Replaces the 2026-11-20 decision for the start. Waiting for merge + release ok.
- NEW (Michele): CONFIRMATION REPORT of the risk criteria, zero cost, recomputed as videos accumulate: for every flag (the ones used AND the recorded-only ones) the rate of QC fail / rework / operator rejection of scenes with vs without it, with counts, and a verdict "confermato / da togliere / dati insufficienti (N video in piu')". Extend exp_risk_features (no new module). The paid measurement data was copied out of jobs/_test_scratch to /home/pvsdev/data_keep/risk_measure_2026-12-10 (the scratch cleanup would have removed it ~2026-12-13).
- NEW (Michele, f3c15388 scene 6 "neve"): (1) keep the Luma original of every clip (today _upscale_tmp is removed after the Topaz upscale), zero cost; (2) zero-cost detector of small bright specks that appear after frame 0 and move (full resolution; the vision QC sees 1024 px thumbnails of the first/last frame), calibrated on past clips before use; (3) only with evidence and Michele's ok: "no dust/particles/snow" in the Luma text. Also measured, not the cause: grey-world white balance shifts colours >6% on 395 of 585 job photos.
- NEW (Michele): TAXONOMY OF CHECKS to cut the cost of each vision check (one call answering several questions, smaller images where measured equal, cheaper model where measured equal). Measured today: the lazy risk walk saves 28% (425 -> 306 checklists on 30 jobs); option "merge with the ranking call" studied and not taken (block 223).
- NEW, waits for Relinx: versioned delivery visible to Relinx (version field + ?v=N link), because Relinx did not re-download the corrected 14d49346 (message given to Michele).
- NEW (Michele) CLEANUP BY EVENTS, not by age or threshold: (a) test material: every test writes into its own folder with a card (tool, register block, status); at the end the tool archives its results outside jobs/ and marks it finished; the daily routine removes the raw media of finished runs whose results are archived; legacy items sorted once by Claude; (b) backups: a backup is removed when a newer verified backup of the same type exists (keep the last verified weekly + the previous one, and the daily snapshots since the last weekly); jobs_2026-11-23_0300.tar.gz (7.5 GB) is already superseded by the weekly backups of 29/11 and 6/12. backup_v2.sh is root's: Michele applies a root block. Replaces "3 days" in clean_test_scratch and the proposal of LETTURA F (block 94).
- NEW (Michele) DISK THRESHOLD ROUTINE in steps: 70% warning with what takes space; 80% automatic, step by step until 65%: (1) raw test material (results archived first), (2) backups beyond the minimum, (3) intermediate files of delivered jobs that a scene redo does not need, (4) last: whole idle jobs with today's protections (retention_policy); 90% red alert and auto-start paused until the disk is back down. Never: the last verified backup, running/queued/awaiting-approval jobs, "tieni" jobs, the delivered video. Every removal in the register and the daily alert. Today 32% used.
- EXTENDED (Michele): AGENT 2 (bug log and minor bugs, DOC-2026-12-01d) also handles SMALL EVOLUTIONS (small changes requested by Michele), with the same rules: branch, review, PR, Michele merges and gives the release ok.
- NEW, low: the "Possible duplicate" item in the operator inbox closes only on release/reject (a duplicate left as a draft keeps it open); test I12 (test_scene_photo_ids) now order-independent.

## 2026-12-10 (DOC-2026-12-10k) - [R&D] category (Michele)
- NEW CATEGORY [R&D]: items handled by a SEPARATE Claude Code session working in /opt/pvs-rnd. That session does not touch production (/var/www/property-video-studio, jobs/, pvs-deploy) nor this repository's files (backlog.md, status.md, docs/registro.md, code). It writes its results in RND_LOG.md (in /opt/pvs-rnd). Michele passes the results to this session, which records them here (updated 2026-12-11; /opt/pvs-rnd did not exist yet on 2026-12-11). Items marked [R&D] are not worked on by this (production) session; their results come back to Michele, who decides what enters the production backlog.
- Marked [R&D]: 3D and tour / World Labs Atlas (DOC-2026-12-01d section, line "[R&D] ... 3D and tour"), priority "test before 2027-01-06".
- NOT [R&D], stays with this session: PORTRAIT TEST at 360p on 9da3088e (portrait handling, DOC-2026-12-02d: framing and camera moves for portrait photos/videos). Cost estimate to Michele FIRST; no spend without his ok.

## 2026-12-11 (DOC-2026-12-11a) - Michele: USA partner integrations, Zen, volume, prices, Relinx checks
Documents only, no code change. Items that already existed are updated here or in place (marked "updated 2026-12-11"), not repeated.

### PROJECT "2026-12-11 Integrazioni partner USA" (full plan: https://claude.ai/artifact/5mmuxDjSxihn8hdNvUCCoE)
- Deadline: call with the HDPhotoHub integration team on 2027-01-06. Spiro and Aryeo possibly earlier. Meetings in NYC 25-30/12 (RealtyMX, Perchwell).
- HDPhotoHub model (sales call 2026-12-10): third-party services are integrated but with their own account and payment (like Dropbox, iGUIDE), paid by the photographer per delivery (one project = one property). Their marketing templates have no video today. Strong interest in world models (see the [R&D] 3D item).
- TO DO BY 2027-01-03. Every spend: estimate first and Michele's ok.
  - (a) ENGLISH NARRATION (en-US voice) in the normal flow, with a test on a test listing. NOT STARTED. Builds on existing items, not a new one: "Lingua del parlato e dello scritto" (2026-11, list of every place where Italian is fixed: voice_generation DEFAULT_LANGUAGE it-IT, narration prompt, tone rules, Italian lexical fixes, subtitles, on-video texts, pronunciation_fixes.json) and AGENCY-PROFILE point 2 (2026-12-08). Evidence so far: only the off-app demo of block 174/176 (en-US-Chirp3-HD Aoede chosen, no line sped up beyond 4.8%). Steps: LETTURA with that list; one shared language parameter (the per-job `language` exists already for partner messages); test on the fake instance, then one real test listing (estimate first). Narration rules and the text to Luma: changed only with evidence and Michele's ok (absolute rule 5). Test T-US1, NOT RUN.
  - (b) ENGLISH API PAGE for partners: authentication, POST /v1/videos, states (the ones agreed on 2026-09-30, with in_review), webhook (signing, retries), error codes (failure_code list), timings. No secrets, no keys, no partner names. Source: the code (api_server partner routes) and RELINX docs, checked against the code, not copied from memory. NOT STARTED. Times in it come from (c), not from estimates.
  - (c) PHASE TIMING on 20 real jobs and sustainable videos/day with today's parallelism = test T-V1 (2026-12-09, NOT RUN). step_times exist since 2026-12-02 (DOC-2026-12-02c): first read them on the jobs already done (zero cost).
  - (d) PORTRAIT TEST = the item of DOC-2026-12-10k (9da3088e landscape photos, 360p, output_format=portrait, to see the crop and the camera moves). Cost estimate FIRST. Test T-US2, NOT RUN.
- BEFORE A PAID PILOT (scoping only, nothing built): self-service photographer account with its own API key; pay-per-use card payment; spend and volume limits per account; the video returned into the partner's template. Non-technical prerequisite: tax structure to be paid from the USA (Michele's decision by end of January 2027); terms and privacy in English. Risk rows F73-F74 (proposals) in AUTOMATION_TEST_PLAN.md.

### ZEN: 4 test videos (Michele 2026-12-11)
- Properties already chosen by Michele; photos taken from Zen's website (no folder), uploaded through the manual flow.
- Format asked by Zen: NO voice, WITH music and on-screen texts (the format of demo 2, block 174/176).
- Is it in the normal flow? NO (checked in the code 2026-12-11): (1) music: none anywhere in the app (no "music" in api_server/video_assembly; block 174: the final video has no music); (2) on-screen texts: one global switch SCENE_CAPTIONS_ENABLED = False (listing_scraper, off since 2026-10-12, not per job); (3) no voice: no option, every job generates a narration and the scene timing follows it. Demo 2 was assembled outside the app (local synthetic music, fonts Cormorant Garamond/Montserrat OFL, texts written by hand from listing facts).
- Two ways (estimate, to confirm with a LETTURA): (A) in the app, the AGENCY-PROFILE points 3, 5, 6 as a per-job option: "no voice" (scene durations without narration), music track under the video (library of 3-5 royalty-free tracks, licence to check), per-job on-screen texts in place of the global switch. About 2-3 days of work with tests and review; touches assembly and timing (narration sync rules), so Michele's ok after the LETTURA. (B) quick: generate the 4 videos in the normal flow, then remix them outside the app as for demo 2 (about half a day, zero extra cost, but manual and not repeatable for a customer).
- Generation cost (rough, to confirm per video before starting): clips about 6-8 USD per video of 8-10 scenes at 720p + upscale, so about 25-32 USD for 4; voice and Claude a few cents. BEFORE generating: Zen's written ok (Michele) and the cost estimate.

### [R&D] (updated 2026-12-11) - see DOC-2026-12-10k and the 3D line (updated in place)
- The [R&D] session also does not touch jobs/, status.md and backlog.md; it writes its results in RND_LOG.md; this session records here the results Michele passes on.
- 3D/World Labs: test before 2027-01-06 = a navigable reconstruction from the photos of Michele's London apartment. The development sequence is unchanged (3D after automation and reporting).

### VOLUME CAPACITY (target 1,000-3,200 videos/month) - update of "2026-12-09 Capacità a volume", scoping only
The tests are the same as 2026-12-09 (T-V1..T-V4, NOT RUN). Bottlenecks known, added today where missing:
1. Max 2 jobs in parallel; Luma/fal limits never measured (T-V2).
2. Daily spend cap 30-100 EUR (production today PVS_AUTO_START_CAP_EUR=100) against about 145 EUR/day at 1,000 videos/month (F47).
3. Approval and delivery are manual (T-V4 measures operator minutes per video; QC automation = item 11).
4. CPU of the clip slowdown (mci) never estimated at 1080p (about 90 s per slowed clip at test resolution, measured under load; backlog 2026-11 "mci cost at 1080p").
5. Fallback narration in about 1 job out of 3 (to re-measure on the last 30 jobs with timeline_fallback_reason, zero cost).
6. Agency limit 2/24h not configurable per partner (F05).
7. Service in screen instead of systemd (F41, F12); backup on the same disk (F42); no retention rule for files (event cleanup and disk routine of DOC-2026-12-10i).

### PRICES (commercial decision, recorded only; decision log in AUTOMATION_TEST_PLAN.md section 9)
- Progressive tiers for a video of about 30 s (8-10 scenes, 720p + upscale): 1-1,000 videos/month 20 EUR ($24); 1,001-3,000 15 EUR ($18); 3,001-6,500 12 EUR ($14); above 10 EUR ($12). The discount applies only to the videos above each threshold.
- Relinx: 10 EUR per video seems accepted; trials in progress.

### RELINX CHECKS to do (Michele 2026-12-11), NOT DONE
1. The video sent compressed at about 30 MB: same resolution as the original and no visible artefacts? Known (block 213): PVS_FINAL_QUALITY=high (checked with pvs-status 2026-12-11) = 8000k, peak 12M, BT.709; on 14d49346 32 MB per 33 s, SSIM 0.987 against the 22 Mbps version. To do: ffprobe resolution + SSIM/look on the last 3 delivered videos against their clips (zero cost, read only). Test T-RX1, NOT RUN.
2. Does the API give Relinx the full-quality file? Known: /v1/videos/{id}/download serves delivered.mp4 (copy of the final, no re-encode), the preview is a separate light file (preview_proxy). To do: download through the partner route with the test partner and compare bytes/hash with the final in jobs/ (zero cost), and ask Relinx what their player re-encodes. Test T-RX2, NOT RUN.

## 2026-12-11 (DOC-2026-12-11b) - priority order and Luma partner report (Michele)
- PRIORITY ORDER agreed (Michele 2026-12-11 "Vai avanti ok piano", high priority = the foundational problems of the tool): (1) snow/specks: keep the Luma original (PR LUMA-ORIGINAL, block 227) then the zero-cost speck detector; (2) check the first real job with the risk criteria; (3) Relinx quality checks T-RX1/T-RX2; (4) fallback narration in about 1 job out of 3: causes first (zero cost), then a fix; (5) event cleanup + disk threshold routine, systemd and off-server backup (root steps by Michele); (6) small known defects (mirrored duplicate photo, portrait rule on manual changes, missing-clip notice, plural room keywords, "una delle camere"). In parallel: phase timing T-V1. Then the USA items (by 2027-01-03). Risk-criteria confirmation report when more videos exist.
- NEW (Michele 2026-12-11): STATISTICAL REPORT of our learning loop for LUMA SUPPORT, created and shared WHEN THE DATA IS GOOD ("comportiamoci da partner"): which scene types, camera moves and photo features make Luma clips fail or need a redo (rates with counts, examples as stills), what we do to prevent it, plus our volume estimates if available. Built on the existing learning loop and the risk-criteria confirmation report (no new module). Only aggregate data: no customer photos, listing text, agency names or addresses without Michele's ok. Michele decides what is shared and when; Claude does not send it. Related: PARTNERSHIP LUMA (2026-11-19), questions for Luma (backlog 2026-11).

## 2026-12-11 (DOC-2026-12-11f) - disk and backups (Michele's decisions)
- DECIDED (Michele 2026-12-11): backups keep 30 days on normal days; only at >= 80% disk the routine goes down to the last 2 verified weekly tarballs. Weekly tarball verification added (ops/backup_v2.sh, block 232, root install pending). The manual jobs_2026-11-23_0300.tar.gz (7.5 GB) to be removed by Michele after the two weekly tarballs verify.
- DECIDED (Michele 2026-12-11): NO off-server archive until volumes arrive ("non voglio continuare ad accumulare costi senza volumi"). Risk accepted: backups and data on the same disk (a disk failure loses both). Prerequisite for volume (about 150 MB per job; 1,000 videos/month = about 150 GB/month).
- IN PR 67 (with Opus review): disk routine tiers 1-4 + 90% pause (blocks 231-232).

## 2026-12-14 (DOC-2026-12-14a) - USA partner items (deadline 2027-01-03, HDPhotoHub call 2027-01-06)
- DONE (released): English narration (a), English API page draft (b, docs/partner-api.md), phase timing collection (c, report after 20 jobs: NOT DONE), webhook signing per partner.
- POSTPONED (Michele 2026-12-13: "molto impegnativo"): portrait (9:16). The call presents landscape only, portrait "coming"; restart after the call only if HDPhotoHub wants it, from a 360p test.
- NOT NEEDED for the call (Michele 2026-12-14): English demo videos for HDPhotoHub already exist on the demo page (off-app demo, blocks 174/176). An English video through the app end to end only when a real US request comes. OPEN: English word bands (several clip speeds at 0.8, the minimum); photo facts in English; Claude cost of English drafts 0.73 EUR (Italian about 0.5).
- OPEN, separate PR, needs Michele's ok (narration rules): Italian small defects ("una delle camere", plural room words).
- WATCH: Claude cost of 0db60b92 0.72 EUR (usual about 0.5).

## 2026-12-14 (evening)
- Presentation options: PR open (blocks 253-255). Next: Michele merges, Opus review (narration path and delivery touched), root block to copy the tracks to production music/, release with Michele's ok. Then a first real voiceless video checked by Michele (F78).
- Relinx: tell them about the optional `presentation` field when convenient (proposal in block 255); never set a voiceless default on a Relinx agency without Relinx agreeing.
- Noted from the review: the texts call (about 0.01 EUR) is not added to the job's claude_usage (global counter only).
- Still open: Italian narration defects (needs ok); portrait (postponed); minimal-prompt test for risky scenes (about 3 USD, later).
- 2026-12-14 (block 258): small voice spends with voice off on OLD per-scene jobs (redo-audio-only on a non-anchored job with scenes selected; pipeline Stage 3 TTS for scenes with voiceover text): cheap and rare, to close later.
- 2026-12-15 (Michele "Ok tua proposta", to be proposed to Relinx with items 1-3 above; nothing built): (4) FONT of the on-screen texts, chosen once in the agency profile and changeable per video: 4 choices, all SIL Open Font License (free, commercial use allowed): "moderno" = Montserrat (today's), "elegante" = Raleway, "anni20" = Josefin Sans, "classico" = Playfair Display. Left out: Poppins (too close to Montserrat), Cormorant Garamond (too thin on a phone, needed +30% size). Sample sheet block 260. When built: the fonts go into assets/fonts with their OFL texts, one shared caption drawing (video_assembly._caption_font), per-font size factor (Josefin about 1.1, Playfair about 1.05).

## 2026-12-15
- Fonts for on-screen texts: proposed to Relinx with the agency profile (block 260); nothing built.
- `version` for partner videos (Relinx agreed; their request 1: ?v=N = exactly version N): PR (blocks 261-262), needs Opus review, merge, release with Michele's ok, then T-VER1 with Relinx (second version on a test video). Relinx announced a second request that never arrived: ASKED.
- From the review of block 262: (a) each delivered version is now kept (delivered_v{N}.mp4): this replaces the 2026-12-03 idea of a temporary delivered copy for partner videos; disk ~15-30 MB per re-delivery, revisit if re-deliveries become frequent; (b) if a delivered file is removed by hand, the startup sync makes a new version silently (no webhook, old ?v=N -> 410): never remove delivered files of a partner job without telling Claude first.
- R&D session on the server: Michele connecting the existing R&D Code session to the VPS (how PVS Code is connected was sent to it); the "RND" process as pvsrnd does not show in Michele's Code list.

## 2026-12-16 (DOC-2026-12-16a) - STRATEGY ON THREE LINES (Michele 2026-12-16). Documents only: NOTHING started
Decided by Michele on 2026-12-16. Documents only, no code, no spend. Every item below follows the project rules: LETTURA before any code,
one shared implementation, branch + review, Michele's ok for any spend and every release, Relinx-visible changes only after Relinx agrees (rule 4).
Existing items are LINKED, not repeated; where this strategy changes an earlier decision it says so ("CHANGES").

### Lines
- [RES] Residential: launch with property-management systems and media platforms (Relinx, HDPhotoHub and similar). Commoditised market:
  NO custom development for a single partner without an agreed minimum volume.
- [HOSP] Hospitality: THE PRIORITY FROM JANUARY 2027. Zen pilot (properties first, then experiences); first PMS Krossbooking; then PMS with an
  app marketplace (Hostaway, Guesty, Lodgify, Smoobu: TO VERIFY that each has a marketplace and an API for partners).
- [R&D] World model: followed ONLY by the R&D session (/opt/pvs-rnd, DOC-2026-12-10k), with a budget ceiling. Go/no-go after the test of 2027-01-03.
- [CORE] Cross-line items.
- Waves: 1 = until 2027-01-06; 2 = January 2027; 3 = February-March 2027.
- Indicative time split (residential / hospitality / world model): wave 1 50/30/20; wave 2 30/50/20; wave 3 20/60/20.

### [CORE] Cross-line
- **T1 [CORE] P0 wave 1 - Capacity**: more jobs in parallel, autonomous queue, spending cap PER PARTNER, automatic approval within thresholds.
  - Links: "NEXT MILESTONE - Concurrency + Operator Dashboard" and its refinement 2026-10-30 (BW) (one shared queue for all sources); VOLUME
    CAPACITY (DOC-2026-12-11a, points 1-7); item 11 (agent QC) is what allows automatic approval.
  - Today: max 2 partner jobs generating at once; auto start on (PVS_AUTO_START=1); ONE daily cap for the whole server (PVS_AUTO_START_CAP_EUR=100),
    not per partner; agency limit 2/24h, one setting for everybody (F05); approval and release manual.
  - Requirements: configurable parallel ceiling; queue that never fails a job on a provider rate-limit answer (back off, retry); cap per partner
    (day/month) next to the server cap; automatic approval only inside thresholds Michele sets (QC result, cost, reworks), everything else to the operator.
  - Constraints: never switch auto start off server-wide (rule of 2026-12-13); cost logic and job state = Opus review; per-partner limits are
    Relinx-visible (rule 4).
  - Open: real Luma/fal/ElevenLabs concurrency limits (T-V2, NOT RUN); which thresholds for automatic approval; the operator minutes per video (T-V4).
- **T2 [CORE] P0 wave 1 - Less fallback narration** (today in about 1 job out of 3).
  - Link: VOLUME CAPACITY point 5; priority order DOC-2026-12-11b point 4.
  - Requirement: FIRST the cause: read timeline_fallback_reason on the last 30 jobs (zero cost, read only), report counts by reason to Michele. Then a fix.
  - Constraints: narration timing only in narration.py / scene_timing.py / listing_scraper.py; narration rules and the Luma text change only with
    evidence and Michele's ok (absolute rule 5).
  - Open: target rate (e.g. below 1 in 10?) - Michele.
- **T3 [CORE] P0 wave 2 - Operations**: the service under systemd instead of screen; backup NOT on the same disk; file retention rule.
  - Links: F41, F12 (screen), F42 (backup on the same disk), T-A7; DOC-2026-12-11f; disk routine tiers 1-4 (PR 67); partner video expiry after
    30 days (released 2026-12-15, block 270).
  - CHANGES the decision of DOC-2026-12-11f ("NO off-server archive until volumes arrive"): the off-disk backup is now planned for wave 2.
  - Constraints: root steps are Michele's (systemd unit, backup target); NO deletion command under jobs/ written or run by Claude (absolute rule 1):
    a retention rule is app code in retention_policy (the one place for deletions) with Michele's ok, and any one-off removal is named for Michele to run.
  - Open: where the backup goes and its monthly cost (estimate first); retention of non-partner jobs (manual, test) - how many days.
- **T4 [CORE] P1 wave 2 - Multilingual narration** (beyond Italian and English).
  - Links: decision 2026-10-09 "language-general design; a language is supported after golden set + native reviewer"; "Lingua del parlato e dello
    scritto" (list of every place where Italian is fixed); English released 2026-12-14 (PR 74), on-screen room names it/en (PR 85).
  - Requirement per language: voice chosen and tested, narration prompt and tone rules, room names, partner messages, golden set + native reviewer.
  - OPEN QUESTION (legal, AI Act): does the "Generated with AI" label stay ALWAYS in English (decision 2026-10-09) in non-English-speaking countries?
    To verify with a lawyer before a third language goes live.
- **T5 [CORE] P1 wave 3 - Self-serve partner account and Stripe billing.**
  - Link: DOC-2026-12-11a "BEFORE A PAID PILOT" (own API key, card payment, per-account limits); prices in the decision log (2026-12-11).
  - Constraints: tax structure to be paid from the USA = Michele's decision by end of January 2027; terms and privacy in English; never commit keys.
  - Open: Stripe account holder (company not yet set up); prepaid vs monthly invoice.

### [RES] Residential
- **R1 [RES] P0 wave 1 - English narration and English API page for the HDPhotoHub call of 2027-01-06.**
  - State: English narration RELEASED (PR 74, 2026-12-14); API page DRAFT in docs/partner-api.md (updated with versions, presentation, agency
    profile, expiry); demo videos in English exist (off-app demo).
  - To do: final read of docs/partner-api.md for an external reader (no partner names, no secrets); timings in it from T-V1 (report after 20 jobs:
    NOT DONE); an English video end to end in the app only if a real US request comes (Michele 2026-12-14).
- **R2 [RES] P0 wave 1 - Vertical 9:16 format.** ONE implementation shared with H4.
  - CHANGES the 2026-12-14 decision "portrait POSTPONED": now P0 wave 1.
  - Requirements: test the crop from landscape clips to 9:16 first (360p test, T-US2, NOT RUN; cost estimate first); review the refusal of partner
    jobs whose photos are mostly vertical (today: PORTRAIT_REFUSAL_MESSAGE, decision 2026-12-02 choice B -> input_not_suitable).
  - Constraints: the refusal and a new output format are Relinx-visible (rule 4); texts and the "Generated with AI" label must stay inside the 9:16
    safe area; one assembly path for every format.
  - Open: crop of a landscape clip vs clips generated in portrait from portrait photos (Luma cost); which format the partner asks for and how (field
    in presentation?).
- **R3 [RES] P0 wave 1 - Relinx: full quality through the API; check the ~30 MB compressed video.**
  - State: download serves the delivered copy (no re-encode); versions with ?v=N released 2026-12-15; Relinx will send the v4 of Tor di Quinto as
    they store it (2026-12-15) to compare with ours (31,202,225 bytes); they have no public page yet.
  - To do: T-RX1 (resolution + SSIM on the last 3 delivered videos, zero cost) and T-RX2 (partner download bytes = final), both NOT RUN; compare
    Relinx's file; repeat when the video is on their site.
- **R4 [RES] P1 wave 2 - USA/UK compliance pack**: AI label, an unbranded version for MLS, "no invented geometry" as a quality-control criterion.
  - Links: decision 2026-10-09 (AI label, white label); QUALITY_CRITERIA.md; risk criteria (provisional) and the snow/specks work.
  - Open: MLS rules on unbranded video (which MLS, which fields); whether the AI label is required or forbidden on MLS media; how "invented geometry"
    is measured (today: operator review + provisional risk flags).
- **R5 [RES] P1 wave 3 - Third-party model like HDPhotoHub** (delivery and billing per single order).
  - Link: DOC-2026-12-11a (HDPhotoHub model: own account and payment, paid by the photographer per delivery); depends on T5.
- **R6 [RES] P2 - 3D scene of the Relinx floor plan in the video.** ONLY as a proposal to agree with Relinx; nothing built.
  - Link: the [R&D] 3D line (the Relinx tour comes after the base service is stable).
  - Constraint: no custom development without an agreed minimum volume (line rule).

### [HOSP] Hospitality
- **H1 [HOSP] P0 wave 1 - No-voice format with music and captions, for Zen.** CHECKED 2026-12-16: IT EXISTS.
  - Released 2026-12-14/15 (presentation options, PR 85): per job voice off, music (5 tracks or automatic by property type), on-screen texts = room
    names it/en, 4 fonts; in the manual flow from the job page, in the partner API with `presentation`, as agency default.
  - NOT done: a real voiceless video in production (F78): 0 jobs with voice off in production (checked 2026-12-16). Hospitality texts: room names
    only today (no "Piscina"/"Colazione"-type labels for hotels): to check on the Zen properties.
- **H2 [HOSP] P0 wave 1 - Property video from the photos of the website/PMS. Pilot on the 4 Zen properties already chosen.**
  - Link: ZEN (DOC-2026-12-11a): photos from Zen's website, manual flow; cost about 25-32 USD for the 4 (to confirm per video).
  - Requirement: check BEFORE generating that each property has at least 5 usable LANDSCAPE photos and 4 environment types (MIN_USABLE_PHOTOS 5,
    MIN_ENVIRONMENT_TYPES 4; portrait photos are excluded today). Zero-cost check on the uploaded photos.
  - Constraints: Zen's written ok and the cost estimate before any generation (Michele); room categories are residential (hotel spaces such as
    reception, restaurant, pool may be classified oddly: to check on the drafts).
- **H3 [HOSP] P1 wave 2 - Experience videos** (people, outdoors, movement). ONLY a quality test.
  - Constraint: today's risk criteria exclude photos with people (provisional, 2026-12-10): an experience test needs them; estimate first.
- **H4 [HOSP] P0 - Vertical 9:16 for social (Reels, TikTok, Stories) = the main hospitality format.** Wave 1 inside the Zen pilot; wave 2 also 16:9
  for the website and 1:1, generated by the SAME job. SAME implementation as R2.
  - Open: one job -> three files: delivery and partner API shape (one video_url per format?) = Relinx-visible for residential (rule 4).
- **H5 [HOSP] P1 - Generic PMS connector, first Krossbooking** (import per property, delivery into the PMS, webhook). Wave 2 the SPEC only, wave 3 the
  development.
  - Requirement: one connector shape for every PMS (not a Krossbooking-only path); reuse the partner API (agency = property owner, external_ref =
    property id, webhook).
  - Stop criterion: see the decision log (no call by end of January -> other PMS).
- **H6 [HOSP] P2 wave 3 - Seasonal and promotional variants.**
- **H7 [HOSP] P2 wave 3 - Narration for tourists in several languages.** Depends on T4.

### [R&D] World model - R&D session only
This session does not work on these; it records the results Michele passes on (DOC-2026-12-10k).
- **W1 [R&D] P0 wave 1** - World Labs test on the London apartment by 2027-01-03, ceiling 50 EUR.
- **W2 [R&D] P1 wave 2, if go** - test on a Zen property and comparison with Picsart on the same photos.
- **W3 [R&D] P1 wave 3, if go** - pipeline photos -> world -> walkthrough video + navigable viewer.
- **W4 [R&D] P2** - flag the invented areas; delivery through the API.
- NO-GO criterion: interiors not presentable to a partner, OR cost per world above about 5 EUR.

### Stop criteria (recorded in the decision log, AUTOMATION_TEST_PLAN.md section 9)
- Krossbooking: if no call is scheduled by end of January 2027, move to other PMS.
- Residential: no custom development without an agreed minimum volume.

## 2026-12-17 (DOC-2026-12-17a) - items added today, NOT prioritised (Michele: strategy decides the order; quality and capacity come first)
- **D1 [CORE] Releases while client videos run.** Today: pvs-deploy refuses while a job generates (since 2026-12-17 a job held for pronunciation does not block, PR 93); a crash/reboot leaves jobs "interrupted", clips kept, resumed by hand (/jobs/{id}/resume-interrupted).
  - Found: the generation pause (/admin/pause-generation) stops manual and URL starts but NOT the automatic start of partner jobs (auto_start does not read it).
  - Proposal, 3 steps: (1) release with drain: pause new starts (auto start included), new partner requests still accepted and queued, wait for running jobs (max 30-40 min), release, unpause - partner queue timing changes slightly = tell Relinx first (rule 4); (2) automatic resume of interrupted jobs from the missing scenes (job state = Opus review); (3) split web/API from the video worker (with T3 systemd) so most releases never touch running videos.
  - Link: T1 (capacity), T3 (operations). Opus volume estimate 2026-12-17 (/home/pvsdev/opus/reviews/STIMA-volumi-2026-12-17.md): continuous load from wave 3.
- **D2 [HOSP] Hospitality mode.** Texts written from the property's online description (short, evocative, no invented facts), agency logo + property name on the first scene, logo alone on the last, no environment-count minimum, texts inside the 9:16 safe area (Reels/TikTok buttons). Done by hand on Loft Piazza Vittorio 2026-12-17 (shared with Zen). Fonts: Jost (free, OFL); Argesta Display (Zen titles) licence TO VERIFY before any use in the app. Zen logo on the site only ~360 px: ask Zen for SVG/PDF. Links: H1, H2, H4.
- **D3 [RES] Mode for commercial premises (shops) and D4 [RES] mode for empty rooms.** For Relinx (first case: 7a6c6ce8, shop, ACROPOLI, refused by Michele 2026-12-17). Today the acceptance rule (4 environment types) refuses them. Relinx-visible: proposal to Relinx first (rule 4). Line rule: no custom development without an agreed minimum volume.
- **D5 [CORE] Manual upload error shown as "[object Object]".** A 422 from POST /jobs/ (photos not received, iPad Chrome from a zip folder, 2026-12-17 09:24) shows the raw list. Show "foto non ricevute" and the field names.
- **D6 [CORE] Capacity thresholds (Opus 2026-12-17, opinion, Michele decides):** server cap 50 EUR/day with alert at 50 % (today 100); per partner from wave 2 Relinx 30/300 EUR, HOSP 15/80 EUR (day/month); agency limit 5-10/day (today 20). Part of T1.
- **Done today:** vertical 9:16 option (PR 92, released 14:24 UTC, register 272-275): job level, not for partner jobs; first real 9:16 (Loft) made by hand and shared with Zen.

<!-- DOC-2026-12-19a -->
### 2026-12-19 - T-V2 results and two items to prioritise (register 290)
- **F4 / T-V2 done (provider limits measured, ~1.6 USD).** Luma: max 4 generations at once on this account, plus a request-rate limit (429 "Rate limit exceeded"); Claude, Google voice and Topaz: no refusal up to 8 / 8 / 4 together. Today production stays under the Luma limit (scenes one after the other, at most 2 jobs at once).
- **NEW F4-L1 (proposal, not built): Luma 429 = wait and retry, plus a shared cap of 4 Luma generations in flight.** Today a 429 makes the scene fail at once (no retry, fal fallback off). Needed BEFORE raising PVS_AUTO_START_MAX_ACTIVE above 2 or running many reworks together. Touches the generation path: LETTURA, fake test, review; Michele decides.
- **D3/D4 (commercial premises, empty rooms) - Michele 2026-12-19: important, "ci perdiamo una bella fetta di annunci relinx".** Data: about 15% of Relinx requests refused at intake (10 of 67 as not suitable + the shop 7a6c6ce8). Next step: classify those refused listings by looking at their photos (shop / office / empty rooms / too few photos), then the proposal to Relinx (rule 4). Priority to be set by Michele with strategy.
- 2026-12-19 (register 294) NEW F8 (low): ui.html showError() puts the message in the page with innerHTML WITHOUT escaping; some server details repeat what the user typed (e.g. "Brano sconosciuto: <name>"). Old (not from D5). Fix: escape inside showError (one place). Operator-only page, logged-in users.

<!-- DOC-2026-12-21a -->
### 2026-12-21 - level 0 update after 2026-12-20..21 (register 295-302)
- **Correction of F5 / D1 (DOC-2026-12-17a and "ORDINE DI PRIORITÀ"):** "the generation pause does NOT stop the automatic start of partner jobs" was wrong: start_generation_for_draft already refused with 423 during a pause. What was true: during a pause the automatic start retried every minute and the stalled-draft alert mailed. Fixed by PR 110 (quiet pause) and PR 111 (reminder every 24 h + red full page), both released.
- F5 D1 still open: release with drain (pause, wait for running jobs, release, resume) is manual today; automatic resume of interrupted jobs and web/worker split NOT STARTED. Telling Relinx about a maintenance window: Michele's idea of 2026-12-20, not built (Relinx-visible: proposal first).
- F4 T-V4: CLOSED with Michele's estimate (status.md 2026-12-21). T-V2 done 2026-12-19; F4-L1 released (PR 107).
- F8: missing clip = ONE mail (PR 109, released); D5 "[object Object]" fixed (PR 108, released). Still open, order agreed 2026-12-21: (a) _save_job failure not reported (next); (b) PHOTO-MIRROR-DUP; (c) showError escaping, extended by Michele 2026-12-21: check that EVERY message the partner API sends to agencies is in the selected language with consistent characters and format.
- Correction: the "+1 s tail on the last scene" listed among F8 is dead code in assemble_property_video (the condition can never be true, see the 2026-10 note): no effect on any video. Not a defect to fix; can be removed in a cleanup.
- D3/D4: before starting, define the rules with Michele (2026-12-20).
- F7 (register 310, 2026-12-22): cost per full 6-scene video from the recorded costs: Luma part 2.21 EUR (720p + Topaz) vs 6.62 EUR (1080p), variable cost without infra about 2.8 vs 7.1 EUR. Open: Michele checks the December Luma / fal invoices against the rates, then writes the default decision (720p + Topaz is in production since 2026-12-03) and the tier prices.

<!-- DOC-2026-12-22a -->
### 2026-12-22 - R&D walkthrough and photo selection (Michele)
- R&D will need the Luma video as input of the walkthrough. If the photo angle becomes a selection criterion, the same photo can serve the video and the walkthrough.
- Open question: apply it to ALL photos of the listing or only to the part needed for the walkthrough.
- Decision (Michele 2026-12-22, suggestion agreed): first finalise the walkthrough model in R&D; when its criteria are frozen, decide how to apply them to photo selection / Luma generation. Today's data (register 298, 300) show no effect of the angle on the current clips, so nothing changes in production meanwhile.
- Level 0 corrections 2026-12-22 (register 308-309): F1 PREV-4 is DONE (register 279, released 2026-12-17), not "NON INIZIATO". F8 PREV-6: not needed now (0 clips with a different place in the 24 judged since 2026-12-04; 3 in all, all before 2026-11-10); re-check with F1. F8 plural room words: "camere"/"bagni" recognised since October; other plurals and the "una delle camere" guard not built, left until seen on a real video (Michele 2026-12-22 thought it done). F8 is closed except the three partner-API message decisions (register 306).
- Correction 2026-12-21: F8 PHOTO-MIRROR-DUP is DONE, not "NON INIZIATO": register 186, PR 39, released 2026-12-09 (05e95c5); production listing_scraper.py has `photo_hash_of_bytes(..., mirrored=True)` (checked 2026-12-21). F8 (c) language check of the partner API messages: register 306, decisions for Michele (portrait refusal code, English technical errors, expires_at format).

<!-- DOC-2026-12-24a -->
### 2026-12-24 - after the 30-day rule and systemd (register 324)
- DONE 2026-12-22 (measured on the first run, register 324): manual job videos removed after 30 idle days; one warning 7 days before for not approved ones.
- TO WATCH: 2026-12-29 20:55 UTC onwards, the 3 warned TEST_batch_redo jobs (10e6e3b5, a49a2b7d, 0fb0ec48) lose their videos at the next daily run unless approved or kept.
- TO WATCH: first pvs-deploy with the systemctl restart and the cgroup check.
- NEW (low, log noise): the stale-mtime warning (item 32) fires for jobs whose job_meta.json our own code just wrote (removal mark, warning mark, keep). Possible fix: skip jobs with a recent known write, or retire the check. Not started; ask Michele before changing.
- Optional (review S2, register 322): no watchdog for a hung server (systemd restarts only a crashed one). Not started.
- FOV criterion for Luma: ON HOLD (Michele 2026-12-22) until R&D releases it.
