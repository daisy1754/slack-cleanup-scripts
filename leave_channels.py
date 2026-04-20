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
import argparse

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from slack_sdk.http_retry.builtin_handlers import RateLimitErrorRetryHandler, ConnectionErrorRetryHandler

AUDIT_FILE = "channel_audit.json"
TOKEN = os.environ.get("SLACK_USER_TOKEN", "")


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

    client = WebClient(token=TOKEN)
    client.retry_handlers = [
        RateLimitErrorRetryHandler(max_retry_count=10),
        ConnectionErrorRetryHandler(max_retry_count=5),
    ]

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
            info = client.conversations_info(channel=ch_id)
            is_archived = info["channel"].get("is_archived", False)
        except SlackApiError as e:
            print(f"{prefix} — ERROR checking status: {e.response['error']}")
            skipped_error.append(name)
            continue

        if is_archived:
            print(f"{prefix} — already archived, skipping")
            skipped_archived.append(name)
        elif args.dry_run:
            print(f"{prefix} — would leave")
            left.append(name)
        else:
            try:
                client.conversations_leave(channel=ch_id)
                print(f"{prefix} — LEFT")
                left.append(name)
            except SlackApiError as e:
                error = e.response["error"]
                if error == "cant_leave_general":
                    print(f"{prefix} — skipped (#general cannot be left)")
                else:
                    print(f"{prefix} — ERROR: {error}")
                skipped_error.append(name)

    print()
    print("=" * 50)
    action = "Would leave" if args.dry_run else "Left"
    print(f"{action}:           {len(left)}")
    print(f"Already archived: {len(skipped_archived)}")
    print(f"Errors:           {len(skipped_error)}")


if __name__ == "__main__":
    main()
