# ARCHITECTURE.md - Property Video Studio (entry point for a new engineer or a new chat)

Written 2026-11-30 from the repository at commit a700a22. Everything below was read from the code or from the project docs;
what could not be verified is marked **UNVERIFIED**. status.md and backlog.md are dated chronologies (history, decisions,
open items); this file is the map. Read this first, then the last sections of status.md and backlog.md.

## 1. What it is
AI video generator for properties: photos + text (or a listing URL / partner request) in, an edited video out
(camera-moved clips, optional narration, captions, agency logo). Customers: real-estate agencies, directly or through a
partner CRM (Relinx / GIAL). One server, one operator (Michele), Claude as the main development resource.

## 2. Runtime
- One FastAPI app: `api_server.py` (5018 lines; routes, job state, pipelines) + one single-page UI `ui.html` (+ `operator_page.html`).
  Run by systemd (`property-video.service` = `start.sh --foreground`, screen session `property-video`, port 8000, Restart=always; since 2026-12-22, register 322-323). Hostinger VPS, folder `/var/www/property-video-studio`.
  A second, unrelated codebase lives elsewhere on the same server and must never be touched.
- Job state: in-memory dict `JOBS` persisted to `jobs/<job_id>/job_meta.json` (`_save_job`). One job = one folder:
  `images/ enhanced/ audio/ clips/ narration.mp3 Property_final.mp4 job_meta.json`.
  Since 2026-12-11 (block 227) also `luma_original/`: the provider's 720p file of every upscaled generation (`<clip stem>_<UTC time>_720p.mp4`, a redo adds one, never overwrites),
  kept by `video_generation._keep_original`; the clip's `<clip>.provenance.json` field `original` points to it. Outside `clips/` on purpose (nothing that lists clips may see it).
- Paid providers: Luma (video clips, ~1.20 USD per 5 s 1080p clip), fal.ai (enhance, watermark/object removal, fallback video),
  ElevenLabs (voice), Anthropic Claude (vision, QC, narration text). `fake_providers.py` replaces all of them locally (fake instance, port 8001, zero cost).
- Backups: `backup_jobs.sh` (cron 03:00, /var/backups/pvs_jobs, 30 days, outside the repo); `backup_mail.py` (weekly encrypted config + monthly code by mail).

## 3. Safety rules (absolute)
1. Nothing deletes anything under `jobs/`, ever (not code, not a command in chat). Move to a recovery folder instead.
2. The repo is public: no secrets in git (`.env` is gitignored).
3. Changing job state, auth or cost logic: state the requirement in plain language first, note the rollback commit, then a numbered PASS/FAIL test plan.
4. Before adding a constant, calculation or workflow step: search the whole codebase (frontend AND backend, manual AND URL-scraper paths, legacy AND current)
   for existing logic. One shared implementation beats two parallel ones. Grep the bare function name, not `name(`.
5. Docs (status.md, backlog.md, AUTOMATION_TEST_PLAN.md) are append-only, dated, never rounded up to "done" without evidence.

## 4. Main flows
- **New job** (manual upload): `POST /jobs/` -> `photo_format.normalize_photo_to_format` (the ONE place a photo is cut to the video shape;
  `open_upright` applies EXIF orientation and converts to RGB) -> `run_pipeline`: enhance (`image_enhance`, `watermark_removal`) -> voice (`narration`,
  `voice_generation`) -> clip per scene (`video_generation`, camera from `camera_plan`/`movement_director`) -> clip QC (`vision_analysis`, `clip_standard`)
  -> assembly (`video_assembly`, `video_editor`, `_overlay_narration_audio`).
- **URL / partner job**: `listing_scraper` (scrape, photo selection, standard 6-scene sequence, narration planning) -> `scene_script` / `scene_timing` /
  `word_align` (anchor-driven timeline) -> the same pipeline. Partner entry: `partner_api`, `auto_start`, `release_rule`, `partner_webhook`, `partner_messages`.
- **Rework** (any change to a finished job): one engine, `scene_rework.redo_scenes`, run by `_run_redo`; entry points `POST /jobs/{id}/scenes/redo-batch`,
  audio-only, add scene, delete scene. Budget/caps: `rework_policy`, gate `_rework_gate`. Reassembly: `run_reassemble_only` (one place).
- **Clip <-> scene binding**: by `scene_id`, never by position. `clip_provenance.clip_file_for_scene` is the ONE resolver; `freeze_ids` (called before any
  add/remove/redo-batch) binds old `scene_NNN` files to their ids and switches the by-position fallback off (marker `clips/.ids_frozen`).
- **Standard video**: 6 scenes x 5 s = 30 s; accepted range 5-7 scenes (`listing_scraper.MIN_SCENES/MAX_SCENES`). The UI warns (never blocks) below the minimum
  (`GET /standard-video`, `confirmBelowStandard`). Premium (11-13 scenes) is a separate, less developed template.
- **Presentation** (2026-12-14, blocks 253-254): `job["presentation"]` = {voice, music, captions} (missing = narrated video, no music, no texts); read by
  `_job_presentation`. A new draft takes `_draft_presentation`: the partner request's `presentation`, else the agency default (`agencies.json` field
  `presentation`, set from the cost page), else today's video. Voice off = no narration call, classic 5 s clips (`_no_voice_narration`). Audio: ONE step,
  `_overlay_narration_audio` (voice and/or a music bed brought to a target level; a video without voice and without music is silent by choice, with the same pads and an audio track of silence; a chosen track missing on the server = no music + an e-mail to the operator). Music tracks: `DATA_DIR/music/*.mp3` (outside the repo, Pixabay
  licence; production `/var/www/property-video-studio/music/`, copied by root). On-screen texts: `listing_scraper.generate_captions_for_categories`
  (forced by the presentation, job language; since 2026-12-15, block 264, the fixed room names `CAPTION_ROOM_NAMES`, no Claude call), drawn by
  `video_assembly._caption_overlay` in the job's font (`presentation.font`: moderno / elegante / anni20 / classico = `video_assembly.CAPTION_FONTS`,
  OFL fonts in `assets/fonts/`, default moderno = Montserrat). Music "auto" (partner `true`/"auto", agency default) becomes one track from the
  property type when the draft is built (`_resolve_auto_music`, groups `_AUTO_MUSIC_GROUPS`; block 266).
- **Agency setup through the partner API** (2026-12-15, block 266, branch agency-setup-api, released only after Relinx agrees): GET/PUT
  `/v1/agencies/{agency_external_id}/profile` (pronunciation, confirmation, defaults = the agency `presentation`), POST `.../pronunciation/sample`
  (`_pronunciation_sample_mp3`, the ONE sample also used by the operator's "Ascolta"; max `agency_pronunciation.MAX_SAMPLES` = 5, counter
  `pronunciation_samples_used`), GET `/v1/music/{track}`. A NARRATED request of an agency not confirmed (`agency_pronunciation.needs_validation`)
  is stored `queued` with `pronunciation_hold` {since, expires_at} and NOT built: partner status `queued` + reason/expires_at/message
  (`_partner_hold_fields`); the confirmation (partner PUT or operator "Conferma pronuncia") starts it with the same builder from the stored
  request (`_start_pronunciation_holds`); after `HOLD_DAYS` = 7 the 60 s tick fails it (`_expire_pronunciation_holds`, public code
  `pronunciation_not_confirmed`). Held jobs are skipped by `job_recovery.recover_orphans` and by the spending cap (`auto_start.spent_24h`).
- **Costs**: `cost_tracker` (technical), `cost_model` (commercial); shown to the operator before and after.
- **Operator side**: dashboard and inbox (`operator_inbox`, `kpi_stats`, `health_kpi`, `status_log`), notifications (`maintenance_scheduler`), recovery after restart (`job_recovery`).
- **Disk** (2026-12-11, block 231): `maintenance_scheduler` (root cron, every 5 min) warns at 70% with what takes space; from 80% `disk_pressure` goes step by step until 65%: (1) test files, (2) backups beyond the minimum (`backups_beyond_minimum`: keeps the last 2 weekly tarballs verified with `.ok`), then asks the server (`/diagnostics` -> `retention_policy`, the ONLY place job files are deleted) for (3) intermediate files of finished jobs (`select_intermediate`: identical `scene_NNN` copies, preview cache, old copies, then Luma originals) and (4) whole idle jobs; independently of the disk, delivered partner videos 30 days after their last delivery (`retention_policy.select_expired_partner`, PARTNER_VIDEO_DAYS; whole folder except job_meta.json, job marked `video_expired_at`, partner 410; block 267); at 90% it sets the existing generation pause (`generation_pause.json`, message starting `[disco]`) and lifts only its own pause under 80%. Backups: root's `/var/backups/pvs_jobs/backup_v2.sh`; reviewed source and tests in `ops/` (block 232).
- **Test material** (2026-12-11, block 236, `test_runs.py`): every test/experiment tool writes its media into its OWN run folder `jobs/_test_scratch/<run_id>_<tool>/` with `card.json` (tool, block, open/closed), served at `/test-scratch/<run>/<file>` (only folders with a card). Lasting data (blind-code keys, judge answers, calibrations, spend counters, reports) live in the store `jobs/_test_results/<family>/` (covered by the backups; never cleaned automatically). A run is closed with `python3 test_runs.py close RUN` (root): its data files are archived to `jobs/_test_results/<tool>/<RUN>/` and the cleanup (`maintenance_scheduler.clean_test_scratch`, every 6 h and tier 1 of the disk routine) then removes the run folder. Open runs are never removed (only their media at >= 90% disk) and are reminded after 14 days; material without a card: only media older than 30 days (Michele 2026-12-11), legacy material written before the change only from 2027-01-11; data files never. The legacy data files of facade/, prompt_ab/, volume/, rescompare/ are copied into the store automatically (`test_runs.migrate`). Both the production and the test-instance scratch folders are covered.

## 5. Module map (139 .py files; what matters in production vs. tools)
Production core: `api_server.py`, `listing_scraper.py` (3486 lines), `video_generation.py`, `scene_script.py`, `vision_analysis.py`, `video_editor.py`, `video_assembly.py`,
`narration.py`, `voice_generation.py`, `scene_rework.py`, `scene_timing.py`, `image_enhance.py`, `watermark_removal.py`, `photo_format.py`, `clip_provenance.py`,
`cost_tracker.py`, `cost_model.py`, `partner_*.py`, `maintenance_scheduler.py`, `job_recovery.py`, `rework_policy.py`, `camera_plan.py`, `movement_director.py`, `clip_standard.py`.
Quality / learning (shadow or measuring): `clip_pace`, `clip_flow`, `clip_arrival`, `clip_speed_probe`, `scene_risk`, `learning_*`, `narration_log`, `italian_check`, `word_*`.
Tools that are NOT production (safe to ignore when reading the app): `exp_*.py` (experiments), `docs_*.py` and `docs_append_*.py` (one-off doc appenders), `patch_*.py`, `p35/p36_apply.py`,
`gial_*.py`, `prod_*.py` (run against production on purpose), `fake_*.py` (fake-instance scenarios), `calibrate_quality`, `batch_depth_test`, `camera_test_clips`, `eval_*`, `qc_validate`.
Tests: 177 `test_*.py` / `.js` files, each prints PASS/FAIL lines; run the file for the area you touched.
**UNVERIFIED**: the exact call graph between modules (read the imports at the top of `api_server.py` first); which of the "tools" are still used.

## 6. Where to look first
- Behaviour of a route: grep the path in `api_server.py`. UI behaviour: `ui.html` (`genBtn` handler for generation, `submitRework` for rework).
- Why a decision was made: backlog.md (search the feature), status.md (what is deployed and what is NOT proven).
- Risk and tests: AUTOMATION_TEST_PLAN.md (FMEA, control plan), QUALITY_CRITERIA.md, V2_TEST_PLAN.md.
- Deploy routine: commit and push to GitHub, `git pull --no-rebase` on the server, grep check that the change landed, `py_compile` / `node --check`,
  restart (`sudo pvs-deploy` = `systemctl restart property-video`) only when no job is running, then the PASS/FAIL tests, then update the docs.

## 7. Known weaknesses (open, see backlog.md)
Clip QC misses rotation and hallucinations (high priority); rework on existing jobs needs restart-assembly, replace-photo, arrows and a narration sync gate;
no "wrong job" marker for the dashboard; repo clutter (patches, backups, experiments in the root); `api_server.py` and `listing_scraper.py` are too large (split only after the Relinx pilot).
