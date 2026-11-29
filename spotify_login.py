"""Logare unică în Spotify, ca botul să poată citi piesele din playlisturi.

Spotify dă lista de piese a unui playlist doar cu autentificarea unui utilizator. Rulează:

    .venv\\Scripts\\python spotify_login.py

deschide linkul afișat, apasă „Agree”, iar scriptul salvează în spotify_token.json un
„refresh token” pe care botul îl folosește (și îl reînnoiește) singur de acum încolo.
"""

import json
import secrets
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

import config

REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPES = "playlist-read-private playlist-read-collaborative"
TOKEN_FILE = config.DATA_DIR / "spotify_token.json"


def main() -> None:
    if not (config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET):
        sys.exit("Lipsesc SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET în .env")

    state = secrets.token_urlsafe(16)
    auth_url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": config.SPOTIFY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "state": state,
    })
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not self.path.startswith("/callback"):
                self.send_response(404)
                self.end_headers()
                return
            ok = query.get("state", [""])[0] == state and "code" in query
            result["code"] = query["code"][0] if ok else None
            result["error"] = query.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "✅ Gata! Poți închide pagina și te poți întoarce la bot." if ok else "❌ Logarea a eșuat."
            self.wfile.write(f"<h2 style='font-family:sans-serif'>{msg}</h2>".encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 8888), Handler)
    print("Deschide linkul ăsta și apasă „Agree”:\n\n" + auth_url + "\n", flush=True)
    webbrowser.open(auth_url)
    while "code" not in result:
        server.handle_request()
    server.server_close()

    if not result["code"]:
        sys.exit(f"Logarea a eșuat: {result.get('error') or 'răspuns invalid'}")

    r = requests.post("https://accounts.spotify.com/api/token", data={
        "grant_type": "authorization_code", "code": result["code"], "redirect_uri": REDIRECT_URI,
    }, auth=(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET), timeout=25)
    r.raise_for_status()
    data = r.json()
    TOKEN_FILE.write_text(json.dumps({"refresh_token": data["refresh_token"]}), encoding="utf-8")
    print("✅ Logare reușită. Token salvat în", TOKEN_FILE.name, flush=True)


if __name__ == "__main__":
    main()
