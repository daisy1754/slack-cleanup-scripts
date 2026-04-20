# Slack Channel Cleanup

Scripts to audit and leave Slack channels you no longer use.

## Installation

```bash
pip install -r requirements.txt
```

---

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
| `channels:read` | List public channels |
| `groups:read` | List private channels |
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

---

## Usage

### 1. Audit Your Channels

Lists all channels you're in, flagging inactive ones and ones with unreads:

```bash
SLACK_USER_TOKEN=xoxp-... python list_channels.py
```

- Skips channels in `SKIP_CHANNELS` / `SKIP_PREFIXES` (edit at top of script)
- Saves results to `channel_audit.json`
- Resumes from saved progress if interrupted

### 2. Review Results

```bash
python review_channels.py          # show inactive + unread
python review_channels.py --all    # also show active channels
```

### 3. Leave Inactive Channels

```bash
# Preview first
SLACK_USER_TOKEN=xoxp-... python leave_channels.py --dry-run

# Actually leave
SLACK_USER_TOKEN=xoxp-... python leave_channels.py
```

Checks each channel is not archived before leaving, and logs every action.

---

## Customizing Channels to Skip

Edit `list_channels.py` near the top:

```python
SKIP_CHANNELS = {
    "general",
    "random",
}

SKIP_PREFIXES = (
    "alerts-",
    "social-",
    # add more prefixes here
)
```

---

## Security Note

Keep your `xoxp-` token private — it acts as your Slack account. Do not commit it to git.

To revoke the token, go to https://api.slack.com/apps → your app → **OAuth & Permissions** → **Revoke Token**.
