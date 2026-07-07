"""Pending-request store: maps a short confirmation code to a prepared order.

Codes are single-use and expire after a TTL, so an intercepted or stale code
can't book anything. Persisted as JSON so a restart doesn't drop an in-flight
confirmation.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import asdict, dataclass, field


@dataclass
class PendingOrder:
    code: str
    intent: str
    summary: str
    deeplink: str
    total_estimate: str
    created_at: float
    expires_at: float


@dataclass
class PendingStore:
    path: str
    ttl_seconds: int = 600
    pending: dict[str, PendingOrder] = field(default_factory=dict)

    def load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except (json.JSONDecodeError, OSError):
            return
        for code, data in raw.items():
            self.pending[code] = PendingOrder(**data)

    def save(self) -> None:
        tmp = f"{self.path}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({c: asdict(o) for c, o in self.pending.items()}, handle, indent=2)
        os.replace(tmp, self.path)

    def _purge_expired(self) -> None:
        now = time.time()
        for code in [c for c, o in self.pending.items() if o.expires_at < now]:
            del self.pending[code]

    def create(self, *, intent: str, summary: str, deeplink: str, total_estimate: str) -> PendingOrder:
        self._purge_expired()
        # 4-digit numeric code, unique among live pendings.
        while True:
            code = f"{secrets.randbelow(10000):04d}"
            if code not in self.pending:
                break
        now = time.time()
        order = PendingOrder(
            code=code,
            intent=intent,
            summary=summary,
            deeplink=deeplink,
            total_estimate=total_estimate,
            created_at=now,
            expires_at=now + self.ttl_seconds,
        )
        self.pending[code] = order
        self.save()
        return order

    def redeem(self, code: str) -> PendingOrder | None:
        """Return the order for a valid, unexpired code and consume it. One-shot."""
        self._purge_expired()
        order = self.pending.get(code.strip())
        if order is None:
            return None
        del self.pending[code.strip()]  # single-use
        self.save()
        return order
