# WaloMailer — lightweight Self-Hosted Email Warmup, Outreach & Automation Hub

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Backend-000000?style=flat-square&logo=flask&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black)
![Self-Hosted](https://img.shields.io/badge/Self--Hosted-100%25%20Private-10B981?style=flat-square)

**WaloMailer** is a lightweight, full-stack, self-hosted **Email Warmup, Cold Outreach & Automation** platform. Connect multiple **Gmail (OAuth 2.0)** and **SMTP** accounts, warm up sender reputation automatically, distribute personalized campaigns with anti-spam delays, and integrate with **n8n** or AI agents via a REST API and HMAC-signed webhooks.

> 📖 **Full Feature Guide:** See [DOCUMENTATION.md](./DOCUMENTATION.md) for detailed explanations of every page, warmup mode, and troubleshooting tip.

---

## ✨ Key Features

- **🔥 Autonomous Email Warmup Engine**
  - **24/7 Background Scheduler**: Automatically trickles warmup emails every 10 minutes, resets daily counters at midnight, and ramps up volume day-by-day—with a **Start / Stop Auto-Warmup** toggle.
  - **4 Warmup Modes**: `Gradual`, `Aggressive`, `Maintenance`, and `Recovery`.
  - **Real P2P Thread Replies**: Connected accounts and external seed inboxes exchange natural replies using `In-Reply-To` and `References` headers.
  - **Automatic Gmail Spam Rescue**: Scans `SPAM` folders every 30 minutes and moves warmup emails back to `INBOX` + `IMPORTANT` to train Gmail's filter.
  - **Live DNS Health Inspector**: Checks **SPF**, **DKIM**, **DMARC**, and **MX** records via DNS-over-HTTPS.
  - **Structured Diagnostic Logs**: View separated tabs for *Sending & Replies*, *Spam Rescue*, *Failures*, and *Accounts*, with one-click **Copy All**.

- **🚀 Smart Campaign Distribution & Live Queue**
  - **Multi-Sender Rotation**: Distribute campaigns across multiple Gmail & SMTP accounts with configurable anti-spam delays.
  - **Persistent Queue**: DB-backed `APScheduler` worker with live status tracking (`pending`, `processing`, `paused`, `completed`, `failed`) and CSV history export.

- **👥 Contacts, Templates & Personalization**
  - **Smart CSV / Excel Import**: Column mapping, preview, duplicate detection, consent tracking, and formula-injection protection.
  - **Reusable Templates**: Plain text & HTML support with personalization variables (`{{first_name}}`, `{{last_name}}`, `{{company}}`, `{{email}}`, custom fields).

- **🤖 n8n & Developer Automation**
  - **REST API (`/api/v1/`)**: Scoped API keys, idempotency keys, and OpenAPI spec (`/api/v1/openapi.json`).
  - **HMAC-SHA256 Webhooks**: Real-time event notifications (`message.failed`, `quota.warning`, `account.connected`).
  - **Security First**: Fernet-encrypted OAuth refresh tokens and SMTP passwords at rest.

---

## 🧭 Sidebar & Pages Overview

| Sidebar Item | What It Does |
| --- | --- |
| **Dashboard** | Live KPIs, account health, and recent sending activity |
| **Gmail Accounts** | Connect & test Gmail OAuth 2.0 and custom SMTP accounts |
| **Email Warmup** | Auto-warmup scheduler, 4 modes, P2P replies, DNS check, Gmail spam rescue & structured logs |
| **Contacts** | Contact list, groups, smart CSV/Excel import mapper, filtering & CSV export |
| **Templates** | Reusable plain-text & HTML templates with `{{variable}}` placeholders |
| **Campaigns** | Create, start, pause, resume, and cancel outreach campaigns |
| **Send Blast** | Multi-step blast wizard with multi-sender rotation and anti-spam delays |
| **Compose** | Send or schedule individual emails with optional approval workflow |
| **Sending Queue** | Real-time auto-refreshing queue of pending, processing, and failed jobs |
| **History** | Full sending audit log with status filtering and CSV export |
| **Automation / API** | Manage API keys, HMAC-signed webhooks, and OpenAPI documentation |
| **Settings** | Global daily target, minimum sending delay, timezone & Dark/Light mode |

---

## ⚡ Quick Start (Windows)

1. Install **Python 3.11+** and **Node.js 20+**.
2. Run `install.bat` to create the virtual environment, install dependencies, and build the React frontend.
3. Edit `.env` and configure `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `ENCRYPTION_KEY`.
4. Run `start.bat` and open **`http://localhost:5000`**.
   - Default login: `admin` / `changeme123!` *(change `ADMIN_PASSWORD` in `.env`)*.
5. *(Optional)* After editing frontend files, run `build-frontend.bat` to rebuild the UI.

---

## 🐳 Docker Deployment (Linux / 24/7 VPS)

For continuous 24/7 auto-warmup and campaign scheduling, deploying on a Linux VPS is recommended:

```bash
cp .env.example .env
# Edit .env with production SECRET_KEY, ENCRYPTION_KEY, and HTTPS OAUTH_REDIRECT_URI
docker compose up -d --build
```

---

## 🔐 Google Cloud OAuth 2.0 Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create a project.
2. Enable the **Gmail API** (*APIs & Services → Library*).
3. Configure the **OAuth consent screen** (*External* or *Internal*).
   - *Note*: In **Testing** mode, Google refresh tokens expire after **7 days**. Publish to **Production** for long-lived tokens.
4. Create an **OAuth client ID** (**Web application**).
5. Add **`http://localhost:5000/api/oauth/callback`** (or your production HTTPS callback URL) to **Authorized redirect URIs**.
6. Copy the **Client ID** and **Client Secret** into `.env`.

> **Scopes used:** `gmail.send` (sending emails) and `gmail.modify` (scanning & rescuing warmup emails from Spam).

---

## 🔗 n8n Integration

Import the ready-to-use workflows in `n8n/`:
- `n8n/workflow-a-ai-email.json` — Create an email draft requiring human approval.
- `n8n/workflow-b-account-monitoring.json` — Hourly Gmail account health check.

---

## 🤝 Contributing & Collaboration

This project is **open for collaboration**! Contributions, feature ideas, bug reports, and pull requests are always welcome:
- **Found a bug or have an idea?** Open an issue on GitHub.
- **Want to contribute code?** Fork the repository, create a feature branch, and submit a Pull Request.

If you find WaloMailer useful, please consider giving it a ⭐ on GitHub!
