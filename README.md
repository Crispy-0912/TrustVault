# TrustVault — Zero-Trust Private Document Sharing Platform

TrustVault is a security-first document-sharing web application built with **FastAPI**, **SQLAlchemy + Alembic**, **PostgreSQL**, **Supabase Private Storage**, and **React + Tailwind CSS**.

Every document is private by default, stored in a non-public bucket with randomized object keys, streamed exclusively through authenticated backend endpoints, governed by live server-side authorization checks, and tracked in a SHA-256 hash-chained append-only audit log.

---

## Core Security Guarantees

- **G1 — Server-Side Authorization:** Every view, download, share, revoke, and delete request validates the HTTP-only session cookie in PostgreSQL and checks document ownership or active sharing permissions. Guessing UUIDs returns `404`; unauthorized access returns `403`.
- **G2 — Immediate Revocation:** Revoking a share updates PostgreSQL immediately (`is_active = false`, `revoked_at = UTC now`). No authorization caching, no public URLs, and no long-lived signed URLs are used; `Cache-Control: no-store` prevents stale browser caching.
- **G3 — Granular Permission Enforcement:** Recipients hold either `VIEW` (inline preview only; direct `/download` calls return HTTP `403`) or `DOWNLOAD` (preview + attachment download).
- **G4 — Owner-Only Governance:** Only the document owner (or an authorized admin for governance/moderation) can share, update permissions, revoke access, or delete documents. Ownership is derived strictly from the server-side session.
- **G5 — Tamper-Evident Audit Trail:** Every security-relevant event (`REGISTER`, `LOGIN`, `LOGIN_FAILED`, `LOGOUT`, `UPLOAD`, `SHARE`, `REVOKE`, `VIEW`, `DOWNLOAD`, `DELETE`, `ADMIN_ACTION`) is recorded once inside the transaction, SHA-256 hash-chained (`previous_hash` → `entry_hash`), and protected from `UPDATE`/`DELETE` via database triggers.

---

## Architecture Overview

```text
[React + Vite + Tailwind (Vercel)]
        │  HTTPS + HttpOnly Session Cookie + X-CSRF-Token
        ▼
[FastAPI Backend (Render)]
   ├── Auth & CSRF Middleware (Argon2id + SHA-256 hashed sessions + rate limit)
   ├── Authorization Engine (Live PostgreSQL ownership & DocumentShare checks)
   ├── Magic-Byte Upload Validator (PDF, DOCX, TXT, PNG, JPEG, GIF, WEBP)
   ├── Audit Chain Service (SHA-256 canonicalized hash chain + advisory locks)
   └── Private Storage Proxy (Streams bytes; never exposes bucket URLs/keys)
        │                              │
        ▼                              ▼
[PostgreSQL (Supabase)]       [Private Bucket: trustvault-documents]
  - Append-only triggers        - public = false
  - Partial unique indexes      - service_role key kept strictly on backend
```

---

## Technology Stack

- **Frontend:** React 18, Vite, Tailwind CSS, React Router, Axios, Lucide Icons
- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2.0, Pydantic v2, Uvicorn, Argon2id (`argon2-cffi`), HTTPX
- **Database & Migrations:** PostgreSQL (production via Supabase), SQLite (local/testing), Alembic
- **Storage:** Supabase Storage (private bucket) in production; isolated local private directory in local development
- **Testing:** Pytest + FastAPI `TestClient`

---

## Project Structure

```text
trustvault/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI dependencies & REST routes
│   │   ├── core/           # Config & one-time admin bootstrap CLI
│   │   ├── database/       # SQLAlchemy engine & session dependency
│   │   ├── models/         # ORM models (User, Document, DocumentShare, UserSession, AuditLog)
│   │   ├── schemas/        # Pydantic v2 request/response schemas
│   │   ├── security/       # Argon2id passwords, tokens, rate limiter, file magic-byte validator
│   │   ├── services/       # Auth, document access/sharing, storage proxy, hash-chained audit
│   │   └── main.py         # App factory, CORS, security headers
│   ├── tests/              # Automated security test suite (G1–G5 + edge cases)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/     # ProtectedRoute, ConfirmModal
│   │   ├── context/        # AuthContext (in-memory CSRF token, session state)
│   │   ├── layouts/        # Responsive Navy SaaS AppLayout
│   │   ├── pages/          # 13 pages (Landing, Auth, Dashboard, Docs, Shared, Upload, Share, Preview, Audit, Profile, Admin, Errors)
│   │   └── services/       # Axios client, authenticated blob download helper, formatters
│   ├── package.json
│   ├── vercel.json
│   └── .env.example
├── migrations/             # Alembic migration scripts & DB append-only triggers
├── docs/                   # Least-privilege SQL & test reports
├── THREATS.md              # Detailed 15-threat security model
├── PROMPTS.md              # Honest AI engineering & debugging log
├── render.yaml             # Render deployment specification
└── README.md
```

---

## Database Schema

1. **`users`**: `id` (UUID PK), `name`, `email` (unique), `password_hash` (Argon2id), `role` (`user` | `admin`), `created_at`, `is_active`
2. **`documents`**: `id` (UUID PK), `owner_id` (FK `users.id`), `original_filename`, `storage_path` (unique opaque path), `mime_type`, `file_size`, `is_deleted`, `deleted_at`, `created_at`, `updated_at`
3. **`document_shares`**: `id` (UUID PK), `document_id` (FK `documents.id`), `owner_id`, `recipient_id`, `permission` (`view` | `download`), `is_active`, `created_at`, `revoked_at`, plus partial unique index `uq_active_document_share` on `(document_id, recipient_id) WHERE is_active = true`
4. **`sessions`**: `id` (UUID PK), `user_id` (FK `users.id`), `session_token_hash` (SHA-256 hex), `csrf_token`, `expires_at`, `created_at`, `revoked_at`
5. **`audit_logs`**: `id` (auto-increment PK), `actor_id`, `action`, `document_id`, `target_user_id`, `timestamp` (UTC), `metadata` (JSON/JSONB), `previous_hash`, `entry_hash` — protected by database `BEFORE UPDATE OR DELETE` triggers.

---

## Local Development Setup

### 1. Prerequisites
- Python 3.11+
- Node.js 20+ and npm
- PostgreSQL (optional locally — SQLite works out of the box for local testing, while production uses Supabase PostgreSQL)

### 2. Backend Setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` if needed (defaults work out of the box for local SQLite + local private storage).

Run Alembic migrations from the **project root**:

```bash
alembic -c alembic.ini upgrade head
```

(Optional) Bootstrap an administrator account using environment variables:

```bash
# Set BOOTSTRAP_ADMIN_NAME, BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_PASSWORD in backend/.env
cd backend
python -m app.core.bootstrap_admin
```

Start the backend server (from `backend/`):

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup

```bash
cd frontend
npm install   # On Windows PowerShell with restricted script policy, use: npm.cmd install
cp .env.example .env
npm run dev   # Or: npm.cmd run dev
```

Open `http://localhost:5173`.

---

## Running Automated Security Tests

Run the full security test suite from the project root:

```bash
backend\.venv\Scripts\pytest.exe backend\tests -v
```

To generate a JUnit XML report:

```bash
backend\.venv\Scripts\pytest.exe backend\tests -v --junitxml=docs\junit-report.xml
```

See [docs/TEST_REPORT.md](docs/TEST_REPORT.md) for the recorded test execution summary.

---

## Key API Endpoints

| Method | Endpoint | Auth / CSRF | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Verifies DB & private storage connectivity |
| `POST` | `/api/auth/register` | Public | Registers non-admin user & sets HTTP-only cookie |
| `POST` | `/api/auth/login` | Public (Rate-limited) | Authenticates user & creates hashed session |
| `POST` | `/api/auth/logout` | Session + CSRF | Revokes session & clears cookies |
| `GET` | `/api/auth/me` | Session | Returns authenticated user & session CSRF token |
| `GET` | `/api/users/search?email=...` | Session | Finds registered recipients by email |
| `POST` | `/api/documents/upload` | Session + CSRF | Validates magic bytes & stores privately |
| `GET` | `/api/documents/mine` | Session | Lists owned active documents |
| `GET` | `/api/documents/shared-with-me` | Session | Lists active shared documents |
| `GET` | `/api/documents/{id}` | Session + Owner/Share | Returns authorized document metadata |
| `GET` | `/api/documents/{id}/preview` | Session + View/Download | Streams inline preview (`no-store`) + logs `VIEW` |
| `GET` | `/api/documents/{id}/download` | Session + Download/Owner | Streams attachment (`403` for `view`-only) + logs `DOWNLOAD` |
| `DELETE` | `/api/documents/{id}` | Session + CSRF + Owner/Admin | Soft-deletes doc, revokes shares, deletes object, logs `DELETE` |
| `GET` | `/api/documents/{id}/shares` | Session + Owner/Admin | Lists active & revoked shares |
| `POST` | `/api/documents/{id}/shares` | Session + CSRF + Owner/Admin | Grants share (`view` / `download`) + logs `SHARE` |
| `PATCH` | `/api/documents/{id}/shares/{share_id}` | Session + CSRF + Owner/Admin | Updates permission + logs `SHARE` |
| `POST` | `/api/documents/{id}/shares/{share_id}/revoke` | Session + CSRF + Owner/Admin | Immediately revokes access + logs `REVOKE` |
| `GET` | `/api/audit/logs` | Session | Owner-scoped (or Admin `scope=all`) audit entries |
| `GET` | `/api/audit/verify` | Session | Verifies SHA-256 hash chain integrity |
| `GET/PATCH` | `/api/admin/*` | Admin (+ CSRF on PATCH) | Governance stats, user activation, doc registry |

---

## Production Deployment Guide (Supabase + Render + Vercel)

### 1. Supabase (PostgreSQL + Private Storage)
1. Create a Supabase project.
2. In **Storage**, create a **private** bucket named `trustvault-documents` (`Public bucket` toggle **OFF**).
3. Copy your PostgreSQL connection string (`DATABASE_URL` using `postgresql+psycopg://...`) and your `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` (never expose the service-role key to the frontend).
4. Apply Alembic migrations against production PostgreSQL:
   ```bash
   DATABASE_URL="postgresql+psycopg://..." alembic -c alembic.ini upgrade head
   ```
5. (Recommended) Apply [docs/postgres_least_privilege.sql](docs/postgres_least_privilege.sql) so the runtime app database role only has `SELECT, INSERT` on `audit_logs`.

### 2. Render (FastAPI Backend)
1. Connect your private GitHub repository using `render.yaml`.
2. Configure environment variables in Render Dashboard:
   - `ENVIRONMENT=production`
   - `DEBUG=false`
   - `DATABASE_URL=<supabase_postgres_url>`
   - `ALLOWED_ORIGINS=https://<your-vercel-domain>.vercel.app`
   - `COOKIE_SECURE=true`
   - `COOKIE_SAMESITE=none` (required for cross-site Vercel → Render cookies over HTTPS)
   - `STORAGE_BACKEND=supabase`
   - `SUPABASE_URL=https://<project-ref>.supabase.co`
   - `SUPABASE_SERVICE_ROLE_KEY=<service-role-key>`
   - `SUPABASE_STORAGE_BUCKET=trustvault-documents`
   - Optional: `BOOTSTRAP_ADMIN_NAME`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` (remove or rotate after initial bootstrap if desired).
3. Verify `https://<your-render-service>.onrender.com/api/health` returns `{"status":"ok","database":"connected","storage":"supabase-private-bucket-ready"}`.

### 3. Vercel (React Frontend)
1. Import the repository into Vercel with Root Directory set to `frontend`.
2. Set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api`.
3. Deploy and verify `vercel.json` SPA rewrites work across all routes.

---

## Screenshots

- _Landing Page:_ `docs/screenshots/landing.png` *(placeholder)*
- _Dashboard & Quick Upload:_ `docs/screenshots/dashboard.png` *(placeholder)*
- _Share & Revoke Controls:_ `docs/screenshots/share.png` *(placeholder)*
- _Tamper-Evident Audit Logs:_ `docs/screenshots/audit.png` *(placeholder)*

---

## Security Model, Limitations & Future Improvements

- See [THREATS.md](THREATS.md) for the complete 15-threat model and honest limitations.
- **Key limitations:**
  1. A database superuser with unrestricted PostgreSQL privileges can disable triggers and rewrite a local hash chain; external WORM anchoring is recommended for enterprise non-repudiation.
  2. File validation checks magic bytes and container structure rather than running full antivirus scanning (e.g., ClamAV).
  3. Login rate limiting uses an in-memory sliding window per worker instance; multi-instance horizontal scaling should back rate limiting with Redis.
- **Future improvements:** External periodic hash-chain anchoring (e.g., S3 Object Lock / transparency log), ClamAV upload scanning, Redis-backed distributed rate limiting, and per-document envelope encryption (KMS).
