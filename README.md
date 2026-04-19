# Slack Channel Cleanup

Scripts to audit and leave Slack channels you no longer use.

## Setup: Create a Slack User Token

You need a **user OAuth token** (`xoxp-...`) so the scripts act as you.

### Step 1 — Create a Slack App

1. Go to https://api.slack.com/apps
2. Click **Create New App**
3. Choose **From scratch**
4. Name it anything (e.g. `Channel Cleanup`)
5. Select your workspace
6. Click **Create App**

### Step 2 — Add User Token Scopes

1. In the left sidebar, click **OAuth & Permissions**
2. Scroll down to **User Token Scopes** (not Bot Token Scopes)
3. Click **Add an OAuth Scope** and add all of the following:

| Scope | Purpose |
|---|---|
| `conversations:read` | List all channels (public + private) |
| `channels:history` | Read last message in public channels |
| `groups:history` | Read last message in private channels |
| `channels:write` | Leave public channels |
| `groups:write` | Leave private channels |

### Step 3 — Install the App to Your Workspace

1. Scroll back to the top of **OAuth & Permissions**
2. Click **Install to Workspace**
3. Review the permissions and click **Allow**

> If your workspace requires admin approval for app installs, you'll need to request it from your Slack admin.

### Step 4 — Copy Your Token

After installation, the page shows a **User OAuth Token** starting with `xoxp-`.

Copy it — you'll use it in the next step.

---

## Usage

### 1. Audit Your Channels

Lists all your channels, flagging ones inactive for 6+ months and ones with unreads:

```bash
SLACK_USER_TOKEN=xoxp-your-token-here python list_channels.py
```

This will:
- Print inactive channels (no messages in 6+ months) — good leave candidates
- Print channels with unread messages
- Save full results to `channel_audit.json`

### 2. Leave Channels (coming soon)

A follow-up script will read `channel_audit.json` and let you bulk-leave channels.

---

## Security Note

Keep your `xoxp-` token private — it acts as your Slack account. Do not commit it to git.

If you no longer need the scripts, revoke the token at https://api.slack.com/apps by uninstalling the app or rotating the token.
