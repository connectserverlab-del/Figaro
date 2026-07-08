# Figaro

**Your personal concierge.** Trigger a request → Figaro texts you an order
summary + a code → you reply the code → it texts back a **one-tap deep link**
that opens Uber / Lyft / DoorDash / Uber Eats pre-filled. You tap once to place it.

Figaro is a support tool for one person (you). It's **webhook-first**, so a Siri
Shortcut can trigger it exactly like the app button — no rework.

## Honest scope (read this)

Figaro **does not place orders itself.** There's no public API to book a personal
Uber/Lyft ride or order from an arbitrary shop, so Figaro hands you a **pre-filled
deep link** and you confirm with one tap. Rides get full pickup+destination
prefill; food opens a store/search scoped to your item + location (you pick the
exact order in-app). Final price is always shown in the app before you commit.

## Flow

```
Trigger (PWA button, or "Hey Siri, order my matcha")
   → POST /request  → Figaro texts you: summary + total note + a 4-digit code
   → you reply the code (SMS)  → Figaro texts back a one-tap deep link
   → you tap  → the app opens pre-filled  → you place it
```

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness. |
| POST | `/request` | Trigger a request. Header `X-Figaro-Token: <FIGARO_TRIGGER_TOKEN>`. JSON body (below). |
| POST | `/sms` | Twilio inbound webhook — your code reply comes here. |

`/request` body:

```json
{ "intent": "matcha", "to": "home", "from": {"lat": 40.0, "lng": -75.0}, "query": "matcha latte" }
```

- `intent`: `matcha` / `coffee` / `ride`.
- `to`: a saved-location key (`home`/`work`) or a `{lat,lng}` object — delivery point (food) or destination (ride).
- `from`: your current `{lat,lng}` (from Siri/PWA GPS) — required for rides (the pickup).
- `query`: optional override of the coffee item.

## Security model

- `/request` requires the secret `X-Figaro-Token` (constant-time compared) — only you/Siri can make it text you.
- `/sms` verifies Twilio's `X-Twilio-Signature` **and** that the sender is your `FIGARO_OWNER_PHONE` — only your phone's replies book anything.
- Confirmation codes are **single-use** and **expire** (`FIGARO_CODE_TTL_SECONDS`).
- No secrets in the repo — everything is env (`figaro.env`, git-ignored).

## Setup (on the VPS)

1. **Twilio:** create an account, buy an SMS number, note the Account SID + Auth
   Token. US texting needs a quick **A2P 10DLC** registration.
2. **Config:** `cp figaro.env.example figaro.env` and fill it in.
3. **TLS:** Twilio needs a public HTTPS webhook. Front Figaro with nginx/Caddy
   for TLS and set `FIGARO_PUBLIC_BASE_URL` to the `https://` address.
4. **Run as a service:**
   ```bash
   sudo cp figaro.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now figaro
   ```
5. **Point Twilio** at `https://<your-host>/sms` (Messaging → *A message comes in* → Webhook, POST).

Or run locally for testing: `python3 server.py` (listens on `127.0.0.1:8078`).

## Siri Shortcut (the "Hey Siri" trigger)

Create a Shortcut:
1. **Get Current Location** →
2. **Get Contents of URL**: `POST https://<your-host>/request`, header
   `X-Figaro-Token: <your token>`, request body (JSON):
   `{"intent":"matcha","to":"home","from":{"lat":<Latitude>,"lng":<Longitude>}}`
   (insert the location's Latitude/Longitude variables).
3. Name it "Order my matcha" → say *"Hey Siri, order my matcha."*

The confirmation text arrives; reply the code; tap the link. Same pattern for a
"ride home" shortcut with `"intent":"ride","to":"home"`.

## Files

`app.py` (WSGI routes), `config.py` (env), `deeplinks.py` (Uber/Lyft/DoorDash/Uber
Eats links), `sms.py` (Twilio send + signature validation), `store.py`
(single-use code store), `server.py` (stdlib runner), `figaro.service` (systemd).
Stdlib only — Python 3.8+.
