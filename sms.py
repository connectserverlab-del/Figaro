"""Twilio SMS: send messages and validate inbound webhook signatures.

Stdlib only — Twilio's REST API is a simple authenticated POST, and signature
validation is HMAC-SHA1, so no SDK is required.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import urllib.error
import urllib.parse
import urllib.request

LOGGER = logging.getLogger("figaro.sms")


def send_sms(*, account_sid: str, auth_token: str, from_: str, to: str, body: str) -> bool:
    """Send an SMS via Twilio. Returns True on success (2xx)."""
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
    data = urllib.parse.urlencode({"From": from_, "To": to, "Body": body}).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    token = base64.b64encode(f"{account_sid}:{auth_token}".encode()).decode()
    request.add_header("Authorization", f"Basic {token}")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError as exc:
        LOGGER.error("Twilio send failed: HTTP %s %s", exc.code, exc.read()[:300])
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        LOGGER.error("Twilio send error: %s", exc)
    return False


def validate_signature(*, auth_token: str, url: str, params: dict[str, str], signature: str) -> bool:
    """Verify Twilio's X-Twilio-Signature for an inbound webhook POST.

    Twilio signs: the full URL + each POST param appended in alphabetical order
    by key (key immediately followed by value), HMAC-SHA1 with the auth token,
    base64-encoded. Constant-time compared.
    """
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    digest = hmac.new(auth_token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(expected, signature or "")
