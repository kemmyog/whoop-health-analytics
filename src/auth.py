"""
One-time OAuth setup script for the WHOOP API.

What this does:
1. Opens the WHOOP authorization page in your browser.
2. You log in and approve access.
3. WHOOP redirects back to a tiny local server this script spins up.
4. The script grabs the authorization code from that redirect and
   exchanges it for an access token + refresh token.
5. Tokens are saved to tokens.json (gitignored — never commit this file).

Run this once to get your first tokens. After that, your pipeline
script should use the refresh token to get new access tokens without
you having to log in again.
"""

import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser

import requests
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["WHOOP_CLIENT_ID"]
CLIENT_SECRET = os.environ["WHOOP_CLIENT_SECRET"]
REDIRECT_URI = os.environ["WHOOP_REDIRECT_URI"]

AUTH_URL = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"

# 'offline' is required to receive a refresh token.
SCOPES = "offline read:recovery read:cycles read:sleep read:workout read:profile"

# Simple in-memory holder so the HTTP handler can hand the code back
# to the main thread.
_result = {}


class _RedirectHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        if "code" in params:
            _result["code"] = params["code"][0]
            _result["state"] = params.get("state", [None])[0]
            body = b"<h2>Authorized. You can close this tab and return to your terminal.</h2>"
        elif "error" in params:
            _result["error"] = params["error"][0]
            body = b"<h2>Authorization failed. Check your terminal for details.</h2>"
        else:
            # Some other request hit this port (e.g. the browser fetching a
            # favicon). Ignore it and keep waiting for the real redirect.
            self.send_response(204)
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body)

    # Silence default request logging.
    def log_message(self, format, *args):
        pass


def get_authorization_code() -> str:
    parsed_redirect = urllib.parse.urlparse(REDIRECT_URI)
    host = parsed_redirect.hostname or "127.0.0.1"
    port = parsed_redirect.port or 8080

    if host == "localhost":
        print(
            "WARNING: your redirect URI uses 'localhost', which can resolve to a "
            "different address than this script binds to and cause a silent hang. "
            "Use 127.0.0.1 instead, in both the Whoop dashboard and your .env file."
        )

    state = secrets.token_urlsafe(16)
    query = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "scope": SCOPES,
            "state": state,
        }
    )
    full_auth_url = f"{AUTH_URL}?{query}"

    class _ReusableServer(http.server.HTTPServer):
        allow_reuse_address = True

    print(f"Starting local listener on {host}:{port} ...")
    try:
        server = _ReusableServer((host, port), _RedirectHandler)
    except OSError as e:
        raise RuntimeError(
            f"Could not start local server on {host}:{port} ({e}). "
            "Is something else already using that port? Try changing the port "
            "number in both your .env and the Whoop dashboard."
        )

    server.timeout = 2  # seconds per poll, so we can keep checking _result

    def _serve_until_done(deadline):
        while time.time() < deadline and "code" not in _result and "error" not in _result:
            server.handle_request()

    deadline = time.time() + 300
    thread = threading.Thread(target=_serve_until_done, args=(deadline,))
    thread.start()

    print("Opening browser for WHOOP authorization...")
    print(f"If it doesn't open automatically, visit:\n{full_auth_url}\n")
    webbrowser.open(full_auth_url)

    print("Waiting for you to log in and approve access (up to 5 minutes)...")
    thread.join(timeout=310)
    server.server_close()

    if "code" not in _result and "error" not in _result:
        raise TimeoutError(
            "Timed out waiting for the authorization redirect to reach this script. "
            "This almost always means the redirect URI registered in the Whoop "
            "dashboard doesn't exactly match WHOOP_REDIRECT_URI in your .env file "
            "(including host, port, and trailing slash), or it's using 'localhost' "
            "instead of '127.0.0.1'."
        )
    if "error" in _result:
        raise RuntimeError(f"Authorization failed: {_result['error']}")
    if "code" not in _result:
        raise TimeoutError("Timed out waiting for authorization redirect.")
    if _result.get("state") != state:
        raise RuntimeError("State mismatch — possible CSRF, aborting.")

    print("Authorization code received.")
    return _result["code"]


def exchange_code_for_tokens(code: str) -> dict:
    response = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI,
        },
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def main():
    code = get_authorization_code()
    tokens = exchange_code_for_tokens(code)

    with open("tokens.json", "w") as f:
        json.dump(tokens, f, indent=2)

    print("\nSuccess. Tokens saved to tokens.json (this file is gitignored).")
    print("You can now run the data pull script.")


if __name__ == "__main__":
    main()
