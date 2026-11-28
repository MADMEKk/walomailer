# Gmail Manager & Automation Hub — Implementation Plan

## Architecture Overview
- **Backend**: Python 3.13 + Flask (Application Factory + Blueprints), SQLAlchemy + Flask-Migrate (SQLite default, PostgreSQL supported), APScheduler (DB-backed persistent queue), `google-auth-oauthlib` + `google-api-python-client`, `cryptography` (Fernet for refresh tokens), `marshmallow` / `pydantic` for validation, `flasgger` or custom OpenAPI 3.0 spec.
- **Frontend**: React 18+ TypeScript + Vite + Tailwind CSS + shadcn/ui + Lucide icons + React Router + TanStack Query.
- **Single-Origin Deployment**: Flask serves the built React `dist/` in production (and `start.bat` / `localhost:5000`), with Vite dev server proxying `/api` and `/oauth` during development.

## Core Modules (`backend/app/`)
- `config.py`: Centralized `Settings` loaded from `.env` + DB-backed `ApplicationSetting`.
- `extensions.py`: `db`, `migrate`, `scheduler`, `limiter`, `cors`.
- `exceptions.py`: `AppError`, `AuthenticationError`, `GmailAPIError`, `QuotaExceededError`, `ValidationError`, `AccountDisconnectedError`, `DuplicateJobError`, `WebhookDeliveryError`.
- `models/`: `User`, `GmailAccount`, `OAuthCredential`, `Contact`, `ContactGroup`, `ContactGroupMember`, `EmailTemplate`, `Campaign`, `CampaignRecipient`, `EmailMessage`, `SendingJob`, `SendingAttempt`, `WebhookEndpoint`, `WebhookEvent`, `APIKey`, `AuditLog`, `ApplicationSetting`.
- `integrations/gmail/`: `client.py`, `authentication.py`, `message_builder.py`.
- `services/`: `auth_service.py`, `account_service.py`, `email_service.py`, `contact_service.py`, `template_service.py`, `campaign_service.py`, `queue_service.py`, `webhook_service.py`, `api_key_service.py`, `stats_service.py`.
- `routes/`: `auth.py`, `oauth.py`, `accounts.py`, `messages.py`, `contacts.py`, `templates.py`, `campaigns.py`, `queue.py`, `webhooks.py`, `settings.py`, `api_v1.py`.
