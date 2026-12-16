#!/usr/bin/env bash
# One-time setup on the Ubuntu server. Run as root:  bash deploy/install.sh
# Safe to run again: it only creates what is missing and updates the code.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"

id dogk-bridge >/dev/null 2>&1 || useradd --system --home /var/lib/dogk-bridge --shell /usr/sbin/nologin dogk-bridge
install -d -o dogk-bridge -g dogk-bridge -m 700 /var/lib/dogk-bridge
install -d -m 755 /etc/dogk-bridge /opt/dogk-bridge

rm -rf /opt/dogk-bridge/bridge /opt/dogk-bridge/deploy
rm -rf /opt/dogk-bridge/payout /opt/dogk-bridge/assets
cp -a "$REPO_DIR/bridge" "$REPO_DIR/deploy" "$REPO_DIR/payout" "$REPO_DIR/assets" "$REPO_DIR/config.example.toml" "$REPO_DIR/README.md" /opt/dogk-bridge/

# The payout builder runs inside the reference study checkout from the 21 Nov run.
STUDY=/opt/dogk/kaspa-kcc20-reference-study
if [ -d "$STUDY/engine/crates/checks/tests" ]; then
  # The builder reads the KCC-20 reference from beside the study's engine/. On this server it
  # was cloned next to the study instead, so link it into place.
  if [ ! -e "$STUDY/kcc20-reference" ] && [ -d /opt/dogk/kcc20-reference ]; then
    ln -s /opt/dogk/kcc20-reference "$STUDY/kcc20-reference"
  fi
  cp "$REPO_DIR/payout/dogk_payout.rs" "$REPO_DIR/payout/dogk_genesis.rs" "$STUDY/engine/crates/checks/tests/"
  echo "Building and self-testing the payout and genesis builders (first time takes a few minutes)..."
  ( cd "$STUDY/engine" && cargo test --locked -p checks --test dogk_payout --test dogk_genesis -- --nocapture --test-threads=1 2>&1 | tail -n 20 )
  for T in dogk_payout dogk_genesis; do
    BIN=$(cd "$STUDY/engine" && cargo test --locked -p checks --test "$T" --no-run --message-format=json 2>/dev/null \
          | python3 -c "import json,sys
for l in sys.stdin:
    m=json.loads(l)
    if m.get('reason')=='compiler-artifact' and m.get('executable') and m['target']['name']==sys.argv[1]: print(m['executable'])" "$T" | tail -n 1)
    install -m 755 "$BIN" "/opt/dogk-bridge/payout/${T//_/-}-builder"
    echo "Builder installed at /opt/dogk-bridge/payout/${T//_/-}-builder"
  done
else
  echo "NOTE: $STUDY not found; the payout builder was not installed."
fi
# Python environment of the service, with the pinned Kaspa SDK (same hashes as the 21 Nov run).
if [ ! -x /opt/dogk-bridge/venv/bin/python ]; then
  python3 -m venv /opt/dogk-bridge/venv
fi
if ! /opt/dogk-bridge/venv/bin/python -c "import kaspa" 2>/dev/null; then
  /opt/dogk-bridge/venv/bin/pip install -q --require-hashes -r "$STUDY/requirements.txt"
fi
/opt/dogk-bridge/venv/bin/python -c "import kaspa; print('Kaspa SDK ready in /opt/dogk-bridge/venv')"

# Everything in the data folder belongs to the service user (state files made as root included).
chown -R dogk-bridge:dogk-bridge /var/lib/dogk-bridge
chmod 700 /var/lib/dogk-bridge
[ -f /var/lib/dogk-bridge/issuer.key ] && chmod 600 /var/lib/dogk-bridge/issuer.key

if [ ! -f /etc/dogk-bridge/payout.toml ]; then
  cp "$REPO_DIR/payout/payout.example.toml" /etc/dogk-bridge/payout.toml
  echo "Created /etc/dogk-bridge/payout.toml: fill it in."
fi

if [ ! -f /etc/dogk-bridge/config.toml ]; then
  cp /opt/dogk-bridge/config.example.toml /etc/dogk-bridge/config.toml
  echo "Created /etc/dogk-bridge/config.toml: fill it in before starting the service."
fi

cp /opt/dogk-bridge/deploy/dogk-bridge.service /etc/systemd/system/dogk-bridge.service
systemctl daemon-reload
echo "Installed. Test with:  cd /opt/dogk-bridge && sudo -u dogk-bridge venv/bin/python -m bridge --config /etc/dogk-bridge/config.toml once"
echo "(run from /opt/dogk-bridge). Start with: systemctl enable --now dogk-bridge"
