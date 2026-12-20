#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# start_fake.sh -- SECOND instance with FAKE providers (backlog 58a)
#   port 8001, own jobs folder, zero cost, nothing leaves the machine
#   (no fal/Luma/ElevenLabs/Claude call, no real email/push/webhook).
# The real instance (start.sh, port 8000, jobs/) is not touched.
# Usage: ./start_fake.sh        Stop: screen -S property-video-fake -X quit
# Runs the code and the venv/ of the folder this script is in. Unset variables = the defaults below (root, /var/www):
#   PVS_JOBS_DIR (jobs), PVS_FAKE_DIR (state), UVICORN_HOST (address; pvsdev MUST use 127.0.0.1).
# Faults: edit <state>/faults.json (see fake_providers.py).   Log: <state>/property-video-fake.log
# Alerts: a dummy sender is set when none is given (2026-12-20, register 301): smtplib is replaced in fake mode, so the mails are recorded
#   in the outbox and nothing is sent; without a sender every alert was "skipped" and the tests that count mails failed.
# What would have left the machine: <state>/outbox.jsonl (agency_logo.py uses urllib and is NOT captured: no logos in tests)
# ─────────────────────────────────────────────────────────────────────────────
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$PROJECT_DIR/venv"
FAKE_JOBS="${PVS_JOBS_DIR:-/var/www/pvs_fake_jobs}"
FAKE_STATE="${PVS_FAKE_DIR:-/var/www/pvs_fake_state}"
BIND_HOST="${UVICORN_HOST:-0.0.0.0}"
LOG_FILE="$FAKE_STATE/property-video-fake.log"
PORT=8001
SCREEN_NAME="property-video-fake"

cd "$PROJECT_DIR" || exit 1
mkdir -p "$FAKE_JOBS" "$FAKE_STATE"
fuser -k $PORT/tcp 2>/dev/null
screen -S "$SCREEN_NAME" -X quit 2>/dev/null
screen -wipe 2>/dev/null
sleep 1
screen -dmS "$SCREEN_NAME" bash -c "
    cd $PROJECT_DIR
    source $VENV_DIR/bin/activate
    ALERT_EMAIL_FROM=\${ALERT_EMAIL_FROM:-fake-sender@localhost} ALERT_EMAIL_PASSWORD=\${ALERT_EMAIL_PASSWORD:-fake-not-real} \
    PVS_FAKE_PROVIDERS=1 PVS_JOBS_DIR=$FAKE_JOBS PVS_FAKE_DIR=$FAKE_STATE PVS_DATA_DIR=$FAKE_STATE/data \
      uvicorn api_server:app --host $BIND_HOST --port $PORT 2>&1 | tee $LOG_FILE
"
sleep 5
HEALTH=$(curl -s --max-time 5 http://localhost:$PORT/health 2>/dev/null)
echo "$HEALTH"
if echo "$HEALTH" | grep -q '"fake_providers":true'; then
    echo "FAKE instance OK on port $PORT (UI: http://$(hostname -I | awk '{print $1}'):$PORT) -- listening on $BIND_HOST"
else
    echo "FAKE instance NOT healthy -- see $LOG_FILE"
    exit 1
fi
