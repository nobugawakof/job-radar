#!/usr/bin/env bash
# Install or update Job Radar as a service on Ubuntu/Debian.
#
#   tar -xzf jobradar-linux-x86_64.tar.gz
#   cd jobradar
#   sudo ./install.sh            (port 80)
#   sudo ./install.sh 8080       (another port)
#
# Puts the program in /opt/job-radar (data in /opt/job-radar/jobradar-data),
# gives it port 80 (through the service), installs the Chinese font, and starts it
# at every boot as a systemd service. Running it again updates the program
# and keeps your settings and data. Later updates: sudo jobradar-update
set -euo pipefail

DEST=/opt/job-radar
RUN_AS=${SUDO_USER:-root}
HERE=$(cd "$(dirname "$0")" && pwd)
UNIT=/etc/systemd/system/jobradar.service

# The port: the one given, else the one an earlier install used, else 80.
PORT=${1:-}
if [ -z "$PORT" ] && [ -e "$UNIT" ]; then
  PORT=$(sed -n 's/.*--port \([0-9]*\).*/\1/p' "$UNIT" | head -n1)
fi
PORT=${PORT:-80}
case "$PORT" in
  ''|*[!0-9]*) echo "The port must be a number, e.g.  sudo ./install.sh 8080"; exit 1 ;;
esac

if [ "$(id -u)" -ne 0 ]; then
  echo "Run it with sudo:  sudo ./install.sh"
  exit 1
fi

echo "Installing the Chinese font for résumés (fonts-wqy-zenhei)..."
if ! (apt-get install -y fonts-wqy-zenhei >/dev/null 2>&1 || \
      (apt-get update >/dev/null 2>&1 && apt-get install -y fonts-wqy-zenhei >/dev/null 2>&1)); then
  echo "  (couldn't install it; Chinese résumés need it: sudo apt install fonts-wqy-zenhei)"
fi

systemctl stop jobradar 2>/dev/null || true
mkdir -p "$DEST/jobradar-data"
install -m 755 "$HERE/jobradar" "$DEST/jobradar"
if [ ! -e "$DEST/jobradar-data/config.toml" ]; then
  cp "$HERE/jobradar-data/config.toml" "$DEST/jobradar-data/config.toml"
fi
chown -R "$RUN_AS": "$DEST"
[ -e "$HERE/BUILD" ] && cp "$HERE/BUILD" "$DEST/.build"
# the one-command updater
[ -e "$HERE/jobradar-update" ] && install -m 755 "$HERE/jobradar-update" /usr/local/bin/jobradar-update

sed -e "s/^User=.*/User=$RUN_AS/" -e "s|web --no-browser.*|web --no-browser --port $PORT|" \
  "$HERE/jobradar.service" > "$UNIT"
systemctl daemon-reload
systemctl enable --now jobradar >/dev/null

echo
echo "Job Radar is running as a service (user: $RUN_AS)."
if [ "$PORT" = 80 ]; then ADDR="http://<this server's address>"; else ADDR="http://<this server's address>:$PORT"; fi
echo "  Dashboard:  $ADDR/admin   (set the administrator password first)"
echo "  Log:        sudo journalctl -u jobradar -f"
echo "  Update:     sudo jobradar-update"
echo "  Firewall:   sudo ufw allow $PORT/tcp   (and the cloud security group, if any)"
echo "  If port $PORT is taken, Job Radar uses 8080-8089 instead: see the log."
