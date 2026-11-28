# WaloMailer — Complete User & System Guide

WaloMailer is a self-hosted **Email Automation, Cold Outreach, and Inbox Warmup** platform. It lets you connect multiple Gmail and SMTP accounts, manage contacts and templates, distribute campaigns with anti-spam delays, and automatically warm up your sender reputation.

---

## 1. Getting Started & Setup

### How the App Runs
- **Backend (`backend/`)**: A Python Flask server that manages the database, sends emails via Gmail API or SMTP, and runs background jobs using APScheduler (campaign queue processing, automatic warmup, and spam rescue).
- **Frontend (`frontend/`)**: A React + TypeScript web interface served by Flask.
- **Database**: Uses SQLite (`gmail_manager.db`) by default, or PostgreSQL if `DATABASE_URL` is configured in `.env`.

### Windows Scripts
- **`start.bat`**: Starts the application.
- **`build-frontend.bat`**: Rebuilds the frontend (`npm run build`) whenever you make UI changes so the served app reflects them.

---

## 2. Core Features Explained

### 2.1 Dashboard (`DashboardPage`)
The Dashboard gives you a quick overview of your email operation:
- Shows total sent emails, queue status, active accounts, and recent activity.
- Helps you spot delivery issues or paused/failed jobs at a glance.

### 2.2 Sender Accounts — Gmail OAuth & SMTP (`AccountsPage`)
You can connect two types of sending accounts:
- **Gmail OAuth Accounts**: Connected securely via Google Sign-In. WaloMailer requests permission to send emails (`gmail.send`) and manage spam/inbox labels (`gmail.modify`) for warmup spam rescue.
  - *Tip*: If you ever need to refresh permissions, just click **Connect Gmail** again—it updates the existing account in-place without deleting your warmup stats.
- **SMTP Accounts**: Connect any custom domain or hosting provider (e.g., LWS, cPanel, Zoho, Hostinger) using host, port, email, and password. Passwords are encrypted before being stored in the database.
- **Account Controls**: You can **Test** any connection, **Enable/Disable** an account from being used in campaigns, or remove it.

### 2.3 Contacts & Groups (`ContactsPage`)
Manage your recipient lists cleanly before sending:
- **Add & Organize**: Add contacts manually or group them into **Contact Groups** (e.g., "Leads", "Clients", "Newsletter").
- **Smart CSV / Excel Import**: Upload a file, preview the rows, and map your columns (email, name, company, custom fields) before importing.
- **Filtering & Export**: Search/filter contacts by group or status, export your list to CSV, or bulk-clear contacts when needed.

### 2.4 Email Templates (`TemplatesPage`)
Save reusable email structures so you don't rewrite outreach messages:
- Create templates with a subject and body, including dynamic placeholders (like recipient name or company).
- **Duplicate** existing templates to quickly A/B test variations.

### 2.5 Compose (`ComposePage`)
Best for sending **one-off emails** or quick tests:
- Pick a sender account, enter a recipient, subject, and body (or load a template).
- Supports **Test Email** sending and optional **Approval** workflows before a message is released to the queue.

### 2.6 Distribute Wizard (`DistributePage`)
Designed for **bulk cold email / outreach** without triggering spam filters:
1. **Select Audience**: Choose individual contacts or a Contact Group.
2. **Select Senders**: Pick one or multiple connected accounts—WaloMailer rotates across them automatically.
3. **Anti-Spam Delay**: Set a delay (in seconds) between each email so messages trickle out naturally instead of blasting all at once.
4. **Launch**: Creates a campaign and queues each email as a scheduled `SendingJob`.

### 2.7 Campaigns (`CampaignsPage`)
Track and control your distributed outreach:
- View campaign progress and status (`draft`, `running`, `paused`, `completed`, `cancelled`).
- **Pause / Resume / Cancel** a running campaign at any time; the background queue worker immediately respects the state change.

### 2.8 Live Queue & Sending History (`QueuePage`, `HistoryPage`)
- **Live Queue**: Shows every email currently waiting (`pending`), being sent (`processing`), `paused`, `failed`, or `completed`. Auto-refreshes every 5 seconds, and lets you cancel pending jobs.
- **Sending History**: Full audit log of past sends with status filtering and **CSV Export** for reporting.

### 2.9 Email Warmup Engine (`WarmupPage`)
Builds and protects your sender reputation automatically so your cold emails land in the Primary Inbox instead of Spam:
- **Auto-Warmup (Background Scheduler)**:
  - Runs automatically every **10 minutes** (starting 15 seconds after server boot) and sends **1 warmup email per enabled account** per tick until each account hits its daily target.
  - At the start of each new day, daily counters reset to `0` and `current_day` advances automatically—no manual clicking required.
  - Use the **Start Auto-Warmup / Stop Auto-Warmup** button in the status banner to pause or resume automatic warmup anytime.
- **Warmup Modes**:
  - **Gradual**: Slowly increases daily volume (`start_volume + (day - 1) * daily_increment`) up to `max_daily_volume`.
  - **Aggressive**: Ramps up faster (at least +5/day).
  - **Maintenance**: Keeps a steady daily volume to maintain an already-warmed inbox.
  - **Recovery**: Uses half-increments and a lower cap to safely rebuild a damaged reputation.
- **P2P Thread Replies & External Seeds**:
  - Warmup emails are sent between your connected accounts and any **External Seed Inboxes** (e.g., personal Gmail, Outlook, GMX) you add.
  - Connected peer accounts probabilistically reply using real `In-Reply-To` and `References` email headers so providers see genuine back-and-forth conversations.
- **Gmail Spam Rescue**:
  - Every **30 minutes** (or manually via **Rescue Spam Now**), WaloMailer scans the `SPAM` folder of connected Gmail OAuth accounts for warmup messages and moves them to `INBOX` + `IMPORTANT`. This teaches Gmail's filter that your senders are trusted.
  - *(Note: Spam rescue only works on Gmail OAuth accounts with `gmail.modify` permission, not SMTP-only accounts.)*
- **DNS Health Check**:
  - Inspects your domain's **SPF**, **DKIM**, **DMARC**, and **MX** records live and gives actionable advice if anything is missing.
- **Details & Structured Logs Modal**:
  - Click **Details & Logs** to open a window with separated tabs for **Sending & Replies**, **Spam Rescue**, **Failures & Errors**, and **Accounts & Connections**, plus a **Copy All** button for easy troubleshooting.

### 2.10 Automation (`AutomationPage`)
Connect WaloMailer to external tools like **n8n**, Zapier, or custom scripts:
- **API Keys**: Generate and revoke scoped API keys.
- **Webhooks**: Register webhook URLs to get notified automatically on events like `message.failed`, `quota.warning`, or `account.connected`.
- **OpenAPI Spec**: Available at `/api/v1/openapi.json`.

### 2.11 Settings (`SettingsPage`)
Configure global defaults for **Default Daily Target**, **Default Minimum Delay (seconds)**, and **Application Timezone**.

---

## 3. Troubleshooting

- **`Error 400: redirect_uri_mismatch` (Google OAuth)**:
  - If opening the app on `http://localhost:5000` (or `:5173`), ensure `http://localhost:<port>/api/oauth/callback` is listed under **Authorized redirect URIs** in Google Cloud Console.
  - If using a tunnel or custom domain, update `OAUTH_REDIRECT_URI` in `.env` to match your active URL and restart `python run.py`.
- **`403 Insufficient Permission` / `0 email(s) rescued`**:
  - Gmail accounts connected before `gmail.modify` was added only have `gmail.send`. Restart `python run.py` and click **Connect Gmail** on those accounts again (do not delete them).
- **Local Laptop vs. 24/7 VPS**:
  - Running on a laptop works for testing, but background jobs (auto-warmup, spam rescue, scheduled campaigns) pause whenever the laptop sleeps. For 24/7 hands-off warmup, host on a Linux VPS.
