"""
Pulls raw data from the WHOOP API and saves it to the raw/ folder.

Run src/auth.py once first to generate tokens.json. This script will:
1. Load your saved tokens.
2. Refresh the access token automatically if it's expired (using the
   refresh token — you won't need to log in again).
3. Pull recovery, sleep, cycle, and workout data, following pagination
   until there's nothing left.
4. Save each collection as a raw JSON file in raw/, timestamped so you
   can see when each pull happened.

This is the "bronze layer" of the pipeline: raw, untouched API
responses. The next script (clean_data.py) will turn this into tidy
tables.
"""

import json
import os
import time
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["WHOOP_CLIENT_ID"]
CLIENT_SECRET = os.environ["WHOOP_CLIENT_SECRET"]

TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"
API_BASE = "https://api.prod.whoop.com/developer"

TOKENS_FILE = "tokens.json"
RAW_DIR = "raw"

COLLECTIONS = {
    "recovery": "/v2/recovery",
    "sleep": "/v2/activity/sleep",
    "cycle": "/v2/cycle",
    "workout": "/v2/activity/workout",
}


def make_session() -> requests.Session:
    """A session that automatically retries on flaky-network errors and
    transient server errors, with a short backoff between attempts."""
    session = requests.Session()
    retry = Retry(
        total=5,
        backoff_factor=1.5,  # waits ~1.5s, 3s, 4.5s, 6s, 7.5s between tries
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


SESSION = make_session()


def load_tokens() -> dict:
    if not os.path.exists(TOKENS_FILE):
        raise FileNotFoundError(
            f"{TOKENS_FILE} not found. Run src/auth.py first to authorize this app."
        )
    with open(TOKENS_FILE) as f:
        return json.load(f)


def save_tokens(tokens: dict) -> None:
    with open(TOKENS_FILE, "w") as f:
        json.dump(tokens, f, indent=2)


def refresh_access_token(tokens: dict) -> dict:
    """Get a new access token using the refresh token."""
    response = SESSION.post(
        TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
        },
        timeout=30,
    )
    response.raise_for_status()
    new_tokens = response.json()

    # WHOOP may not always return a new refresh_token — keep the old one
    # if a new one isn't included.
    if "refresh_token" not in new_tokens:
        new_tokens["refresh_token"] = tokens["refresh_token"]

    save_tokens(new_tokens)
    print("Access token refreshed.")
    return new_tokens


def get_valid_access_token() -> str:
    tokens = load_tokens()
    # Always refresh at the start of a run — simplest way to avoid dealing
    # with tracking expiry timestamps ourselves, and refresh tokens are
    # cheap to use.
    tokens = refresh_access_token(tokens)
    return tokens["access_token"]


def fetch_collection(name: str, path: str, access_token: str) -> list:
    """Pull every page of a collection endpoint."""
    headers = {"Authorization": f"Bearer {access_token}"}
    records = []
    next_token = None
    page = 1

    while True:
        params = {"limit": 25}
        if next_token:
            params["nextToken"] = next_token

        response = SESSION.get(
            f"{API_BASE}{path}", headers=headers, params=params, timeout=30
        )
        response.raise_for_status()
        data = response.json()

        page_records = data.get("records", [])
        records.extend(page_records)
        print(f"  {name}: page {page} -> {len(page_records)} records "
              f"(total so far: {len(records)})")

        next_token = data.get("next_token")
        if not next_token:
            break
        page += 1
        time.sleep(0.3)  # be polite to the API

    return records


def main():
    os.makedirs(RAW_DIR, exist_ok=True)
    access_token = get_valid_access_token()

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for name, path in COLLECTIONS.items():
        print(f"Pulling {name} ...")
        records = fetch_collection(name, path, access_token)

        out_path = os.path.join(RAW_DIR, f"{name}_{timestamp}.json")
        with open(out_path, "w") as f:
            json.dump(records, f, indent=2)

        print(f"  Saved {len(records)} {name} records to {out_path}\n")

    print("Done. Raw data is in the raw/ folder (gitignored).")


if __name__ == "__main__":
    main()
