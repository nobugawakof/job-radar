#!/usr/bin/env bash
# Install or update Job Radar as a service on Ubuntu/Debian.
#
#   tar -xzf jobradar-linux-x86_64.tar.gz
#   cd jobradar
#   sudo ./install.sh
#
# Puts the program in /opt/job-radar (data in /opt/job-radar/jobradar-data),
# gives it port 80 (through the service), installs the Chinese font, and starts it
# at every boot as a systemd service. Running it again updates the program
# and keeps your settings and data.
set -euo pipefail

DEST=/opt/job-radar
RUN_AS=${SUDO_USER:-root}
HERE=$(cd "$(dirname "$0")" && pwd)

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

sed "s/^User=.*/User=$RUN_AS/" "$HERE/jobradar.service" > /etc/systemd/system/jobradar.service
systemctl daemon-reload
systemctl enable --now jobradar >/dev/null

echo
echo "Job Radar is running as a service (user: $RUN_AS)."
echo "  Dashboard:  http://<this server's address>/admin   (set the administrator password first)"
echo "  Log:        journalctl -u jobradar -f"
echo "  Firewall:   sudo ufw allow 80/tcp   (and the cloud security group, if any)"
