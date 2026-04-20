#!/usr/bin/env python3
"""
Leave channels listed in a text file (one channel name per line).
Cross-references channel_audit.json for channel IDs.

Usage:
    SLACK_USER_TOKEN=xoxp-... python leave_from_list.py unread_project_channels.txt
    SLACK_USER_TOKEN=xoxp-... python leave_from_list.py unread_project_channels.txt --dry-run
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
    parser.add_argument("file", help="Text file with channel names to leave (one per line)")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be done without actually leaving")
    parser.add_argument("--limit", type=int, help="Only process the first N channels")
    args = parser.parse_args()

    if not TOKEN:
        print("Error: SLACK_USER_TOKEN not set.")
        print("Usage: SLACK_USER_TOKEN=xoxp-... python leave_from_list.py <file>")
        sys.exit(1)

    if not os.path.exists(args.file):
        print(f"Error: {args.file} not found.")
        sys.exit(1)

    if not os.path.exists(AUDIT_FILE):
        print(f"Error: {AUDIT_FILE} not found. Run list_channels.py first.")
        sys.exit(1)

    # Load channel names from text file
    with open(args.file) as f:
        names_to_leave = {line.strip().lstrip("#") for line in f if line.strip()}

    # Build name -> id map from audit JSON
    with open(AUDIT_FILE) as f:
        audit = json.load(f)

    all_channels = audit.get("inactive", []) + audit.get("unread", []) + audit.get("active", []) + audit.get("skipped", [])
    name_to_id = {ch["name"]: ch["id"] for ch in all_channels}
    name_to_private = {ch["name"]: ch["is_private"] for ch in all_channels}

    # Check for any names not found in audit
    not_found = names_to_leave - name_to_id.keys()
    if not_found:
        print(f"Warning: {len(not_found)} channel(s) not found in {AUDIT_FILE} (may need re-audit):")
        for name in sorted(not_found):
            print(f"  #{name}")
        print()

    to_leave = sorted(names_to_leave & name_to_id.keys())
    if args.limit:
        to_leave = to_leave[:args.limit]
    print(f"Channels to leave: {len(to_leave)}{f' (limited to {args.limit})' if args.limit else ''}")
    if args.dry_run:
        print("DRY RUN — no channels will be left.\n")
    else:
        print()

    client = WebClient(token=TOKEN)
    client.retry_handlers = [
        RateLimitErrorRetryHandler(max_retry_count=10),
        ConnectionErrorRetryHandler(max_retry_count=5),
    ]

    left = []
    skipped_archived = []
    skipped_error = []

    for i, name in enumerate(to_leave, 1):
        ch_id = name_to_id[name]
        privacy = "private" if name_to_private.get(name) else "public"
        prefix = f"[{i:>3}/{len(to_leave)}] #{name} ({privacy})"

        try:
            info = client.conversations_info(channel=ch_id)
            if info["channel"].get("is_archived"):
                print(f"{prefix} — already archived, skipping")
                skipped_archived.append(name)
                continue
        except SlackApiError as e:
            print(f"{prefix} — ERROR checking status: {e.response['error']}")
            skipped_error.append(name)
            continue

        if args.dry_run:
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
