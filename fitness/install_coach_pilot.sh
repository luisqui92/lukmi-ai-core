#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY=/opt/lukmi-ai/.venv/bin/python
[ -x "$PY" ] || PY="$PWD/.venv/bin/python"
"$PY" -m fitness.activate_coach_pilot "$@"
sudo tee /etc/systemd/system/atletika-coach.service >/dev/null <<EOF
[Unit]
Description=ATLETIKA WhatsApp daily coach
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
User=ubuntu
WorkingDirectory=$PWD
ExecStart=$PY -m fitness.coach_reminders --apply
NoNewPrivileges=true
PrivateTmp=true
TimeoutStartSec=180
EOF
sudo tee /etc/systemd/system/atletika-coach.timer >/dev/null <<'EOF'
[Unit]
Description=ATLETIKA daily reminders at 08:00 Bolivia
[Timer]
OnCalendar=*-*-* 12:00:00 UTC
AccuracySec=1s
Persistent=true
[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl stop athletika-demo-20261214.timer 2>/dev/null || true
sudo systemctl enable --now atletika-coach.timer
sudo systemctl list-timers --all atletika-coach.timer
echo "PROGRAMADOR PILOTO ACTIVO"
