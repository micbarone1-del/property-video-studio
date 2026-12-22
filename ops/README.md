# ops/ - root scripts kept here for review and history (2026-12-11, register block 232)

These scripts run as root OUTSIDE the app folder. The copy that runs is the one in `/var/backups/pvs_jobs/`;
this folder is the reviewed source. Michele installs a new version with a root block from the register. No secrets here.

- `backup_v2.sh`: nightly backup of jobs/ (daily hard-link copies, weekly tarball on Sundays, config bundles); since block 232 the weekly
  tarball is verified (gzip -t + full listing) and only then gets `<tarball>.ok`. The disk routine (maintenance_scheduler tier 2) counts
  as the minimum to keep only verified weekly tarballs.
- `test_backup_v2.sh`: PASS/FAIL tests on a throwaway mktemp folder (never the real jobs/). Run: `bash ops/test_backup_v2.sh`.
- `pvs-deploy` (2026-12-22, register 322): the release command (`/usr/local/bin/pvs-deploy`, sudo for pvsdev). Since register 322 it restarts
  the server through systemd (`systemctl restart property-video`) instead of `./start.sh`, and waits up to 60 s for /health.
- `property-video.service` (register 322): the systemd unit (`/etc/systemd/system/`). Type=simple + `start.sh --foreground`, Restart=always:
  a crashed server is restarted within ~10 s (before, screen exited 0 and Restart=on-failure never fired, register 321).
- `pvs-keep` (register 322): `sudo pvs-keep <job_id>` sets "Tieni" on one job through the server's endpoint; reads the operator key from
  .env without printing it; can only set the flag. Log /var/log/pvs-keep.log.
