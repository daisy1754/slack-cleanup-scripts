#!/usr/bin/env python3
"""
Slack Channel Leave Script
Reads inactive channels from channel_audit.json,
checks if each is still active (not archived), and leaves it.

Usage:
    SLACK_USER_TOKEN=xoxp-... python leave_channels.py
    SLACK_USER_TOKEN=xoxp-... python leave_channels.py --dry-run
"""

import os
import sys
import json
import time
import argparse
import urllib.request
import urllib.parse
import urllib.error

AUDIT_FILE = "channel_audit.json"
TOKEN = os.environ.get("SLACK_USER_TOKEN", "")


def slack_api(method: str, params: dict, post: bool = False) -> dict:
    url = f"https://slack.com/api/{method}"
    headers = {"Authorization": f"Bearer {TOKEN}"}
    for attempt in range(8):
        try:
            if post:
                body = urllib.parse.urlencode(params).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                req = urllib.request.Request(url, data=body, headers=headers)
            else:
                req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp_headers = resp.headers
                data = json.loads(resp.read())
            if not data.get("ok"):
                error = data.get("error")
                if error == "ratelimited":
                    wait = int(resp_headers.get("Retry-After", 30))
                    print(f"  [rate limited] waiting {wait}s...", flush=True)
                    time.sleep(wait)
                    continue
                raise RuntimeError(error)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After", 10))
                print(f"  [rate limited] waiting {wait}s...", flush=True)
                time.sleep(wait)
            else:
                raise
        except (urllib.error.URLError, TimeoutError):
            wait = 10 * (attempt + 1)
            print(f"  [network error] retrying in {wait}s...", flush=True)
            time.sleep(wait)
    raise RuntimeError("too many retries")


def is_archived(channel_id: str) -> bool:
    data = slack_api("conversations.info", {"channel": channel_id})
    return data["channel"].get("is_archived", False)


def leave_channel(channel_id: str) -> None:
    slack_api("conversations.leave", {"channel": channel_id}, post=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print what would be done without actually leaving")
    args = parser.parse_args()

    if not TOKEN:
        print("Error: SLACK_USER_TOKEN not set.")
        print("Usage: SLACK_USER_TOKEN=xoxp-... python leave_channels.py")
        sys.exit(1)

    if not os.path.exists(AUDIT_FILE):
        print(f"Error: {AUDIT_FILE} not found. Run list_channels.py first.")
        sys.exit(1)

    with open(AUDIT_FILE) as f:
        data = json.load(f)

    inactive = data.get("inactive", [])
    print(f"Found {len(inactive)} inactive channels in audit.\n")

    if args.dry_run:
        print("DRY RUN — no channels will be left.\n")

    left = []
    skipped_archived = []
    skipped_error = []

    for i, ch in enumerate(inactive, 1):
        name = ch["name"]
        ch_id = ch["id"]
        privacy = "private" if ch["is_private"] else "public"
        prefix = f"[{i:>3}/{len(inactive)}] #{name} ({privacy})"

        try:
            archived = is_archived(ch_id)
        except RuntimeError as e:
            print(f"{prefix} — ERROR checking status: {e}")
            skipped_error.append(name)
            time.sleep(0.5)
            continue

        if archived:
            print(f"{prefix} — already archived, skipping")
            skipped_archived.append(name)
        elif args.dry_run:
            print(f"{prefix} — would leave")
            left.append(name)
        else:
            try:
                leave_channel(ch_id)
                print(f"{prefix} — LEFT")
                left.append(name)
            except RuntimeError as e:
                if "cant_leave_general" in str(e):
                    print(f"{prefix} — skipped (#general cannot be left)")
                    skipped_error.append(name)
                else:
                    print(f"{prefix} — ERROR leaving: {e}")
                    skipped_error.append(name)

        time.sleep(0.3)

    print()
    print("=" * 50)
    action = "Would leave" if args.dry_run else "Left"
    print(f"{action}:           {len(left)}")
    print(f"Already archived: {len(skipped_archived)}")
    print(f"Errors:           {len(skipped_error)}")


if __name__ == "__main__":
    main()
