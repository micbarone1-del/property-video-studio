# CLAUDE.md - rules for any Claude Code session working on Property Video Studio

Read first, in this order: `ARCHITECTURE.md` (map), then the LAST sections of `status.md` and `backlog.md` (current state, open items).
These files are the source of truth, not older chats. If something they say is not verified, it is marked UNVERIFIED: verify before relying on it.
The register (every command block run, with output and evidence, and every LETTURA in full) is `docs/registro.md` in this repo, from block 70: no IPs, keys, emails or access details (public repo).
The Claude project "AI proerty video" (claude.ai) holds `claude/controlli-opus.md` (reviewer's checks, plan, standing requests) and the older register, blocks up to 69
(`claude/registro-operativo.md`). If you cannot read them from here, ask Michele to paste the section you need.

## Who and where
- Michele works from an iPad, writes in Italian: answer him in Italian, short, plain language; group questions in one paragraph; one task at a time.
- You run as the Linux user `pvsdev` (not root, no general sudo) in `/home/pvsdev/property-video-studio` (your own copy). Production is `/var/www/property-video-studio`
  (readable, NOT writable by you); `jobs/` there is read-only for you; `.env` and `/root/pvs_overrides.env` are not readable and must never be printed or committed.
- The only three sudo commands you have: `sudo /usr/local/bin/pvs-status` (read-only: process, effective PVS_ settings, job states, last errors),
  `sudo /usr/local/bin/pvs-deploy` (release: refuses with jobs running; notes the rollback commit; pulls main; py_compile / node --check, old code put back if
  they fail; `systemctl restart property-video`; checks) and `sudo /usr/local/bin/pvs-keep <job_id>` (sets "Tieni" on one job; only sets, never removes; register 322).
  Run `pvs-deploy` ONLY after Michele's explicit ok in this chat for that release.
- The server runs under systemd since 2026-12-22 (`property-video.service`, register 322-323): `start.sh --foreground` inside a `screen` session
  (`property-video`), restarted automatically within ~10 s if it crashes. Restart only with `systemctl restart property-video` (pvs-deploy does it).

## Absolute rules
1. NEVER write or run a command that deletes anything under any `jobs/` folder. If something there must go, name the exact path and let Michele run it. A correction of a risky command comes BEFORE it, never after.
2. The repo is public: never commit secrets, keys, tokens, customer photos or job data.
3. Never spend without Michele's ok: any paid call (Anthropic, Luma ~1.20 USD per clip, fal.ai, voice). Say the estimate first; use the fake instance (`fake_providers.py`, zero cost) for tests.
4. Never touch the original newsletter codebase elsewhere on the server.
5. Narration rules and the text sent to Luma are NOT changed without evidence and Michele's explicit ok. The narration sync machinery (narration.py / scene_timing.py / listing_scraper.py) is the only place for narration timing logic.

## Review rule (Michele + Opus, 2026-12-01)
1. Documents, tests, fake instance, read-only work: go ahead without asking, record everything in the register, then open a pull request. Michele merges it.
2. Changes to the app's code: BEFORE the pull request, have the diff reviewed by a NEW sub-agent without the context of the work, and report the outcome in the pull request. Michele merges it.
3. ONLY for releases touching Relinx, delivery, costs or job state, for narration and the text sent to Luma, for the QC threshold, and for spending above 5 EUR: ALSO ask for Opus's review, giving the pull request number
   (for a spend without a pull request, Opus reviews the request before the spend).
This rule decides who reviews. It does not replace the absolute rules above: any spend, even under 5 EUR, and every `pvs-deploy` still need Michele's explicit ok. LETTURA before code and the requirement confirmation (point 4 of "How to change code") also stay.

4. Anything Relinx sees (states, fields, webhooks, timing): propose it to Michele FIRST, explaining the effect for Relinx. It is made only after Relinx agrees. The partner states are the ones agreed on 2026-09-30, with `in_review`.
5. Decisions are asked to Michele, not to Opus. An opinion from Opus is not a decision. For an Opus review (only the cases in point 3), write everything needed in the pull request: Michele sends Opus only its number.

## How to change code
1. Before any code: a "LETTURA" entry in the register: functions/lines already doing this or something close (search the BARE function name, frontend AND backend, manual AND URL/partner flows, old AND new), which existing function you extend and why no new one is needed, and the concrete reason for any new file/module/switch/constant. No new module, switch or constant without Michele's ok after review.
2. One shared implementation, never two parallel ones. Verify the actual mechanism, not only the values.
3. Work on a BRANCH, never straight on main. main is updated in one go, with all files, after the ok.
4. Confirm the requirement in plain language before touching job state, auth or cost logic. Note the rollback commit.
5. Tests: numbered steps with PASS/FAIL like `V2_TEST_PLAN.md`; run them before calling anything done. Measure a model-based feature on the REAL use case (not a convenient sample). "Not run" stays "not run" until there is evidence.
6. Risk areas (job state, cost, rework, recovery, partner API, webhook, delivery, quality gate): update `AUTOMATION_TEST_PLAN.md` (FMEA rows, test status, control plan) in the same commit.
7. Documentation: update `status.md` and `backlog.md` once a day at the end of the day, append-only, dated, specific, never rounded up to "done". Scenes are numbered from 1 in anything shown to Michele.
8. After every command block or release step, add an entry to the register: block number, text, output, what you declare done and with what evidence.
