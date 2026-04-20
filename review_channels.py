#!/usr/bin/env python3
"""
Slack Channel Review Script
Reads channel_audit.json and displays results.
Optionally re-fetches real unread counts via Slack API.

Usage:
    python review_channels.py                          # show inactive channels
    python review_channels.py --unreads                # re-fetch unread counts (needs token)
    python review_channels.py --unreads --save         # re-fetch and update channel_audit.json
"""

import os
import sys
import json
import time
import argparse
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone

AUDIT_FILE = "channel_audit.json"
TOKEN = os.environ.get("SLACK_USER_TOKEN", "")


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
                if error == "ratelimited":
                    wait = int(headers.get("Retry-After", 30))
                    print(f"\nRate limited, waiting {wait}s...", flush=True)
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"Slack API error ({method}): {error}")
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After", 10))
                print(f"\nRate limited, waiting {wait}s...", flush=True)
                time.sleep(wait)
            else:
                raise
        except (urllib.error.URLError, TimeoutError) as e:
            wait = 10 * (attempt + 1)
            print(f"\nNetwork error, retrying in {wait}s...", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"Slack API ({method}): too many retries")


def fetch_unread_counts(channels: list[dict]) -> list[dict]:
    """Re-fetch real unread counts via conversations.info."""
    if not TOKEN:
        print("Error: SLACK_USER_TOKEN not set. Run with: SLACK_USER_TOKEN=xoxp-... python review_channels.py --unreads")
        sys.exit(1)

    updated = []
    for i, ch in enumerate(channels, 1):
        print(f"[{i}/{len(channels)}] Fetching unreads for #{ch['name']}...", end="\r", flush=True)
        try:
            data = slack_get("conversations.info", {"channel": ch["id"]})
            ch = dict(ch)
            ch["unread_count"] = data["channel"].get("unread_count", 0)
        except RuntimeError:
            pass
        updated.append(ch)
        time.sleep(0.2)
    print(" " * 70, end="\r")
    return updated


def format_ts(ts: float | None) -> str:
    if ts is None:
        return "never"
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d")


def print_inactive(channels: list[dict]):
    print("=" * 65)
    print(f"INACTIVE CHANNELS — no activity in 6+ months ({len(channels)})")
    print("=" * 65)
    if not channels:
        print("None.")
        return
    sorted_ch = sorted(channels, key=lambda x: x["last_message"] or 0)
    print(f"  {'Channel':<38} {'Last Activity':<14} {'Type'}")
    print("  " + "-" * 60)
    for ch in sorted_ch:
        privacy = "prv" if ch["is_private"] else "pub"
        last = format_ts(ch["last_message"])
        print(f"  #{ch['name']:<37} {last:<14} {privacy}")


def print_unread(channels: list[dict]):
    with_unreads = [ch for ch in channels if ch.get("unread_count", 0) > 0]
    print()
    print("=" * 65)
    print(f"CHANNELS WITH UNREAD MESSAGES ({len(with_unreads)})")
    print("=" * 65)
    if not with_unreads:
        print("None.")
        return
    sorted_ch = sorted(with_unreads, key=lambda x: x["unread_count"], reverse=True)
    print(f"  {'Channel':<38} {'Unread':>8}  {'Type'}")
    print("  " + "-" * 60)
    for ch in sorted_ch:
        privacy = "prv" if ch["is_private"] else "pub"
        print(f"  #{ch['name']:<37} {ch['unread_count']:>8}  {privacy}")


def main():
    parser = argparse.ArgumentParser(description="Review Slack channel audit results.")
    parser.add_argument("--unreads", action="store_true", help="Re-fetch real unread counts from Slack API")
    parser.add_argument("--save", action="store_true", help="Save updated unread counts back to channel_audit.json")
    args = parser.parse_args()

    if not os.path.exists(AUDIT_FILE):
        print(f"Error: {AUDIT_FILE} not found. Run list_channels.py first.")
        sys.exit(1)

    with open(AUDIT_FILE) as f:
        data = json.load(f)

    generated_at = data.get("generated_at", "unknown")
    inactive = data.get("inactive", [])
    unread = data.get("unread", [])
    active = data.get("active", [])
    all_channels = inactive + unread + active

    print(f"Audit from: {generated_at}")
    print(f"Total channels: {len(all_channels)}\n")

    if args.unreads:
        print(f"Re-fetching unread counts for all {len(all_channels)} channels...\n")
        all_channels = fetch_unread_counts(all_channels)

        # Re-bucket by unread count
        unread = [ch for ch in all_channels if ch.get("unread_count", 0) > 0 and ch["id"] not in {c["id"] for c in inactive}]
        active = [ch for ch in all_channels if ch.get("unread_count", 0) == 0 and ch["id"] not in {c["id"] for c in inactive}]

        if args.save:
            with open(AUDIT_FILE, "w") as f:
                json.dump({"generated_at": generated_at, "inactive": inactive, "unread": unread, "active": active}, f, indent=2)
            print(f"Saved updated unread counts to {AUDIT_FILE}\n")

    print_inactive(inactive)
    print_unread(unread if not args.unreads else [ch for ch in all_channels if ch.get("unread_count", 0) > 0])
    print()
    print(f"Active / no unreads: {len(active)}")


if __name__ == "__main__":
    main()
