"""Send alerts to a webhook (e.g. a Telegram bot or Discord channel) and the log."""

from __future__ import annotations

import json
import logging
import urllib.request

log = logging.getLogger("bridge.alerts")


class Alerter:
    def __init__(self, webhook: str | None):
        self.webhook = webhook
        self.sent: list[str] = []   # kept for tests and the status command

    def __call__(self, message: str) -> None:
        self.sent.append(message)
        log.warning("ALERT: %s", message)
        if not self.webhook:
            return
        body = json.dumps({"text": f"[dogk-bridge] {message}", "content": f"[dogk-bridge] {message}"}).encode()
        req = urllib.request.Request(self.webhook, data=body, headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10).read()
        except Exception as e:  # an alert failure must never stop the bridge
            log.error("could not send alert: %s", e)
