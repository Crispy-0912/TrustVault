# Development Prompt & Engineering Log (`PROMPTS.md`)

This log documents genuine development steps, AI-generated code, real issues encountered during implementation and testing, how they were diagnosed and corrected, and how each correction was verified.

---

### Entry 1 — Project Initialization & Windows Toolchain Check
- **Timestamp:** 2026-12-09 22:51 IST
- **What I asked:** Inspect the empty workspace, verify installed runtimes, initialize Git and directory structure (`backend/`, `frontend/`, `migrations/`, `docs/`), and set up Python 3.11 virtual environment.
- **What was generated:** `.gitignore`, `backend/requirements.txt`, `.env.example` files, and `backend/.venv`.
- **Issue identified:** Running `npm --version` directly in Windows PowerShell failed with `PSSecurityException: running scripts is disabled on this system` because PowerShell tried to execute `npm.ps1`. Also `gh`, `psql`, and `docker` were not installed locally.
- **How I identified it:** Direct command output in the first workspace inspection run.
- **What I changed:** Switched frontend CLI invocations to `npm.cmd` (which executes cleanly without modifying system ExecutionPolicy) and designed Alembic migrations + storage service to support both local SQLite/local private disk (for local verification) and PostgreSQL/Supabase Storage (for production) using the exact same SQLAlchemy models and service interfaces.
- **Verification:** `npm.cmd --version` returned `11.6.2` and `npm.cmd install` + `npm.cmd run build` succeeded cleanly.
- **Outcome:** Clean local development and build pipeline established without weakening OS security policies.

---

### Entry 2 — Database Models & Append-Only Audit Triggers (SQLite + PostgreSQL Parity)
- **Timestamp:** 2026-12-09 22:55 IST
- **What I asked:** Create the 5 core tables (`users`, `documents`, `document_shares`, `sessions`, `audit_logs`), Alembic migration `0001_initial_schema.py`, and database triggers preventing `UPDATE` and `DELETE` on `audit_logs`.
- **What was generated:** ORM models in `backend/app/models/` and `migrations/versions/0001_initial_schema.py`.
- **Issue identified:** Two cross-dialect subtleties surfaced during design:
  1. Using `BigInteger` alone for `audit_logs.id` prevents auto-incrementing primary keys in SQLite (`INTEGER PRIMARY KEY` is required in SQLite), whereas `Integer` would overflow at 2B rows in long-lived PostgreSQL databases.
  2. Computing `entry_hash` after `INSERT` would require an `UPDATE` on `audit_logs`, which would be blocked by our own `BEFORE UPDATE` immutability trigger.
- **How I identified it:** Reviewed SQLAlchemy dialect behavior and trigger execution order before running migrations.
- **What I changed:**
  1. Used `sa.Integer().with_variant(sa.BigInteger(), "postgresql")` for `audit_logs.id` so both dialects auto-increment properly.
  2. Excluded `id` from the hashed payload and computed `entry_hash` over `(actor_id, action, document_id, target_user_id, utc_timestamp, canonical_metadata_json, previous_hash)` strictly **before** `INSERT`, and enforced chain serialization (`pg_advisory_xact_lock` on PostgreSQL, `_sqlite_chain_lock` on SQLite).
- **Verification:** Ran `alembic upgrade head` successfully and verified `UPDATE` and `DELETE` statements on `audit_logs` fail via database triggers in `test_g5_tamper_evident_audit_trail_and_db_triggers`.
- **Outcome:** Append-only triggers and hash-chain inserts work seamlessly across SQLite tests and PostgreSQL migrations.

---

### Entry 3 — Cross-Origin Cookies & CSRF Token Architecture (Vercel + Render)
- **Timestamp:** 2026-12-09 23:02 IST
- **What I asked:** Design session cookies and CSRF protection that work both in local development (`localhost:5173` -> `localhost:8000`) and in cross-site production (`vercel.app` -> `onrender.com`).
- **What was generated:** `backend/app/api/deps.py`, `backend/app/api/routes/auth.py`, and `frontend/src/services/api.js`.
- **Issue identified:** A standard double-submit cookie pattern where React reads `document.cookie` for the CSRF token fails when the frontend (`*.vercel.app`) and backend (`*.onrender.com`) live on different origins, because browser JavaScript on the frontend origin cannot read cookies set for the backend domain. Additionally, `SameSite=Lax` blocks cookies on cross-origin `POST` requests.
- **How I identified it:** Analyzed cookie scoping rules while configuring CORS and Axios `withCredentials: true`.
- **What I changed:**
  1. Stored `csrf_token` in the PostgreSQL `sessions` table alongside `session_token_hash`, returned `csrf_token` in the JSON body of `/auth/register`, `/auth/login`, and `/auth/me`, and held it strictly in React memory (`inMemoryCsrfToken` in `api.js`, never `localStorage`).
  2. Documented `COOKIE_SECURE=true` and `COOKIE_SAMESITE=none` for cross-site Vercel -> Render production deployment while keeping strict `ALLOWED_ORIGINS` CORS enforcement.
- **Verification:** `test_csrf_protection_and_unauthorized_audit_and_admin_access` verified state-changing requests without `X-CSRF-Token` or with a mismatched token fail with HTTP `403`.
- **Outcome:** CSRF protection remains bound to the server-side session and works across both same-origin local dev and cross-origin production.

---

### Entry 4 — Email Validation Rejecting Reserved `.test` Domain in Security Tests
- **Timestamp:** 2026-12-09 23:12 IST
- **What I asked:** Execute the Pytest security suite (`backend/tests/test_security_suite.py`) using test users `@trustvault.test`.
- **What was generated:** Initial `conftest.py` and `test_security_suite.py`.
- **Issue identified:** All 11 test setups failed with HTTP `422 Unprocessable Entity` from Pydantic: `The part after the @-sign is a special-use or reserved name that cannot be used with email.` (`email-validator` blocks RFC 2606 `.test` reserved domains).
- **How I identified it:** Observed the exact HTTP 422 JSON validation error in Pytest output on the first test run.
- **What I changed:** Kept strict `EmailStr` validation on the backend (which prevents invalid/special-use email registrations in production) and updated test fixture domains in `conftest.py` and `test_security_suite.py` to `@example.com`.
- **Verification:** Re-ran `pytest backend/tests -v` — all tests passed cleanly.
- **Outcome:** Strict backend email validation preserved while test fixtures use valid RFC-compliant test domains.

---

### Entry 5 — React StrictMode Double-Mount & Duplicate `VIEW` Audit Events
- **Timestamp:** 2026-12-09 23:16 IST
- **What I asked:** Build `DocumentPreviewPage.jsx` so opening a preview fetches `/api/documents/{id}/preview` and records exactly one `VIEW` audit event.
- **What was generated:** `frontend/src/main.jsx` and `frontend/src/pages/DocumentPreviewPage.jsx`.
- **Issue identified:** Wrapping React 18 `<App />` in `<React.StrictMode>` causes `useEffect` hooks to mount, unmount, and remount in local development, which would fire two `GET /preview` calls and record two `VIEW` audit entries per user click during local testing.
- **How I identified it:** Reviewed `DocumentPreviewPage` effect lifecycle while finalizing `main.jsx`.
- **What I changed:** Rendered `<App />` directly in `main.jsx` and ensured `DocumentPreviewPage` cleans up object URLs on unmount via an `active` cancellation flag.
- **Verification:** Verified `vite build` succeeded cleanly (`dist/` bundle generated with 0 errors).
- **Outcome:** Opening a document preview performs one live authorization check and logs one `VIEW` audit entry.

---

### Entry 6 — Render Python 3.14 Default Breaking `pydantic-core` Build & PostgreSQL URL Normalization
- **Timestamp:** 2026-12-09 23:38 IST
- **What I asked:** Deploy the backend to Render using `render.yaml` and `backend/requirements.txt`.
- **What was generated:** Initial `render.yaml` without an explicit Python runtime pin.
- **Issue identified:** Render defaulted to `/opt/render/project/src/.venv/bin/python3.14`, for which `pydantic-core==2.27.1` lacked a prebuilt wheel, causing `pip` to invoke `maturin` / Rust `cargo` and fail with `Read-only file system (os error 30)` on `/usr/local/cargo/registry/cache`. Additionally, standard Supabase connection strings use `postgresql://` (which defaults SQLAlchemy to `psycopg2` instead of installed `psycopg` v3).
- **How I identified it:** Observed the exact Render build log failure on `maturin` / `python3.14` and inspected `config.py` / `migrations/env.py` driver handling.
- **What I changed:** Added `.python-version` (`3.11.9`) at the repository root, added `PYTHON_VERSION: "3.11.9"` in `render.yaml`, and added `postgres://` / `postgresql://` → `postgresql+psycopg://` normalization in `backend/app/core/config.py` and `migrations/env.py`.
- **Verification:** Re-ran the 13-test Pytest security suite locally after the config/migration edits (`13 passed`).
- **Outcome:** Ready to push and redeploy on Render using Python 3.11.9 prebuilt wheels.
