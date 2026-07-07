"""Run Figaro with the stdlib WSGI server (no dependencies).

For production on the VPS, front it with nginx/Caddy for TLS and run this under
systemd (see figaro.service). Twilio requires a public HTTPS URL for the /sms
webhook, so terminate TLS at the reverse proxy and point FIGARO_PUBLIC_BASE_URL
at the https:// address.
"""

from __future__ import annotations

import os
from wsgiref.simple_server import make_server

from app import application

if __name__ == "__main__":
    host = os.environ.get("FIGARO_HOST", "127.0.0.1")
    port = int(os.environ.get("FIGARO_PORT", "8078"))
    print(f"Figaro listening on {host}:{port}")
    make_server(host, port, application).serve_forever()
