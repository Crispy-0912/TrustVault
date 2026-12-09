# TrustVault Automated Security Test Report

- **Command executed:** `backend\.venv\Scripts\pytest.exe backend\tests -v --tb=short --junitxml=docs\junit-report.xml`
- **Date (UTC):** 2026-12-09
- **Result:** **13 passed, 0 failed** in `71.95s`
- **Machine-readable report:** [junit-report.xml](junit-report.xml)

## Executed Test Cases

| Test Function | Security Gate / Scope | Status |
|---|---|---|
| `test_g1_server_side_authorization` | G1 — Unauthenticated rejection, Bob/Charlie blocked (`403`), guessed UUID returns `404`, no `storage_path` leaked | PASSED |
| `test_g2_immediate_revocation` | G2 — Live access before revoke, immediate `403` on same preview/download URLs after revoke, `Cache-Control: no-store` | PASSED |
| `test_g3_view_vs_download_permission_enforcement` | G3 — `VIEW` recipient previews inline (`200`) and gets `403` on `/download`; succeeds after upgrade to `DOWNLOAD` | PASSED |
| `test_g4_owner_only_operations` | G4 — `DOWNLOAD` recipient blocked (`403`) from share, patch, revoke, delete; owner succeeds | PASSED |
| `test_g5_tamper_evident_audit_trail_and_db_triggers` | G5 — Exact 1-to-1 audit logging, DB triggers reject `UPDATE`/`DELETE`, SHA-256 chain verifies & detects tampered copy | PASSED |
| `test_sessions_expiration_logout_and_forged_cookie` | Auth — Forged cookies, logged-out sessions, and expired sessions all rejected (`401`) | PASSED |
| `test_login_rate_limiting_and_no_public_admin_escalation` | Auth — Public register ignores `role: "admin"`, login returns `429` + `Retry-After` after 5 failures | PASSED |
| `test_malicious_uploads_oversized_and_path_traversal` | Upload — Spoofed PDF script rejected (`400`), oversized upload rejected (`413`), traversal filenames sanitized | PASSED |
| `test_deleted_document_inaccessible_and_audit_preserved` | Delete — Deleted doc returns `404`, private storage object removed, audit history preserved | PASSED |
| `test_csrf_protection_and_unauthorized_audit_and_admin_access` | CSRF & RBAC — Missing/bad `X-CSRF-Token` returns `403`, recipient barred from owner audit logs, non-admins barred (`403`) | PASSED |
| `test_duplicate_submissions_and_concurrent_audit_chain` | Concurrency — Duplicate shares/revokes return `409` with 1 audit entry; 12 concurrent appends preserve valid hash chain | PASSED |
| `test_docx_txt_validation_and_malformed_requests` | Validation — Valid `.txt`/`.docx` accepted, disguised binary `.txt` and invalid ZIP `.docx` rejected (`400`), bad UUID `422` | PASSED |
| `test_admin_deactivation_immediately_revokes_user_sessions` | Admin — Deactivating user logs `ADMIN_ACTION` and immediately invalidates active sessions (`401`) | PASSED |
