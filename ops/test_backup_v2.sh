#!/bin/bash
# test_backup_v2.sh -- numbered PASS/FAIL tests of backup_v2.sh on a THROWAWAY folder made with mktemp (never on the real jobs/). 2026-11-23. Run: bash test_backup_v2.sh
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d); [ -n "$T" ] && [ -d "$T" ] || { echo "no temp dir"; exit 2; }
FAILS=0
check() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; FAILS=$((FAILS+1)); fi; }
export PVS_BK_SRC="$T/app/jobs" PVS_BK_APP="$T/app" PVS_BK_DEST="$T/dest" PVS_BK_MIN_FREE_GB=0
mkdir -p "$T/app/jobs/j1" "$T/app/jobs/j2" "$T/dest"
head -c 1000000 /dev/urandom > "$T/app/jobs/j1/video.mp4"
echo meta1 > "$T/app/jobs/j1/job_meta.json"
echo keep > "$T/app/jobs/j2/a.txt"; echo gone > "$T/app/jobs/j2/deleted_later.txt"
echo '{"agencies":[]}' > "$T/app/agencies.json"; echo "SECRET=1" > "$T/app/.env"; echo '{}' > "$T/app/maintenance_status.json"
tree_sum() { (cd "$1" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-16); }
BEFORE=$(tree_sum "$PVS_BK_SRC")
BK="bash $HERE/backup_v2.sh"
D=$T/dest
PVS_BK_TODAY=2026-12-01 $BK; RC=$?
check "B1 first run exits 0 and creates snap_2026-12-01" "[ $RC -eq 0 ] && [ -d $D/snap_2026-12-01 ]"
check "B2 daily copy is identical to the source (checksums of every file)" "[ \"\$(tree_sum $D/snap_2026-12-01)\" = \"$BEFORE\" ]"
check "B3 daily copy folder has a recent timestamp (the health card reads it)" "[ \$(( \$(date +%s) - \$(stat -c %Y $D/snap_2026-12-01) )) -lt 120 ]"
PVS_BK_TODAY=2026-12-02 $BK
I1=$(stat -c %i "$D/snap_2026-12-01/j1/video.mp4"); I2=$(stat -c %i "$D/snap_2026-12-02/j1/video.mp4")
check "B4 second copy with nothing changed shares the big file (same file on disk = no extra space)" "[ $I1 = $I2 ]"
check "B4b second copy is identical to the source" "[ \"\$(tree_sum $D/snap_2026-12-02)\" = \"$BEFORE\" ]"
echo meta2 > "$PVS_BK_SRC/j1/job_meta.json"; touch -d "+2 minutes" "$PVS_BK_SRC/j1/job_meta.json";   # a real edit happens at a later time than the first copy (the quick check compares size + whole-second time)
  rm "$PVS_BK_SRC/j2/deleted_later.txt"; echo new > "$PVS_BK_SRC/j2/new.txt"
BEFORE2=$(tree_sum "$PVS_BK_SRC")
PVS_BK_TODAY=2026-12-03 $BK
check "B5 the old copy keeps the OLD content of a file changed in the source" "[ \"\$(cat $D/snap_2026-12-02/j1/job_meta.json)\" = meta1 ]"
check "B6 the old copies still have the file deleted from the source" "[ -f $D/snap_2026-12-02/j2/deleted_later.txt ] && [ -f $D/snap_2026-12-01/j2/deleted_later.txt ]"
check "B7 the new copy matches the changed source: new content, new file, deleted file gone" "[ \"\$(tree_sum $D/snap_2026-12-03)\" = \"$BEFORE2\" ] && [ ! -e $D/snap_2026-12-03/j2/deleted_later.txt ]"
check "B7b the unchanged big file is still shared in the third copy" "[ \$(stat -c %i $D/snap_2026-12-03/j1/video.mp4) = $I1 ]"
PVS_BK_TODAY=2026-12-03 $BK; RC=$?
check "B8 running twice on the same day is harmless (exit 0, still one copy for that day)" "[ $RC -eq 0 ] && [ \$(ls -d $D/snap_2026-12-03* | wc -l) -eq 1 ]"
check "B9 the source folder is unchanged by the backup (checksums)" "[ \"\$(tree_sum $PVS_BK_SRC)\" = \"$BEFORE2\" ]"
CF=$D/config/config_2026-12-03.tar.gz
check "B10 config bundle exists, file mode 600, folder mode 700" "[ -f $CF ] && [ \$(stat -c %a $CF) = 600 ] && [ \$(stat -c %a $D/config) = 700 ]"
check "B11 config bundle holds agencies.json and .env but NOT maintenance_status.json" "tar tzf $CF | grep -qx agencies.json && tar tzf $CF | grep -qx '.env' && ! tar tzf $CF | grep -q maintenance_status"
PVS_BK_TODAY=2026-12-06 $BK
W=$D/jobs_2026-12-06_weekly.tar.gz
check "B12 a Sunday makes a weekly tarball that reads back completely and holds the source files" "[ -f $W ] && gzip -t $W && tar tzf $W | grep -q 'jobs/j1/video.mp4'"
check "B13 a Wednesday makes no weekly tarball" "[ ! -e $D/jobs_2026-12-02_weekly.tar.gz ]"
check "B20 (2026-12-11) the weekly tarball is verified: .ok marker written with its entry count, logged" "[ -f $W.ok ] && grep -q 'entries=' $W.ok && grep -q 'weekly tarball verified: jobs_2026-12-06_weekly.tar.gz' $D/backup.log"
BAD=$D/jobs_2026-12-13_weekly.tar.gz; echo notgzip > $BAD
PVS_BK_TODAY=2026-12-13 $BK 2>/dev/null
check "B21 (2026-12-11) a tarball that does not read back gets NO .ok and a FAILED line" "[ ! -e $BAD.ok ] && grep -q 'does NOT verify: jobs_2026-12-13_weekly.tar.gz' $D/backup.log"
rm -f $BAD; rm -rf $D/snap_2026-12-13
BAD2=$D/jobs_2026-12-20_weekly.tar.gz; head -c 20000 /dev/urandom | gzip > $BAD2
PVS_BK_TODAY=2026-12-20 $BK 2>/dev/null
check "B22 (2026-12-11 review) valid gzip but NOT a tar: no .ok, FAILED line, no temp list left" "[ ! -e $BAD2.ok ] && grep -q 'does NOT verify: jobs_2026-12-20_weekly.tar.gz' $D/backup.log && [ ! -e $D/.verify_list.tmp ]"
rm -f $BAD2; rm -rf $D/snap_2026-12-20
mkdir -p $D/snap_2026-10-01 $D/snap_keepme_notadate; echo x > $D/jobs_2026-11-23_0300.tar.gz
touch $D/jobs_2026-10-01_weekly.tar.gz $D/jobs_2026-10-01_weekly.tar.gz.ok; echo x > $D/config/config_2026-10-01.tar.gz
PVS_BK_TODAY=2026-12-07 $BK
check "B14 a daily copy older than 30 days is removed, recent ones are kept" "[ ! -d $D/snap_2026-10-01 ] && [ -d $D/snap_2026-12-01 ]"
check "B15 anything that does not match the exact name pattern is left alone (odd folder, old-style tarball)" "[ -d $D/snap_keepme_notadate ] && [ -f $D/jobs_2026-11-23_0300.tar.gz ]"
check "B16 old weekly (>28 days) with its .ok and old config (>30 days) are removed, this week's weekly is kept" "[ ! -e $D/jobs_2026-10-01_weekly.tar.gz ] && [ ! -e $D/jobs_2026-10-01_weekly.tar.gz.ok ] && [ ! -e $D/config/config_2026-10-01.tar.gz ] && [ -f $W ]"
PVS_BK_MIN_FREE_GB=99999999 PVS_BK_TODAY=2026-12-08 $BK 2>/dev/null; RC=$?
check "B17 not enough free space: exits non-zero and creates nothing" "[ $RC -ne 0 ] && [ ! -d $D/snap_2026-12-08 ]"
PVS_BK_SRC=$T/nope PVS_BK_TODAY=2026-12-08 $BK 2>/dev/null; RC=$?
check "B18 missing source: exits non-zero, no copy, no leftover partial folder" "[ $RC -ne 0 ] && [ ! -d $D/snap_2026-12-08 ] && ! ls -d $D/.partial_* 2>/dev/null | grep -q ."
check "B19 the log records the runs and the failures" "grep -q 'daily copy created: snap_2026-12-03' $D/backup.log && grep -q FAILED $D/backup.log"
echo "test_backup_v2 FAILS $FAILS"
[ -n "$T" ] && rm -rf "$T"
[ $FAILS -eq 0 ]
