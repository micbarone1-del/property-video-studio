#!/bin/bash
# backup_v2.sh -- nightly backup of the jobs/ folder (daily copies that share unchanged files, a full tarball every Sunday) and of the config/data files outside jobs/.
# Lives OUTSIDE the git repo on purpose (like backup_jobs.sh). 2026-11-23. 2026-12-11 (block 232): weekly tarball verified -> <tarball>.ok.
#   daily copy   $DEST/snap_YYYY-MM-DD/         a complete, browsable copy of jobs/; files unchanged since the previous day are hard links (no extra space)
#   weekly       $DEST/jobs_YYYY-MM-DD_weekly.tar.gz   a full independent tarball (Sundays), kept 28 days
#   config       $DEST/config/config_YYYY-MM-DD.tar.gz  *.json of the app folder + .env, root-only, kept 30 days
# It NEVER writes to or deletes anything in the live jobs/ folder. The only deletions are of its OWN old copies inside $DEST, matched by an exact name pattern AND an older date.
set -u
SRC="${PVS_BK_SRC:-/var/www/property-video-studio/jobs}"
APP="${PVS_BK_APP:-/var/www/property-video-studio}"
DEST="${PVS_BK_DEST:-/var/backups/pvs_jobs}"
KEEP_DAYS="${PVS_BK_KEEP_DAYS:-30}"
KEEP_WEEKLY_DAYS="${PVS_BK_KEEP_WEEKLY_DAYS:-28}"
MIN_FREE_GB="${PVS_BK_MIN_FREE_GB:-10}"
TODAY="${PVS_BK_TODAY:-$(date +%F)}"
LOG="$DEST/backup.log"
log() { mkdir -p "$DEST"; echo "$(date '+%Y-%m-%d %H:%M:%S') [v2] $*" >> "$LOG"; }
fail() { log "FAILED: $*"; echo "backup_v2 FAILED: $*" >&2; exit 1; }

[ -d "$SRC" ] || fail "source folder $SRC does not exist"
mkdir -p "$DEST" || fail "cannot create $DEST"
AVAIL=$(df --output=avail -B1G "$DEST" | tail -1 | tr -d ' ')
[ "$AVAIL" -ge "$MIN_FREE_GB" ] || fail "only ${AVAIL} GB free, need at least ${MIN_FREE_GB} GB"

# ---- 1. daily copy -------------------------------------------------------------------------
NEW="$DEST/snap_$TODAY"
if [ -d "$NEW" ]; then
  log "daily copy snap_$TODAY already exists: skipped"
else
  PREV=$(ls -1d "$DEST"/snap_[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] 2>/dev/null | sort | grep -v "snap_$TODAY\$" | tail -1)
  PART="$DEST/.partial_$TODAY"
  rm -rf "$PART"
  if [ -n "$PREV" ]; then LINK="--link-dest=$PREV"; else LINK=""; fi
  rsync -a --numeric-ids $LINK "$SRC/" "$PART/"
  RC=$?
  if [ $RC -ne 0 ] && [ $RC -ne 24 ]; then rm -rf "$PART"; fail "rsync exit code $RC"; fi   # 24 = some files vanished while copying (a job was running): not an error
  mv "$PART" "$NEW" && touch "$NEW" || fail "could not finalise snap_$TODAY"
  log "daily copy created: snap_$TODAY (previous: ${PREV:-none}, rsync code $RC)"
fi

# ---- 2. weekly full tarball (Sundays, or PVS_BK_FORCE_WEEKLY=1) -----------------------------
DOW=$(date -d "$TODAY" +%u)
if [ "$DOW" = "7" ] || [ "${PVS_BK_FORCE_WEEKLY:-0}" = "1" ]; then
  W="$DEST/jobs_${TODAY}_weekly.tar.gz"
  if [ ! -f "$W" ]; then
    tar czf "$W.tmp" -C "$(dirname "$SRC")" "$(basename "$SRC")" && mv "$W.tmp" "$W" || { rm -f "$W.tmp"; fail "weekly tarball failed"; }
    log "weekly tarball created: $(basename "$W") ($(du -h "$W" | cut -f1))"
  fi
  # 2026-12-11 (register block 232, Michele): verify the tarball reads back completely (tar's OWN exit code: gzip CRC/truncation and
  # tar-level damage both fail it; one decompression pass); only then write the .ok marker.
  # The disk routine (maintenance_scheduler tier 2) counts as "minimum" only weekly tarballs that carry .ok.
  if [ -f "$W" ] && [ ! -f "$W.ok" ]; then
    LST="$DEST/.verify_list.tmp"
    if tar tzf "$W" > "$LST" 2>/dev/null && N=$(wc -l < "$LST") && [ "$N" -gt 0 ]; then
      echo "verified $(date '+%F %T') entries=$N" > "$W.ok" && log "weekly tarball verified: $(basename "$W") ($N entries)"
    else
      log "FAILED: weekly tarball does NOT verify: $(basename "$W") (no .ok written)"; echo "backup_v2: weekly tarball does not verify" >&2
    fi
    rm -f "$LST"
  fi
fi

# ---- 3. config + data files outside jobs/ --------------------------------------------------
mkdir -p "$DEST/config" && chmod 700 "$DEST/config"
CF="$DEST/config/config_$TODAY.tar.gz"
FILES=$(cd "$APP" && ls -1 *.json 2>/dev/null | grep -v -E '^maintenance_(status|last_run)\.json$' ; [ -f "$APP/.env" ] && echo .env)
if [ -n "$FILES" ]; then
  ( cd "$APP" && tar czf "$CF.tmp" $FILES ) && chmod 600 "$CF.tmp" && mv "$CF.tmp" "$CF" || { rm -f "$CF.tmp"; fail "config bundle failed"; }
  log "config bundle created: config_$TODAY.tar.gz ($(echo $FILES | wc -w) files)"
fi

# ---- 4. prune our OWN old copies (exact name pattern + older date; ISO dates compare as text) --
CUT=$(date -d "$TODAY - $KEEP_DAYS days" +%F)
CUTW=$(date -d "$TODAY - $KEEP_WEEKLY_DAYS days" +%F)
for d in "$DEST"/snap_*; do
  [ -d "$d" ] || continue; n=$(basename "$d")
  if [[ "$n" =~ ^snap_([0-9]{4}-[0-9]{2}-[0-9]{2})$ ]] && [[ "${BASH_REMATCH[1]}" < "$CUT" ]]; then rm -rf -- "$DEST/$n" && log "pruned daily copy $n"; fi
done
for f in "$DEST"/jobs_*_weekly.tar.gz; do
  [ -f "$f" ] || continue; n=$(basename "$f")
  if [[ "$n" =~ ^jobs_([0-9]{4}-[0-9]{2}-[0-9]{2})_weekly\.tar\.gz$ ]] && [[ "${BASH_REMATCH[1]}" < "$CUTW" ]]; then rm -f -- "$DEST/$n" "$DEST/$n.ok" && log "pruned weekly $n"; fi
done
for f in "$DEST"/config/config_*.tar.gz; do
  [ -f "$f" ] || continue; n=$(basename "$f")
  if [[ "$n" =~ ^config_([0-9]{4}-[0-9]{2}-[0-9]{2})\.tar\.gz$ ]] && [[ "${BASH_REMATCH[1]}" < "$CUT" ]]; then rm -f -- "$DEST/config/$n" && log "pruned config $n"; fi
done
log "done"
exit 0
