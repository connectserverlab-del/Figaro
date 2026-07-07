"""Figaro configuration — all secrets and personalization come from the
environment (never committed). See README for the full list.

Figaro is a personal concierge: you trigger a request, it texts you an order
summary + a confirmation code, you reply the code, and it texts back a one-tap
deep link that opens Uber / Lyft / DoorDash / Uber Eats pre-filled.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


class ConfigError(Exception):
    pass


@dataclass
class Location:
    label: str
    lat: float
    lng: float
    address: str = ""


@dataclass
class Settings:
    # Twilio
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_from: str
    owner_phone: str  # your phone — the only number allowed to confirm
    # Security: callers of /request must present this shared token.
    trigger_token: str
    # Public HTTPS base URL of this service (used to validate Twilio signatures).
    public_base_url: str
    # Behavior
    code_ttl_seconds: int = 600
    state_file: str = "figaro_state.json"
    # Personalization (saved places + a default coffee order)
    locations: dict[str, Location] = field(default_factory=dict)
    default_coffee_query: str = "matcha latte"


def _req(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        raise ConfigError(f"Missing required environment variable: {name}")
    return val


def load_settings() -> Settings:
    locations: dict[str, Location] = {}
    raw_locations = os.environ.get("FIGARO_LOCATIONS", "").strip()
    if raw_locations:
        # JSON like: {"home": {"lat":..,"lng":..,"address":".."}, "work": {...}}
        try:
            parsed = json.loads(raw_locations)
        except json.JSONDecodeError as exc:
            raise ConfigError(f"FIGARO_LOCATIONS is not valid JSON: {exc}") from exc
        for key, data in parsed.items():
            locations[key] = Location(
                label=data.get("label", key),
                lat=float(data["lat"]),
                lng=float(data["lng"]),
                address=data.get("address", ""),
            )

    return Settings(
        twilio_account_sid=_req("TWILIO_ACCOUNT_SID"),
        twilio_auth_token=_req("TWILIO_AUTH_TOKEN"),
        twilio_from=_req("TWILIO_FROM"),
        owner_phone=_req("FIGARO_OWNER_PHONE"),
        trigger_token=_req("FIGARO_TRIGGER_TOKEN"),
        public_base_url=_req("FIGARO_PUBLIC_BASE_URL").rstrip("/"),
        code_ttl_seconds=int(os.environ.get("FIGARO_CODE_TTL_SECONDS", "600")),
        state_file=os.environ.get("FIGARO_STATE_FILE", "figaro_state.json"),
        locations=locations,
        default_coffee_query=os.environ.get("FIGARO_DEFAULT_COFFEE", "matcha latte"),
    )
