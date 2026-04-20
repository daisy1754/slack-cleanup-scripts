#!/usr/bin/env python3
"""
Slack Channel Audit Script
Lists channels you're in, grouped by:
  - Inactive for 6+ months (no messages)
  - Has unread messages
"""

import os
import sys
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
import urllib.request
import urllib.parse
import urllib.error

TOKEN = os.environ.get("SLACK_USER_TOKEN", "")

def validate_token():
    if not TOKEN:
        print("Error: SLACK_USER_TOKEN is not set.")
        sys.exit(1)
    if not TOKEN.startswith("xoxp-"):
        print(f"Error: Token should start with 'xoxp-', got: {TOKEN[:10]}...")
        print("Make sure you copied the 'User OAuth Token', not the Bot Token.")
        sys.exit(1)
    try:
        data = slack_get("auth.test", {})
        print(f"Authenticated as: {data.get('user')} (workspace: {data.get('team')})\n")
    except RuntimeError as e:
        print(f"Token validation failed: {e}")
        print("The token may have been revoked. Re-install the app at https://api.slack.com/apps to get a fresh token.")
        sys.exit(1)

def slack_get(method: str, params: dict) -> dict:
    url = f"https://slack.com/api/{method}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                headers = resp.headers
                data = json.loads(resp.read())
            if not data.get("ok"):
                error = data.get("error")
                if error in ("missing_scope", "not_authed", "invalid_auth"):
                    needed = headers.get("x-accepted-oauth-scopes", "unknown")
                    print(f"\nMissing Slack scope for '{method}'.")
                    print(f"Add this User Token Scope to your app: {needed}")
                    print("Then reinstall at https://api.slack.com/apps")
                    sys.exit(1)
                if error == "ratelimited":
                    retry_after = int(headers.get("Retry-After", 30))
                    print(f"\nRate limited, waiting {retry_after}s...", flush=True)
                    time.sleep(retry_after)
                    continue
                raise RuntimeError(f"Slack API error ({method}): {error}")
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                retry_after = int(e.headers.get("Retry-After", 10))
                print(f"\nRate limited, waiting {retry_after}s...", flush=True)
                time.sleep(retry_after)
            else:
                raise
        except (urllib.error.URLError, TimeoutError) as e:
            wait = 10 * (attempt + 1)
            print(f"\nNetwork error ({e}), retrying in {wait}s...", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"Slack API error ({method}): too many retries")


def get_all_channels() -> list[dict]:
    """Fetch all channels the user is a member of, with unread counts included."""
    channels = []
    cursor = ""
    while True:
        params = {
            "types": "public_channel,private_channel",
            "exclude_archived": "true",
            "limit": 200,
        }
        if cursor:
            params["cursor"] = cursor
        data = slack_get("conversations.list", params)
        for ch in data.get("channels", []):
            if ch.get("is_member"):
                channels.append(ch)
        cursor = data.get("response_metadata", {}).get("next_cursor", "")
        if not cursor:
            break
        time.sleep(0.5)
    return channels


def get_last_message_ts(channel_id: str) -> Optional[float]:
    """Return the timestamp of the most recent message in a channel, or None."""
    try:
        data = slack_get("conversations.history", {
            "channel": channel_id,
            "limit": 1,
        })
        messages = data.get("messages", [])
        if messages:
            return float(messages[0]["ts"])
        return None
    except RuntimeError:
        return None


def format_ts(ts: Optional[float]) -> str:
    if ts is None:
        return "never"
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d")


def main():
    validate_token()
    print("Fetching your channels...", flush=True)
    channels = get_all_channels()
    print(f"Found {len(channels)} channels you're a member of.\n")

    six_months_ago = datetime.now(tz=timezone.utc) - timedelta(days=180)
    six_months_ago_ts = six_months_ago.timestamp()

    inactive = []   # no activity in 6+ months
    unread = []     # has unread messages
    active = []     # recently active, no unreads

    # Resume from saved progress if available
    progress_file = "channel_audit.json"
    done_ids = set()
    if os.path.exists(progress_file):
        with open(progress_file) as f:
            saved = json.load(f)
        for bucket in ("inactive", "unread", "active"):
            for ch in saved.get(bucket, []):
                done_ids.add(ch["id"])
                if bucket == "inactive":
                    inactive.append(ch)
                elif bucket == "unread":
                    unread.append(ch)
                else:
                    active.append(ch)
        if done_ids:
            print(f"Resuming from saved progress ({len(done_ids)} channels already done).\n")

    def save_progress():
        with open(progress_file, "w") as f:
            json.dump({
                "generated_at": datetime.now(tz=timezone.utc).isoformat(),
                "inactive": inactive,
                "unread": unread,
                "active": active,
            }, f, indent=2)

    for i, ch in enumerate(channels, 1):
        ch_id = ch["id"]
        if ch_id in done_ids:
            continue
        name = ch.get("name", ch_id)
        print(f"[{i}/{len(channels)}] Checking #{name}...", end="\r", flush=True)

        last_ts = get_last_message_ts(ch_id)
        unreads = ch.get("unread_count", 0)
        time.sleep(0.2)

        ch_info = {
            "id": ch_id,
            "name": name,
            "last_message": last_ts,
            "unread_count": unreads,
            "is_private": ch.get("is_private", False),
        }

        if last_ts is None or last_ts < six_months_ago_ts:
            inactive.append(ch_info)
        elif unreads > 0:
            unread.append(ch_info)
        else:
            active.append(ch_info)

        if i % 50 == 0:
            save_progress()

    print(" " * 60)  # clear the progress line

    # Sort results
    inactive.sort(key=lambda x: x["last_message"] or 0)
    unread.sort(key=lambda x: x["unread_count"], reverse=True)

    # --- Output ---
    print("=" * 60)
    print(f"INACTIVE CHANNELS (no activity in 6+ months): {len(inactive)}")
    print("=" * 60)
    if inactive:
        print(f"{'Channel':<35} {'Last Activity':<15} {'Type'}")
        print("-" * 60)
        for ch in inactive:
            privacy = "private" if ch["is_private"] else "public"
            last = format_ts(ch["last_message"])
            print(f"#{ch['name']:<34} {last:<15} {privacy}")
    else:
        print("None.")

    print()
    print("=" * 60)
    print(f"CHANNELS WITH UNREAD MESSAGES: {len(unread)}")
    print("=" * 60)
    if unread:
        print(f"{'Channel':<35} {'Unread':>8}  {'Type'}")
        print("-" * 60)
        for ch in unread:
            privacy = "private" if ch["is_private"] else "public"
            print(f"#{ch['name']:<34} {ch['unread_count']:>8}  {privacy}")
    else:
        print("None.")

    print()
    print(f"Active channels (no action needed): {len(active)}")

    # Save full results to JSON for later use (e.g., bulk-leave script)
    output = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "inactive": inactive,
        "unread": unread,
        "active": active,
    }
    save_progress()
    print(f"\nFull results saved to channel_audit.json")


if __name__ == "__main__":
    main()
