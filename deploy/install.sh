#!/usr/bin/env bash
# One-time setup on the Ubuntu server. Run as root:  bash deploy/install.sh
# Safe to run again: it only creates what is missing and updates the code.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"

id dogk-bridge >/dev/null 2>&1 || useradd --system --home /var/lib/dogk-bridge --shell /usr/sbin/nologin dogk-bridge
install -d -o dogk-bridge -g dogk-bridge -m 700 /var/lib/dogk-bridge
install -d -m 755 /etc/dogk-bridge /opt/dogk-bridge

rm -rf /opt/dogk-bridge/bridge /opt/dogk-bridge/deploy
cp -a "$REPO_DIR/bridge" "$REPO_DIR/deploy" "$REPO_DIR/config.example.toml" "$REPO_DIR/README.md" /opt/dogk-bridge/

if [ ! -f /etc/dogk-bridge/config.toml ]; then
  cp /opt/dogk-bridge/config.example.toml /etc/dogk-bridge/config.toml
  echo "Created /etc/dogk-bridge/config.toml: fill it in before starting the service."
fi

cp /opt/dogk-bridge/deploy/dogk-bridge.service /etc/systemd/system/dogk-bridge.service
systemctl daemon-reload
echo "Installed. Test with:  sudo -u dogk-bridge python3 -m bridge --config /etc/dogk-bridge/config.toml once"
echo "(run from /opt/dogk-bridge). Start with: systemctl enable --now dogk-bridge"
