#!/bin/bash
# Install the daily timer. Run from the project folder: sudo scripts/install-systemd.sh
set -euo pipefail
dir=$(pwd)
user=${SUDO_USER:?run with sudo as the user who owns the project}
[ -x "$dir/.venv/bin/tamil-word" ] || { echo "Run 'uv sync' first" >&2; exit 1; }
for unit in tamil-word.service tamil-word.timer tamil-word-check.service tamil-word-check.timer \
    tamil-word-power.service tamil-word-power.timer tamil-word-wake.service; do
    sed -e "s|@DIR@|$dir|g" -e "s|@USER@|$user|g" "systemd/$unit" > "/etc/systemd/system/$unit"
done
# Keep logs across shutdowns, so last night's shutdown and alarm can be checked.
mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=persistent\nSystemMaxUse=200M\n' > /etc/systemd/journald.conf.d/tamil-word.conf
systemctl restart systemd-journald && journalctl --flush
# Make time-sync.target wait until the clock is really synchronised.
systemctl enable systemd-time-wait-sync.service
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/tamil-word*.service /etc/systemd/system/tamil-word*.timer
systemctl enable --now tamil-word.timer tamil-word-check.timer
# Power saving does nothing until POWER_SAVING=true in .env (see docs/OPERATIONS.md).
systemctl enable tamil-word-power.timer tamil-word-wake.service
systemctl start tamil-word-power.timer
systemctl list-timers "tamil-word*" --no-pager
