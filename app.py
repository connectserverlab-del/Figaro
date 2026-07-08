"""Figaro WSGI app — the concierge approval loop.

Endpoints
  GET  /health   liveness check
  POST /request  trigger a request (from the PWA button or a Siri Shortcut).
                 Requires header  X-Figaro-Token: <FIGARO_TRIGGER_TOKEN>.
                 Body (JSON): {"intent": "matcha"|"coffee"|"ride",
                               "to": "home"|"work"|null,
                               "from": {"lat":.., "lng":..}|null,
                               "query": "matcha latte"|null}
                 Texts you a summary + a 4-digit code.
  POST /sms      Twilio inbound webhook. When you reply the code from your
                 phone, Figaro texts back (TwiML) a one-tap deep link.

Figaro never places the order — it hands you a pre-filled link; you tap once.
"""

from __future__ import annotations

import hmac
import json
import logging
import urllib.parse

from config import ConfigError, Settings, load_settings
from deeplinks import doordash_search, uber_ride
from sms import send_sms, validate_signature
from store import PendingStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
LOGGER = logging.getLogger("figaro.app")

try:
    SETTINGS: Settings | None = load_settings()
except ConfigError as exc:  # allow import for tests/health even if unconfigured
    LOGGER.warning("Figaro not fully configured: %s", exc)
    SETTINGS = None

STORE = PendingStore(
    path=SETTINGS.state_file if SETTINGS else "figaro_state.json",
    ttl_seconds=SETTINGS.code_ttl_seconds if SETTINGS else 600,
)
STORE.load()


def _resolve(settings: Settings, key, fallback_current):
    """Resolve a saved location key ("home"/"work") or a {lat,lng} dict."""
    if isinstance(key, str) and key in settings.locations:
        loc = settings.locations[key]
        return loc.lat, loc.lng, loc.label
    if isinstance(key, dict) and "lat" in key and "lng" in key:
        return float(key["lat"]), float(key["lng"]), key.get("label", "there")
    return fallback_current


def build_order(settings: Settings, payload: dict):
    """Turn a request payload into (summary, deeplink, total_estimate)."""
    intent = (payload.get("intent") or "").lower()
    current = payload.get("from")  # {lat,lng} from Siri/PWA GPS, may be None

    if intent in ("matcha", "coffee", "food"):
        query = payload.get("query") or (
            "matcha latte" if intent == "matcha" else settings.default_coffee_query
        )
        drop = _resolve(settings, payload.get("to") or "home", None)
        lat, lng = (drop[0], drop[1]) if drop else (None, None)
        where = drop[2] if drop else "your saved address"
        link = doordash_search(query, lat, lng)
        summary = f"☕ {query.title()} → deliver to {where}"
        return summary, link, "final total shown in the app"

    if intent in ("ride", "ride_home", "ride_work"):
        cur = None
        if isinstance(current, dict) and "lat" in current:
            cur = (float(current["lat"]), float(current["lng"]), "your location")
        to_key = payload.get("to") or ("work" if intent == "ride_work" else "home")
        drop = _resolve(settings, to_key, None)
        if not cur or not drop:
            raise ValueError("ride needs a current location ('from') and a known destination")
        link = uber_ride(cur[0], cur[1], drop[0], drop[1], drop[2])
        summary = f"\U0001f699 Ride from {cur[2]} → {drop[2]}"
        return summary, link, "fare shown in the app"

    raise ValueError(f"unknown intent: {intent!r}")


def _json(start_response, status, obj):
    body = json.dumps(obj).encode("utf-8")
    start_response(status, [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
    return [body]


def _twiml(start_response, message: str):
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{message}</Message></Response>"
    ).encode("utf-8")
    start_response("200 OK", [("Content-Type", "text/xml"), ("Content-Length", str(len(xml)))])
    return [xml]


def _read_body(environ) -> bytes:
    try:
        size = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        size = 0
    return environ["wsgi.input"].read(size) if size else b""


def application(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/")

    if path == "/health":
        return _json(start_response, "200 OK", {"ok": True, "configured": SETTINGS is not None})

    if SETTINGS is None:
        return _json(start_response, "503 Service Unavailable", {"error": "not configured"})

    # ---- Trigger a request ----
    if path == "/request" and method == "POST":
        token = environ.get("HTTP_X_FIGARO_TOKEN", "")
        if not hmac.compare_digest(token, SETTINGS.trigger_token):
            return _json(start_response, "401 Unauthorized", {"error": "bad token"})
        try:
            payload = json.loads(_read_body(environ) or b"{}")
            summary, deeplink, total = build_order(SETTINGS, payload)
        except (ValueError, json.JSONDecodeError) as exc:
            return _json(start_response, "400 Bad Request", {"error": str(exc)})

        order = STORE.create(
            intent=payload.get("intent", ""), summary=summary, deeplink=deeplink, total_estimate=total
        )
        text = f"{summary}\nTotal: {total}\n\nReply {order.code} to get your one-tap order link. (expires in {SETTINGS.code_ttl_seconds // 60}m)"
        sent = send_sms(
            account_sid=SETTINGS.twilio_account_sid,
            auth_token=SETTINGS.twilio_auth_token,
            from_=SETTINGS.twilio_from,
            to=SETTINGS.owner_phone,
            body=text,
        )
        return _json(start_response, "202 Accepted", {"ok": sent, "sent": sent})

    # ---- Inbound SMS (Twilio webhook): the code reply ----
    if path == "/sms" and method == "POST":
        raw = _read_body(environ)
        params = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8")).items()}
        signature = environ.get("HTTP_X_TWILIO_SIGNATURE", "")
        if not validate_signature(
            auth_token=SETTINGS.twilio_auth_token,
            url=f"{SETTINGS.public_base_url}/sms",
            params=params,
            signature=signature,
        ):
            return _json(start_response, "403 Forbidden", {"error": "bad signature"})

        if not hmac.compare_digest(params.get("From", ""), SETTINGS.owner_phone):
            return _twiml(start_response, "Sorry, this line only takes requests from its owner.")

        order = STORE.redeem((params.get("Body") or "").strip())
        if order is None:
            return _twiml(start_response, "That code is invalid or expired. Send a new request.")
        LOGGER.info("Confirmed %s via code; handing off deep link.", order.intent)
        return _twiml(start_response, f"Tap to place your order:\n{order.deeplink}")

    return _json(start_response, "404 Not Found", {"error": "not found"})
