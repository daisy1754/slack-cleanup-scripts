#!/usr/bin/env python3
"""
Slack Channel Audit Script
Lists channels you're in, grouped by:
  - Inactive for 6+ months (no real messages)
  - Has unread messages
  - Active
  - Skipped (SKIP_CHANNELS / SKIP_PREFIXES)

Usage:
    SLACK_USER_TOKEN=xoxp-... python list_channels.py
"""

import os
import sys
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from slack_sdk.http_retry.builtin_handlers import RateLimitErrorRetryHandler, ConnectionErrorRetryHandler

TOKEN = os.environ.get("SLACK_USER_TOKEN", "")

# Channels to always skip by exact name
SKIP_CHANNELS = {
    "general",
    "kudos",
    "random",
    "learning",
    "dev-discussion",
    "people",
    "ring-ring",
    "poc-analytics-discussion",
}

# Channels to always skip by prefix
SKIP_PREFIXES = (
    "risk-",
    "social-",
    "alerts-",
    "alert-",
    "product-",
    "inc-",
    "incident-",
    "changelog-",
)

SKIP_SUBTYPES = {
    "channel_join", "channel_leave", "channel_topic", "channel_purpose",
    "channel_name", "channel_archive", "channel_unarchive", "bot_add", "bot_remove",
}


def should_skip(name: str) -> bool:
    return name in SKIP_CHANNELS or any(name.startswith(p) for p in SKIP_PREFIXES)


def get_all_channels(client: WebClient) -> list[dict]:
    """Fetch all channels the user is a member of."""
    channels = []
    cursor = None
    while True:
        resp = client.conversations_list(
            types="public_channel,private_channel",
            exclude_archived=True,
            limit=200,
            cursor=cursor,
        )
        for ch in resp["channels"]:
            if ch.get("is_member"):
                channels.append(ch)
        cursor = resp.get("response_metadata", {}).get("next_cursor")
        if not cursor:
            break
    return channels


def get_last_message_ts(client: WebClient, channel_id: str) -> Optional[float]:
    """Return timestamp of the most recent real message, skipping system events."""
    try:
        cursor = None
        while True:
            resp = client.conversations_history(channel=channel_id, limit=20, cursor=cursor)
            for msg in resp["messages"]:
                if msg.get("subtype") not in SKIP_SUBTYPES:
                    return float(msg["ts"])
            cursor = resp.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                return None
    except SlackApiError:
        return None


def get_last_read_ts(client: WebClient, channel_id: str) -> Optional[float]:
    """Return the timestamp of when the user last read the channel."""
    try:
        resp = client.conversations_info(channel=channel_id)
        ts = resp["channel"].get("last_read")
        return float(ts) if ts else None
    except SlackApiError:
        return None


def format_ts(ts: Optional[float]) -> str:
    if ts is None:
        return "never"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def main():
    if not TOKEN:
        print("Error: SLACK_USER_TOKEN is not set.")
        print("Usage: SLACK_USER_TOKEN=xoxp-... python list_channels.py")
        sys.exit(1)

    client = WebClient(token=TOKEN)
    client.retry_handlers = [
        RateLimitErrorRetryHandler(max_retry_count=10),
        ConnectionErrorRetryHandler(max_retry_count=5),
    ]

    try:
        auth = client.auth_test()
        print(f"Authenticated as: {auth['user']} (workspace: {auth['team']})\n")
    except SlackApiError as e:
        print(f"Auth failed: {e.response['error']}")
        sys.exit(1)

    print("Fetching your channels...", flush=True)
    channels = get_all_channels(client)
    print(f"Found {len(channels)} channels you're a member of.\n")

    six_months_ago_ts = (datetime.now(tz=timezone.utc) - timedelta(days=180)).timestamp()

    inactive = []
    unread = []
    active = []
    skipped = []

    # Resume from saved progress if available
    progress_file = "channel_audit.json"
    done_ids = set()
    if os.path.exists(progress_file):
        with open(progress_file) as f:
            saved = json.load(f)
        for bucket in ("inactive", "unread", "active", "skipped"):
            for ch in saved.get(bucket, []):
                done_ids.add(ch["id"])
                {"inactive": inactive, "unread": unread, "active": active, "skipped": skipped}[bucket].append(ch)
        if done_ids:
            print(f"Resuming from saved progress ({len(done_ids)} channels already done).\n")

    def save_progress():
        with open(progress_file, "w") as f:
            json.dump({
                "generated_at": datetime.now(tz=timezone.utc).isoformat(),
                "inactive": inactive,
                "unread": unread,
                "active": active,
                "skipped": skipped,
            }, f, indent=2)

    for i, ch in enumerate(channels, 1):
        ch_id = ch["id"]
        if ch_id in done_ids:
            continue
        name = ch.get("name", ch_id)

        if should_skip(name):
            print(f"[{i}/{len(channels)}] #{name} — skipped")
            skipped.append({"id": ch_id, "name": name, "is_private": ch.get("is_private", False)})
            continue

        print(f"[{i}/{len(channels)}] Checking #{name}...", end="\r", flush=True)

        last_ts = get_last_message_ts(client, ch_id)
        last_read = get_last_read_ts(client, ch_id)
        has_unread = last_ts is not None and last_read is not None and last_ts > last_read

        ch_info = {
            "id": ch_id,
            "name": name,
            "last_message": last_ts,
            "last_read": last_read,
            "has_unread": has_unread,
            "is_private": ch.get("is_private", False),
        }

        if last_ts is None or last_ts < six_months_ago_ts:
            inactive.append(ch_info)
        elif has_unread:
            unread.append(ch_info)
        else:
            active.append(ch_info)

        if i % 50 == 0:
            save_progress()

    print(" " * 60)

    inactive.sort(key=lambda x: x["last_message"] or 0)
    unread.sort(key=lambda x: x["last_message"] or 0, reverse=True)

    print("=" * 60)
    print(f"INACTIVE CHANNELS (no activity in 6+ months): {len(inactive)}")
    print("=" * 60)
    if inactive:
        print(f"{'Channel':<35} {'Last Activity':<15} {'Type'}")
        print("-" * 60)
        for ch in inactive:
            privacy = "private" if ch["is_private"] else "public"
            print(f"#{ch['name']:<34} {format_ts(ch['last_message']):<15} {privacy}")
    else:
        print("None.")

    print()
    print("=" * 60)
    print(f"CHANNELS WITH UNREAD MESSAGES: {len(unread)}")
    print("=" * 60)
    if unread:
        print(f"{'Channel':<35} {'Last Read':<15} {'Type'}")
        print("-" * 60)
        for ch in unread:
            privacy = "private" if ch["is_private"] else "public"
            print(f"#{ch['name']:<34} {format_ts(ch.get('last_read')):<15} {privacy}")
    else:
        print("None.")

    print()
    print(f"Active channels (no action needed): {len(active)}")
    print(f"Skipped (SKIP_CHANNELS/PREFIXES):   {len(skipped)}")

    save_progress()
    print(f"\nFull results saved to {progress_file}")


if __name__ == "__main__":
    main()
