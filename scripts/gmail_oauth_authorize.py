"""Autorisation locale Gmail API (OAuth 2.0) pour ``gmail.send``.

Créer dans Google Cloud un client OAuth « Desktop app », puis lancer :
``python scripts/gmail_oauth_authorize.py``. Le script ouvre le navigateur,
écoute uniquement localhost et imprime le refresh token à placer dans le .env
local. Il n'écrit aucun secret et ne contourne aucune vérification Google.
"""
from __future__ import annotations

import argparse
import http.server
import os
import secrets
import threading
import urllib.parse
import webbrowser

import requests

from app.gmail_api import SCOPE, TOKEN_URL


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--client-id", default=os.getenv("FRAMATEX_GMAIL_CLIENT_ID", ""))
    parser.add_argument("--client-secret", default=os.getenv("FRAMATEX_GMAIL_CLIENT_SECRET", ""))
    args = parser.parse_args()
    if not args.client_id or not args.client_secret:
        raise SystemExit("Client OAuth Desktop requis (--client-id/--client-secret ou variables locales).")
    state = secrets.token_urlsafe(24); received = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            values = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            received.update({key: values.get(key, [""])[0] for key in ("code", "state", "error")})
            self.send_response(200); self.end_headers(); self.wfile.write(b"Autorisation recue. Vous pouvez fermer cette fenetre.")
        def log_message(self, *_): pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True); thread.start()
    redirect = f"http://127.0.0.1:{server.server_port}/"
    query = urllib.parse.urlencode({"client_id": args.client_id, "redirect_uri": redirect,
        "response_type": "code", "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state})
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + query
    print("Ouverture de Google pour le compte autorisé…")
    webbrowser.open(url); thread.join(timeout=300); server.server_close()
    if received.get("state") != state or not received.get("code"):
        raise SystemExit("Autorisation refusée ou état OAuth invalide.")
    response = requests.post(TOKEN_URL, data={"client_id": args.client_id, "client_secret": args.client_secret,
        "code": received["code"], "redirect_uri": redirect, "grant_type": "authorization_code"}, timeout=20)
    response.raise_for_status(); token = response.json().get("refresh_token")
    if not token: raise SystemExit("Google n'a pas fourni de refresh token ; relancez avec consentement.")
    print("FRAMATEX_GMAIL_REFRESH_TOKEN=" + token)
    print("Ne copiez jamais cette valeur dans GitHub, un ticket ou un rapport.")


if __name__ == "__main__":
    main()
