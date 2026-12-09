# TrustVault Threat Model (`THREATS.md`)

This document analyzes 15 security threats against **TrustVault**, detailing exact attack scenarios, implemented backend and database controls, automated tests proving those controls, and honest remaining limitations.

---

## 1. Insecure Direct Object Reference (IDOR)

1. **Attack scenario:** An authenticated attacker (Bob or Charlie) guesses or enumerates a document UUID and directly requests `GET /api/documents/{uuid}`, `/preview`, `/download`, `/shares`, or `DELETE /api/documents/{uuid}`.
2. **Potential impact:** Unauthorized disclosure, modification, or deletion of confidential user documents.
3. **Security control:** Mandatory server-side ownership or active share lookup derived exclusively from the authenticated session user (`current_user.id`) on every request; UUID primary keys eliminate sequential integer enumeration.
4. **Backend implementation:** `get_auth_context` in `backend/app/api/deps.py` resolves `current_user` from the hashed `HttpOnly` session cookie; `authorize_document_access` and `_require_owner_or_admin` in `backend/app/services/document_service.py` verify ownership or an active `DocumentShare` row in PostgreSQL before returning metadata or streaming bytes.
5. **Test proving control works:** `test_g1_server_side_authorization` in `backend/tests/test_security_suite.py` verifies Bob and Charlie receive HTTP `403` for Alice's document and `404` for guessed UUIDs.
6. **Remaining limitations:** If a legitimate recipient's account credentials or active session are compromised, that account can still access documents shared with it until the session expires or access is revoked.

---

## 2. Broken Access Control

1. **Attack scenario:** A recipient with `download` permission attempts to re-share a document with a third party, change permissions, revoke another user's share, or delete the owner's document by calling sharing/deletion endpoints directly via `curl` or modified client code.
2. **Potential impact:** Loss of owner sovereignty over confidential files and unauthorized lateral data distribution.
3. **Security control:** Strict separation between *access* (`VIEW`/`DOWNLOAD` recipient) and *ownership/governance* (document owner or authorized admin only), enforced on the backend regardless of frontend UI state.
4. **Backend implementation:** `_require_owner_or_admin` in `backend/app/services/document_service.py` checks `doc.owner_id == user.id or user.role == "admin"` on `list_document_shares`, `share_document`, `update_share_permission`, `revoke_share`, and `delete_document`.
5. **Test proving control works:** `test_g4_owner_only_operations` confirms Bob (even with `download` permission) receives HTTP `403` on share, patch, revoke, and delete requests against Alice's document.
6. **Remaining limitations:** Application-layer access checks assume database integrity; someone with direct superuser SQL access could bypass the API entirely.

---

## 3. Privilege Escalation

1. **Attack scenario:** An attacker sends `"role": "admin"` inside `POST /api/auth/register` or tries to access `/api/admin/stats`, `/api/admin/users`, or `/api/admin/users/{id}/status` as a normal user.
2. **Potential impact:** Full administrative takeover of user management, governance controls, and system-wide audit logs.
3. **Security control:** Public registration schema ignores/omits `role` and hardcodes `role="user"`; admin accounts can only be bootstrapped via server environment variables (`bootstrap_admin.py`); admin routes enforce `require_admin` / `require_admin_csrf`.
4. **Backend implementation:** `RegisterRequest` (`backend/app/schemas/auth.py`) does not accept a `role` field, `register_user` (`backend/app/services/auth_service.py`) explicitly sets `role="user"`, and `require_admin` (`backend/app/api/deps.py`) rejects non-admins with HTTP `403`.
5. **Test proving control works:** `test_login_rate_limiting_and_no_public_admin_escalation` sends `"role": "admin"` during registration and verifies the created account remains `"user"`; `test_csrf_protection_and_unauthorized_audit_and_admin_access` confirms non-admins receive `403` on `/api/admin/*`.
6. **Remaining limitations:** Compromise of deployment environment variables (`BOOTSTRAP_ADMIN_PASSWORD`) or direct database write access could still create or promote an admin.

---

## 4. Session Theft

1. **Attack scenario:** An attacker attempts to read session tokens via JavaScript (`document.cookie` / `localStorage`), replay an expired or logged-out token, or extract plaintext tokens from a leaked database backup.
2. **Potential impact:** Account impersonation and unauthorized document access.
3. **Security control:** Cryptographically random 256-bit tokens (`secrets.token_urlsafe(32)`), SHA-256 token hashing before database storage, `HttpOnly` + `SameSite` + `Secure` (production) cookies, server-side expiration, and explicit revocation on logout or account deactivation.
4. **Backend implementation:** `generate_session_token` & `hash_token` (`backend/app/security/tokens.py`), `_set_auth_cookies` (`backend/app/api/routes/auth.py`), and `get_auth_context` (`backend/app/api/deps.py`) verifying `revoked_at IS NULL` and `expires_at > now`.
5. **Test proving control works:** `test_sessions_expiration_logout_and_forged_cookie` and `test_admin_deactivation_immediately_revokes_user_sessions` verify forged, logged-out, expired, and admin-disabled sessions all return HTTP `401`.
6. **Remaining limitations:** If a user's machine is compromised by malware or an XSS vulnerability executes in the browser, an attacker can still make authenticated requests during an active session even without reading the `HttpOnly` cookie.

---

## 5. Cross-Site Request Forgery (CSRF)

1. **Attack scenario:** A malicious third-party website tricks an authenticated TrustVault user's browser into submitting a state-changing `POST`, `PATCH`, or `DELETE` request (e.g., sharing a document or deleting a file) carrying the browser's session cookie.
2. **Potential impact:** Unintended document sharing, revocation, deletion, or logout performed with the victim's credentials.
3. **Security control:** Session-bound CSRF token validation (`X-CSRF-Token` header verified with constant-time `hmac.compare_digest` against the server-side `sessions.csrf_token`), paired with strict CORS `ALLOWED_ORIGINS` and `SameSite` cookie attributes.
4. **Backend implementation:** `require_csrf` (`backend/app/api/deps.py`) protects all state-changing authenticated endpoints (`POST /logout`, `POST /documents/upload`, `DELETE /documents/{id}`, share/revoke/patch, and admin mutations).
5. **Test proving control works:** `test_csrf_protection_and_unauthorized_audit_and_admin_access` confirms state-changing requests missing `X-CSRF-Token` or supplying an invalid token return HTTP `403`.
6. **Remaining limitations:** In cross-origin production deployments (Vercel + Render), `SameSite=None; Secure` is required for cross-site cookies, making `X-CSRF-Token` verification and strict CORS origin allowlisting critical; misconfiguring `ALLOWED_ORIGINS=*` would weaken this defense.

---

## 6. Cross-Site Scripting (XSS)

1. **Attack scenario:** An attacker uploads a file containing `<script>` tags (e.g., HTML disguised as `.txt` or `.pdf`) or submits a malicious filename containing HTML/JS payloads hoping it executes in a victim's browser.
2. **Potential impact:** Arbitrary script execution in the victim's browser origin, enabling authenticated API calls or UI spoofing.
3. **Security control:** React automatic DOM escaping for all text/filenames, `X-Content-Type-Options: nosniff` preventing MIME-sniffing execution, magic-byte validation rejecting HTML disguised as PDF/images, and rendering `.txt` previews as plain text inside `<pre>` rather than `dangerouslySetInnerHTML`.
4. **Backend implementation:** `detect_and_validate_content` (`backend/app/security/file_validation.py`), `security_headers_middleware` (`backend/app/main.py`), and `DocumentPreviewPage.jsx`.
5. **Test proving control works:** `test_malicious_uploads_oversized_and_path_traversal` confirms `<script>alert(1)</script>` uploaded as `evil.pdf` is rejected with HTTP `400`.
6. **Remaining limitations:** Browser-native PDF viewers rendering untrusted PDFs inside `<iframe>` rely on the browser's built-in PDF sandbox; deploying a dedicated `Content-Security-Policy` header at the reverse-proxy/CDN edge provides further defense-in-depth.

---

## 7. SQL Injection

1. **Attack scenario:** An attacker supplies SQL metacharacters (e.g., `' OR 1=1 --`) in email search, login, or filter parameters (`action`, `email`, `document_id`).
2. **Potential impact:** Authentication bypass, unauthorized data extraction, or database tampering.
3. **Security control:** Exclusive use of SQLAlchemy ORM parameterized queries and Pydantic UUID/enum/string validation across all endpoints.
4. **Backend implementation:** All queries in `auth_service.py`, `document_service.py`, `audit.py`, and `admin.py` use SQLAlchemy ORM expressions with bound parameters; path IDs are parsed strictly as `uuid.UUID` by FastAPI.
5. **Test proving control works:** `test_docx_txt_validation_and_malformed_requests` verifies malformed UUID path parameters are rejected at Pydantic validation (`422`) before reaching any SQL query.
6. **Remaining limitations:** No SQL string concatenation exists in the application; however, future developers introducing raw `text()` SQL must continue using bound parameters (`:param`).

---

## 8. Path Traversal

1. **Attack scenario:** An attacker uploads a file named `../../etc/passwd.pdf` or `..\..\..\Windows\System32\cmd.exe` hoping to overwrite or read arbitrary files on the backend filesystem or storage bucket.
2. **Potential impact:** Arbitrary file overwrite/read on the server or header injection in `Content-Disposition`.
3. **Security control:** Uploaded filenames are sanitized purely for display metadata (`sanitize_filename`), storage keys are randomly generated UUID paths (`docs/<owner_id>/<uuid>.bin`), local storage resolves and verifies `is_relative_to(local_root)`, and `Content-Disposition` uses RFC 5987 encoding.
4. **Backend implementation:** `sanitize_filename` & `build_content_disposition` (`backend/app/security/file_validation.py`), `StorageService.generate_storage_path` & `_resolve_local_path` (`backend/app/services/storage_service.py`).
5. **Test proving control works:** `test_malicious_uploads_oversized_and_path_traversal` uploads `../../etc/passwd.pdf` and verifies `/`, `\`, and `..` are stripped from stored metadata while the storage key remains opaque.
6. **Remaining limitations:** None known for storage key generation; filename sanitization strips special characters into underscores, which slightly alters unusual punctuation in display names.

---

## 9. Malicious File Uploads

1. **Attack scenario:** An attacker uploads an executable (`.exe`/PE header), script, zip bomb, or oversized payload disguised with a `.pdf`, `.docx`, or `.txt` extension.
2. **Potential impact:** Storage exhaustion, denial of service, or malware distribution to recipients.
3. **Security control:** Strict byte-cap enforcement (`MAX_UPLOAD_BYTES + 1` bounded read), magic-byte signature verification for PDF/PNG/JPEG/GIF/WEBP, structural OOXML ZIP validation + uncompressed size cap for DOCX, and strict UTF-8/control-byte validation for `.txt`.
4. **Backend implementation:** `upload_document_route` (`backend/app/api/routes/documents.py`) and `detect_and_validate_content` (`backend/app/security/file_validation.py`).
5. **Test proving control works:** `test_malicious_uploads_oversized_and_path_traversal` and `test_docx_txt_validation_and_malformed_requests` prove spoofed PDFs, binary `.txt` files, invalid ZIP `.docx` files, and oversized uploads fail with `400`/`413`.
6. **Remaining limitations:** TrustVault validates file formats structurally rather than running a full antivirus/malware engine (e.g., ClamAV) against valid PDFs containing malicious macros or embedded exploits.

---

## 10. Public Storage Exposure

1. **Attack scenario:** An attacker attempts to guess a Supabase Storage object URL or read a stored file URL from network traffic or API responses to bypass authentication.
2. **Potential impact:** Direct unauthenticated download of private documents from cloud object storage.
3. **Security control:** Supabase bucket `trustvault-documents` is strictly private (`public: false`), `SUPABASE_SERVICE_ROLE_KEY` exists only in backend environment variables, no signed URLs are generated, and `storage_path` is omitted from all API response schemas.
4. **Backend implementation:** `StorageService` (`backend/app/services/storage_service.py`) streams bytes only through authenticated FastAPI endpoints (`preview_document` and `download_document`), and `check_health` explicitly fails if a Supabase bucket is configured as `public: true`.
5. **Test proving control works:** `test_g1_server_side_authorization` asserts `storage_path` is absent from API responses and unauthenticated streaming requests return `401`.
6. **Remaining limitations:** In production, an administrator with access to the Supabase dashboard could manually toggle the bucket to public unless restricted by infrastructure policy/IaC.

---

## 11. Unauthorized Downloads

1. **Attack scenario:** A recipient granted `VIEW` permission inspects the frontend network tab, copies the document ID, and calls `GET /api/documents/{id}/download` directly via `curl` or browser address bar.
2. **Potential impact:** Exfiltration of view-only confidential documents.
3. **Security control:** Separate `/preview` and `/download` endpoints that independently query `DocumentShare.permission` in PostgreSQL; `/download` strictly requires ownership or `permission == "download"`.
4. **Backend implementation:** `authorize_document_access(..., required_permission="download")` in `backend/app/services/document_service.py` returns HTTP `403` when `share.permission == "view"`.
5. **Test proving control works:** `test_g3_view_vs_download_permission_enforcement` verifies Bob (`view`) succeeds on `/preview` (`200`) and fails on `/download` (`403`), then succeeds on `/download` (`200`) after Alice upgrades him to `download`.
6. **Remaining limitations:** Any user who can visually view a document on their screen can still take a photograph, screenshot, or copy visible text; technical DRM cannot prevent analog capture.

---

## 12. Stale Access After Revocation

1. **Attack scenario:** A recipient opens a document, Alice revokes their access, and the recipient refreshes the browser, hits browser cache, or replays the previously working `/preview` or `/download` API URL.
2. **Potential impact:** Continued access to confidential documents after trust has been withdrawn.
3. **Security control:** Zero authorization caching, zero long-lived signed URLs or share bearer tokens, live PostgreSQL query (`is_active = true AND revoked_at IS NULL`) on every request, and `Cache-Control: no-store, no-cache, must-revalidate, private` headers on all file responses.
4. **Backend implementation:** `revoke_share` and `authorize_document_access` (`backend/app/services/document_service.py`) and `Cache-Control` headers in `backend/app/api/routes/documents.py`.
5. **Test proving control works:** `test_g2_immediate_revocation` confirms Bob's `/preview` and `/download` succeed (`200`, with `no-store` header) before revocation and immediately return `403` on the exact same URLs after revocation.
6. **Remaining limitations:** A file already downloaded to a recipient's local disk while they legitimately held `DOWNLOAD` permission cannot be remotely deleted from their device.

---

## 13. Audit Log Manipulation

1. **Attack scenario:** A compromised application instance or rogue insider attempts to `UPDATE` or `DELETE` rows in `audit_logs` to erase evidence of unauthorized viewing or sharing.
2. **Potential impact:** Loss of forensic accountability and undetected security breaches.
3. **Security control:** SHA-256 hash chaining (`previous_hash` + canonicalized event payload -> `entry_hash`), append-only database triggers blocking all `UPDATE` and `DELETE` statements on `audit_logs`, absence of any update/delete API endpoints, and a verification service (`/api/audit/verify`).
4. **Backend implementation:** `migrations/versions/0001_initial_schema.py` (`trg_audit_logs_immutable` on PostgreSQL; `trg_audit_logs_no_update`/`no_delete` on SQLite) and `backend/app/services/audit_service.py`.
5. **Test proving control works:** `test_g5_tamper_evident_audit_trail_and_db_triggers` executes raw SQL `UPDATE` and `DELETE` against `audit_logs` (both fail via DB triggers) and verifies `verify_audit_entries` detects tampering on a modified test copy.
6. **Remaining limitations:** **Honest limit of a database hash chain:** A database administrator (DBA) with unrestricted PostgreSQL superuser privileges can disable triggers (`ALTER TABLE ... DISABLE TRIGGER`), rewrite all rows, and recompute the entire hash chain from genesis. Stronger guarantees require **external anchoring** (periodically publishing the latest `entry_hash` + sequence ID to an external append-only store, WORM object lock bucket, or separate logging account) and restricted least-privilege application DB roles (`REVOKE UPDATE, DELETE ON audit_logs FROM app_role`).

---

## 14. Duplicate Audit Events

1. **Attack scenario:** A user double-clicks "Share" or "Revoke", or sends concurrent HTTP requests hoping to corrupt the audit chain or inflate/fork audit entries.
2. **Potential impact:** Forked `previous_hash` links breaking chain verification, or misleading duplicate audit records.
3. **Security control:** Partial unique index `uq_active_document_share` on `(document_id, recipient_id) WHERE is_active = true`, atomic conditional `UPDATE ... WHERE is_active = true` / `WHERE is_deleted = false` checking `rowcount == 1`, and transaction-level chain serialization (`pg_advisory_xact_lock` on PostgreSQL; `_sqlite_chain_lock` on SQLite).
4. **Backend implementation:** `DocumentShare` model (`backend/app/models/share.py`), `revoke_share` & `delete_document` (`backend/app/services/document_service.py`), and `record_audit_event` (`backend/app/services/audit_service.py`).
5. **Test proving control works:** `test_duplicate_submissions_and_concurrent_audit_chain` proves duplicate shares/revokes return `409` with exactly 1 audit event each, and 12 concurrent audit writes across 6 threads produce an unbroken, valid hash chain.
6. **Remaining limitations:** On a multi-worker SQLite setup (not used in production), cross-process locking would rely on SQLite file locks; production uses PostgreSQL `pg_advisory_xact_lock` which safely serializes across all workers and instances.

---

## 15. Administrator Privilege Abuse

1. **Attack scenario:** A malicious or compromised administrator tries to silently read private user documents, deactivate themselves, or erase audit logs of their own actions.
2. **Potential impact:** Privacy breach of confidential user files or silent administrative sabotage.
3. **Security control:** Administrators have governance access (user activation/deactivation, document metadata moderation/deletion, full audit log inspection) but `authorize_document_access` does **not** grant admins bypass access to preview or download private documents they do not own and were not shared with; every admin mutation logs an `ADMIN_ACTION` or `DELETE` audit event; admins cannot deactivate themselves.
4. **Backend implementation:** `authorize_document_access` (`backend/app/services/document_service.py`), `admin.py` (`backend/app/api/routes/admin.py`).
5. **Test proving control works:** `test_csrf_protection_and_unauthorized_audit_and_admin_access` verifies admin governance and audit visibility; `test_admin_deactivation_immediately_revokes_user_sessions` verifies user deactivation is audited and takes effect immediately.
6. **Remaining limitations:** An admin with access to the cloud hosting provider (Render/Supabase console) could still read environment secrets or raw database/storage objects outside the application layer; operational separation of duties and external log shipping are required in enterprise deployments.
