#!/usr/bin/env bash
# Bot runner: ./run.sh [start|stop|status|restart|reset]

set -euo pipefail
cd "$(dirname "$0")"

PID_FILE="data/bot.pid"
DB_FILE="data/dobrydom.db"

stop_bot() {
    # Kill by PID file first
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null
            for i in $(seq 1 10); do
                kill -0 "$pid" 2>/dev/null || break
                sleep 0.2
            done
            # Force kill if still alive
            kill -9 "$pid" 2>/dev/null || true
        fi
        rm -f "$PID_FILE"
    fi
    # Fallback: kill any remaining bot processes
    pkill -9 -f "bot\.main" 2>/dev/null || true
    sleep 0.5
    sqlite3 "$DB_FILE" "PRAGMA wal_checkpoint(TRUNCATE);" 2>/dev/null || true
    rm -f "${DB_FILE}-shm" "${DB_FILE}-wal"
}

start_bot() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "Bot already running (PID: $(cat "$PID_FILE")). Use 'restart' to replace it."
        exit 1
    fi
    python3 -m bot.main &
    echo "Bot started (PID: $!)"
}

status_bot() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "Bot running (PID: $(cat "$PID_FILE"))"
    else
        echo "Bot not running"
    fi
}

reset_bot() {
    stop_bot
    rm -f "$DB_FILE" "${DB_FILE}-wal" "${DB_FILE}-shm"
    echo "Database wiped. Setup wizard will trigger on next /start in group."
    start_bot
}

case "${1:-start}" in
    start) start_bot ;;
    restart) stop_bot; sleep 0.5; start_bot ;;
    stop) stop_bot; echo "Bot stopped" ;;
    status) status_bot ;;
    reset) reset_bot ;;
    *) echo "Usage: $0 {start|stop|status|restart|reset}" ;;
esac
