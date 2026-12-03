"""Persistent Web Push subscriptions and VAPID-backed delivery for Mini Live."""
from __future__ import annotations

import base64
import json
import sqlite3
import threading
from pathlib import Path
from typing import Callable


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class WebPushStore:
    def __init__(self, path: Path, *, sender: Callable[[dict, dict], bool] | None = None) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._sender = sender
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS push_subscriptions (endpoint TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        self._private_key, self.public_key = self._load_or_create_vapid_keys()

    def _connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def _load_or_create_vapid_keys(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        key_path = self.path.with_suffix(".vapid.json")
        if key_path.exists():
            raw = json.loads(key_path.read_text())
            private_value = int(raw["private"])
            private_key = ec.derive_private_key(private_value, ec.SECP256R1())
        else:
            private_key = ec.generate_private_key(ec.SECP256R1())
            key_path.write_text(json.dumps({"private": str(private_key.private_numbers().private_value)}))
            key_path.chmod(0o600)
        public = private_key.public_key().public_numbers()
        public_bytes = b"\x04" + public.x.to_bytes(32, "big") + public.y.to_bytes(32, "big")
        return private_key, _b64url(public_bytes)

    def register(self, subscription: dict) -> bool:
        endpoint = str(subscription.get("endpoint") or "")
        keys = subscription.get("keys") or {}
        if not endpoint.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
            return False
        with self._lock, self._connect() as db:
            db.execute("INSERT OR REPLACE INTO push_subscriptions(endpoint,payload) VALUES(?,?)",
                       (endpoint[:2048], json.dumps(subscription)))
        return True

    def subscriptions(self) -> list[dict]:
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT payload FROM push_subscriptions ORDER BY endpoint").fetchall()
        return [json.loads(row[0]) for row in rows]

    def send(self, payload: dict) -> int:
        sender = self._sender or self._send_web_push
        delivered = 0
        for subscription in self.subscriptions():
            try:
                if sender(subscription, payload):
                    delivered += 1
            except Exception:
                continue
        return delivered

    def _send_web_push(self, subscription: dict, payload: dict) -> bool:
        from cryptography.hazmat.primitives import serialization
        from pywebpush import WebPushException, webpush
        private_der = self._private_key.private_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        private_key = _b64url(private_der)
        try:
            webpush(
                subscription_info=subscription,
                data=json.dumps(payload),
                vapid_private_key=private_key,
                vapid_claims={"sub": "mailto:mini-live@local.invalid"},
                ttl=60,
            )
            return True
        except WebPushException:
            return False
