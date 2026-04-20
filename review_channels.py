#!/usr/bin/env python3
"""
Slack Channel Review Script
Reads channel_audit.json and displays results.

Usage:
    python review_channels.py                 # show inactive + unread channels
    python review_channels.py --all           # also show active channels
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone
from typing import Optional


AUDIT_FILE = "channel_audit.json"


def format_ts(ts: Optional[float]) -> str:
    if ts is None:
        return "never"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def print_section(title: str, channels: list[dict], col2_key: str, col2_label: str):
    print("=" * 65)
    print(f"{title} ({len(channels)})")
    print("=" * 65)
    if not channels:
        print("  None.")
        return
    print(f"  {'Channel':<38} {col2_label:<14} {'Type'}")
    print("  " + "-" * 58)
    for ch in channels:
        privacy = "prv" if ch["is_private"] else "pub"
        col2 = format_ts(ch.get(col2_key))
        print(f"  #{ch['name']:<37} {col2:<14} {privacy}")


def main():
    parser = argparse.ArgumentParser(description="Review Slack channel audit results.")
    parser.add_argument("--all", action="store_true", help="Also show active channels")
    args = parser.parse_args()

    if not os.path.exists(AUDIT_FILE):
        print(f"Error: {AUDIT_FILE} not found. Run list_channels.py first.")
        sys.exit(1)

    with open(AUDIT_FILE) as f:
        data = json.load(f)

    inactive = data.get("inactive", [])
    unread = data.get("unread", [])
    active = data.get("active", [])
    skipped = data.get("skipped", [])

    print(f"Audit from: {data.get('generated_at', 'unknown')}")
    print(f"Total: {len(inactive)} inactive, {len(unread)} unread, {len(active)} active, {len(skipped)} skipped\n")

    print_section("INACTIVE — no activity in 6+ months", inactive, "last_message", "Last Activity")
    print()
    print_section("CHANNELS WITH UNREADS", unread, "last_read", "Last Read")

    if args.all:
        print()
        print_section("ACTIVE channels", active, "last_message", "Last Message")


if __name__ == "__main__":
    main()
