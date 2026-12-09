"""Comprehensive automated security test suite covering G1-G5 and edge cases."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models.audit_log import AuditLog
from app.models.session import UserSession
from app.services.audit_service import record_audit_event, verify_audit_entries, verify_full_audit_chain

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
SAMPLE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"


def _upload_sample_pdf(user_client, filename="confidential.pdf", content=SAMPLE_PDF):
    resp = user_client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# G1 — Server-side authorization
# ---------------------------------------------------------------------------
def test_g1_server_side_authorization(actors):
    alice = actors["alice"]
    bob = actors["bob"]
    charlie = actors["charlie"]
    anon = actors["anon"]

    doc = _upload_sample_pdf(alice, "alice_secret.pdf")
    doc_id = doc["id"]

    # Ensure private storage path or credentials are never exposed in API payloads
    assert "storage_path" not in doc

    # Unauthenticated requests fail
    assert anon.get(f"/api/documents/{doc_id}").status_code == 401
    assert anon.get(f"/api/documents/{doc_id}/preview").status_code == 401
    assert anon.get(f"/api/documents/{doc_id}/download").status_code == 401

    # Bob and Charlie cannot access Alice's private document
    for unauthorized in (bob, charlie):
        assert unauthorized.get(f"/api/documents/{doc_id}").status_code == 403
        assert unauthorized.get(f"/api/documents/{doc_id}/preview").status_code == 403
        assert unauthorized.get(f"/api/documents/{doc_id}/download").status_code == 403
        assert unauthorized.get(f"/api/documents/{doc_id}/shares").status_code == 403

    # Guessed UUID fails
    guessed_id = str(uuid.uuid4())
    assert bob.get(f"/api/documents/{guessed_id}/preview").status_code == 404
    assert charlie.get(f"/api/documents/{guessed_id}/download").status_code == 404


# ---------------------------------------------------------------------------
# G2 — Immediate revocation
# ---------------------------------------------------------------------------
def test_g2_immediate_revocation(actors):
    alice = actors["alice"]
    bob = actors["bob"]

    doc = _upload_sample_pdf(alice, "roadmap.pdf")
    doc_id = doc["id"]

    share_resp = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "download"},
    )
    assert share_resp.status_code == 201, share_resp.text
    share_id = share_resp.json()["id"]

    # Bob successfully opens & downloads before revocation
    preview_url = f"/api/documents/{doc_id}/preview"
    download_url = f"/api/documents/{doc_id}/download"
    prev_ok = bob.get(preview_url)
    assert prev_ok.status_code == 200
    assert prev_ok.content == SAMPLE_PDF
    assert "no-store" in prev_ok.headers.get("cache-control", "")

    dl_ok = bob.get(download_url)
    assert dl_ok.status_code == 200
    assert dl_ok.content == SAMPLE_PDF

    # Alice immediately revokes Bob's access
    rev_resp = alice.post(f"/api/documents/{doc_id}/shares/{share_id}/revoke")
    assert rev_resp.status_code == 200
    assert rev_resp.json()["is_active"] is False
    assert rev_resp.json()["revoked_at"] is not None

    # Bob's subsequent attempts on the exact same URLs fail immediately
    assert bob.get(preview_url).status_code == 403
    assert bob.get(download_url).status_code == 403
    assert bob.get(f"/api/documents/{doc_id}").status_code == 403


# ---------------------------------------------------------------------------
# G3 — Permission enforcement (VIEW vs DOWNLOAD)
# ---------------------------------------------------------------------------
def test_g3_view_vs_download_permission_enforcement(actors):
    alice = actors["alice"]
    bob = actors["bob"]

    doc = _upload_sample_pdf(alice, "contract.pdf")
    doc_id = doc["id"]

    share_resp = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "view"},
    )
    assert share_resp.status_code == 201
    share_id = share_resp.json()["id"]

    # Bob can preview
    prev_resp = bob.get(f"/api/documents/{doc_id}/preview")
    assert prev_resp.status_code == 200
    assert prev_resp.content == SAMPLE_PDF
    assert "inline" in prev_resp.headers.get("content-disposition", "")

    # Bob calling download directly MUST get HTTP 403
    dl_blocked = bob.get(f"/api/documents/{doc_id}/download")
    assert dl_blocked.status_code == 403

    # Alice upgrades Bob to DOWNLOAD
    patch_resp = alice.patch(
        f"/api/documents/{doc_id}/shares/{share_id}",
        json={"permission": "download"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["permission"] == "download"

    # Bob can now download
    dl_ok = bob.get(f"/api/documents/{doc_id}/download")
    assert dl_ok.status_code == 200
    assert dl_ok.content == SAMPLE_PDF
    assert "attachment" in dl_ok.headers.get("content-disposition", "")


# ---------------------------------------------------------------------------
# G4 — Owner-only operations
# ---------------------------------------------------------------------------
def test_g4_owner_only_operations(actors):
    alice = actors["alice"]
    bob = actors["bob"]
    charlie = actors["charlie"]

    doc = _upload_sample_pdf(alice, "board_deck.pdf")
    doc_id = doc["id"]

    # Give Bob DOWNLOAD permission — Bob is still NOT an owner!
    share_resp = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "download"},
    )
    assert share_resp.status_code == 201
    bob_share_id = share_resp.json()["id"]

    # Bob cannot share with Charlie, modify permissions, revoke, or delete
    assert (
        bob.post(
            f"/api/documents/{doc_id}/shares",
            json={"recipient_email": charlie.email, "permission": "view"},
        ).status_code
        == 403
    )
    assert (
        bob.patch(
            f"/api/documents/{doc_id}/shares/{bob_share_id}",
            json={"permission": "view"},
        ).status_code
        == 403
    )
    assert (
        bob.post(f"/api/documents/{doc_id}/shares/{bob_share_id}/revoke").status_code
        == 403
    )
    assert bob.delete(f"/api/documents/{doc_id}").status_code == 403

    # Alice can perform all owner operations cleanly
    charlie_share = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": charlie.email, "permission": "view"},
    )
    assert charlie_share.status_code == 201
    assert alice.post(
        f"/api/documents/{doc_id}/shares/{charlie_share.json()['id']}/revoke"
    ).status_code == 200
    assert alice.delete(f"/api/documents/{doc_id}").status_code == 200


# ---------------------------------------------------------------------------
# G5 — Tamper-evident audit trail & DB immutability triggers
# ---------------------------------------------------------------------------
def test_g5_tamper_evident_audit_trail_and_db_triggers(actors):
    alice = actors["alice"]
    bob = actors["bob"]
    SessionLocal = actors["SessionLocal"]

    doc = _upload_sample_pdf(alice, "audit_test.pdf")
    doc_id = doc["id"]

    share_resp = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "download"},
    )
    share_id = share_resp.json()["id"]

    assert bob.get(f"/api/documents/{doc_id}/preview").status_code == 200
    assert bob.get(f"/api/documents/{doc_id}/download").status_code == 200
    assert alice.post(f"/api/documents/{doc_id}/shares/{share_id}/revoke").status_code == 200

    # Verify each document operation recorded exactly once
    db = SessionLocal()
    try:
        doc_uuid = uuid.UUID(doc_id)
        entries = (
            db.query(AuditLog)
            .filter(AuditLog.document_id == doc_uuid)
            .order_by(AuditLog.id.asc())
            .all()
        )
        actions = [e.action for e in entries]
        assert actions == ["UPLOAD", "SHARE", "VIEW", "DOWNLOAD", "REVOKE"]

        # Verify full chain via service & API
        chain_report = verify_full_audit_chain(db)
        assert chain_report["valid"] is True
        assert chain_report["broken_entry_id"] is None

        # Attempt UPDATE on audit_logs -> must fail via database trigger
        first_id = entries[0].id
        try:
            db.execute(
                text("UPDATE audit_logs SET action = 'DELETE' WHERE id = :id"),
                {"id": first_id},
            )
            db.commit()
            assert False, "UPDATE on audit_logs should have been blocked by trigger!"
        except DBAPIError:
            db.rollback()

        # Attempt DELETE on audit_logs -> must fail via database trigger
        try:
            db.execute(
                text("DELETE FROM audit_logs WHERE id = :id"),
                {"id": first_id},
            )
            db.commit()
            assert False, "DELETE on audit_logs should have been blocked by trigger!"
        except DBAPIError:
            db.rollback()

        # Modify an in-memory test copy and confirm tampering detection catches it
        all_entries = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
        copied = [
            {
                "id": e.id,
                "actor_id": e.actor_id,
                "action": e.action,
                "document_id": e.document_id,
                "target_user_id": e.target_user_id,
                "timestamp": e.timestamp,
                "metadata": dict(e.metadata_json),
                "previous_hash": e.previous_hash,
                "entry_hash": e.entry_hash,
            }
            for e in all_entries
        ]
        assert verify_audit_entries(copied)["valid"] is True

        # Tamper with one entry's action
        copied[-1]["action"] = "TAMPERED_ACTION"
        tampered_report = verify_audit_entries(copied)
        assert tampered_report["valid"] is False
        assert tampered_report["broken_entry_id"] == copied[-1]["id"]
        assert tampered_report["reason"] == "entry_hash_mismatch"
    finally:
        db.close()

    verify_api = alice.get("/api/audit/verify")
    assert verify_api.status_code == 200
    assert verify_api.json()["valid"] is True


# ---------------------------------------------------------------------------
# Additional Security Hardening Tests (Part 13)
# ---------------------------------------------------------------------------
def test_sessions_expiration_logout_and_forged_cookie(actors):
    alice = actors["alice"]
    SessionLocal = actors["SessionLocal"]
    app = actors["app"]

    assert alice.get("/api/auth/me").status_code == 200

    # Forged session cookie fails
    from fastapi.testclient import TestClient

    forged = TestClient(app)
    forged.cookies.set("trustvault_session", "forged-random-token-value")
    assert forged.get("/api/auth/me").status_code == 401

    # Logout invalidates session
    assert alice.post("/api/auth/logout").status_code == 200
    assert alice.get("/api/auth/me").status_code == 401

    # Expired session rejected
    alice_relogin = actors["alice"]
    re_resp = alice_relogin.client.post(
        "/api/auth/login",
        json={"email": alice.email, "password": alice.password},
    )
    assert re_resp.status_code == 200
    db = SessionLocal()
    try:
        sess = (
            db.query(UserSession)
            .filter(UserSession.user_id == uuid.UUID(alice.user_id), UserSession.revoked_at.is_(None))
            .order_by(UserSession.created_at.desc())
            .first()
        )
        sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    assert alice.get("/api/auth/me").status_code == 401


def test_login_rate_limiting_and_no_public_admin_escalation(actors):
    anon = actors["anon"]

    # Attempt to register with role='admin' -> server ignores/rejects privilege escalation
    reg = anon.post(
        "/api/auth/register",
        json={
            "name": "Mallory",
            "email": "mallory@example.com",
            "password": "MalloryPass123!",
            "role": "admin",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "user"

    # Trigger login rate limit (5 failures -> 6th returns 429)
    for _ in range(5):
        r = anon.post(
            "/api/auth/login",
            json={"email": "mallory@example.com", "password": "WrongPassword99"},
        )
        assert r.status_code == 401

    blocked = anon.post(
        "/api/auth/login",
        json={"email": "mallory@example.com", "password": "MalloryPass123!"},
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


def test_malicious_uploads_oversized_and_path_traversal(actors):
    alice = actors["alice"]

    # 1. Spoofed HTML script disguised as .pdf -> rejected by magic byte check
    bad_pdf = alice.post(
        "/api/documents/upload",
        files={"file": ("evil.pdf", b"<script>alert(1)</script>", "application/pdf")},
    )
    assert bad_pdf.status_code == 400

    # 2. Oversized file (> 1 MB test limit) -> 413
    oversized = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 50))
    too_big = alice.post(
        "/api/documents/upload",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert too_big.status_code == 413

    # 3. Path traversal filename sanitized safely
    traversal = _upload_sample_pdf(alice, "../../etc/passwd.pdf")
    assert "/" not in traversal["original_filename"]
    assert "\\" not in traversal["original_filename"]
    assert ".." not in traversal["original_filename"]


def test_deleted_document_inaccessible_and_audit_preserved(actors):
    alice = actors["alice"]
    bob = actors["bob"]
    SessionLocal = actors["SessionLocal"]
    storage_dir = actors["storage_dir"]

    doc = _upload_sample_pdf(alice, "ephemeral.pdf")
    doc_id = doc["id"]
    alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "download"},
    )

    assert bob.get(f"/api/documents/{doc_id}/preview").status_code == 200
    assert alice.delete(f"/api/documents/{doc_id}").status_code == 200

    # Deleted document returns 404 to everyone
    assert alice.get(f"/api/documents/{doc_id}/preview").status_code == 404
    assert bob.get(f"/api/documents/{doc_id}/preview").status_code == 404
    assert bob.get(f"/api/documents/{doc_id}/download").status_code == 404

    # Underlying stored file is deleted from private storage
    remaining_files = [p for p in storage_dir.rglob("*") if p.is_file()]
    assert len(remaining_files) == 0

    # Audit history remains intact
    db = SessionLocal()
    try:
        actions = [
            e.action
            for e in db.query(AuditLog)
            .filter(AuditLog.document_id == uuid.UUID(doc_id))
            .order_by(AuditLog.id.asc())
            .all()
        ]
        assert actions == ["UPLOAD", "SHARE", "VIEW", "DELETE"]
    finally:
        db.close()


def test_csrf_protection_and_unauthorized_audit_and_admin_access(actors):
    alice = actors["alice"]
    bob = actors["bob"]
    admin = actors["admin"]

    doc = _upload_sample_pdf(alice, "csrf_test.pdf")
    doc_id = doc["id"]

    # State-changing request without CSRF header MUST fail with 403
    no_csrf = alice.client.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "view"},
    )
    assert no_csrf.status_code == 403

    # Wrong CSRF header MUST fail with 403
    bad_csrf = alice.client.post(
        f"/api/documents/{doc_id}/shares",
        headers={"X-CSRF-Token": "wrong-token"},
        json={"recipient_email": bob.email, "permission": "view"},
    )
    assert bad_csrf.status_code == 403

    # Share legitimately and have Bob view it
    assert (
        alice.post(
            f"/api/documents/{doc_id}/shares",
            json={"recipient_email": bob.email, "permission": "view"},
        ).status_code
        == 201
    )
    assert bob.get(f"/api/documents/{doc_id}/preview").status_code == 200

    # Alice (owner) sees Bob's VIEW on her document in her audit logs
    alice_logs = alice.get("/api/audit/logs").json()
    assert any(
        entry["document_id"] == doc_id and entry["action"] == "VIEW"
        for entry in alice_logs
    )

    # Bob (recipient) MUST NOT see Alice's document audit logs
    bob_logs = bob.get("/api/audit/logs").json()
    assert not any(entry["document_id"] == doc_id for entry in bob_logs)

    # Non-admins cannot access admin routes
    assert bob.get("/api/admin/stats").status_code == 403
    assert alice.get("/api/admin/users").status_code == 403

    # Admin can access governance stats and all audit logs
    assert admin.get("/api/admin/stats").status_code == 200
    admin_logs = admin.get("/api/audit/logs", params={"scope": "all"}).json()
    assert any(entry["document_id"] == doc_id for entry in admin_logs)


def test_duplicate_submissions_and_concurrent_audit_chain(actors):
    alice = actors["alice"]
    bob = actors["bob"]
    SessionLocal = actors["SessionLocal"]

    doc = _upload_sample_pdf(alice, "concurrency.pdf")
    doc_id = doc["id"]

    # Duplicate share submission returns 409 and creates only ONE SHARE audit event
    first = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "view"},
    )
    assert first.status_code == 201
    share_id = first.json()["id"]

    duplicate = alice.post(
        f"/api/documents/{doc_id}/shares",
        json={"recipient_email": bob.email, "permission": "view"},
    )
    assert duplicate.status_code == 409

    # Duplicate revoke returns 409 and creates only ONE REVOKE audit event
    rev1 = alice.post(f"/api/documents/{doc_id}/shares/{share_id}/revoke")
    assert rev1.status_code == 200
    rev2 = alice.post(f"/api/documents/{doc_id}/shares/{share_id}/revoke")
    assert rev2.status_code == 409

    # Concurrent audit appends maintain a valid un-forked hash chain
    def _worker(idx: int):
        db = SessionLocal()
        try:
            record_audit_event(
                db,
                actor_id=uuid.UUID(alice.user_id),
                action="VIEW",
                document_id=uuid.UUID(doc_id),
                metadata={"worker": idx},
            )
            db.commit()
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(_worker, range(12)))

    db = SessionLocal()
    try:
        report = verify_full_audit_chain(db)
        assert report["valid"] is True
        share_events = (
            db.query(AuditLog)
            .filter(AuditLog.document_id == uuid.UUID(doc_id), AuditLog.action == "SHARE")
            .count()
        )
        revoke_events = (
            db.query(AuditLog)
            .filter(AuditLog.document_id == uuid.UUID(doc_id), AuditLog.action == "REVOKE")
            .count()
        )
        assert share_events == 1
        assert revoke_events == 1
    finally:
        db.close()


def test_docx_txt_validation_and_malformed_requests(actors):
    import io
    import zipfile

    alice = actors["alice"]

    # Valid UTF-8 .txt succeeds
    txt_resp = alice.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"Quarterly security notes\nLine 2", "text/plain")},
    )
    assert txt_resp.status_code == 201
    assert txt_resp.json()["mime_type"] == "text/plain"

    # Binary content disguised as .txt fails
    bad_txt = alice.post(
        "/api/documents/upload",
        files={"file": ("payload.txt", b"MZ\x90\x00\x03\x00\x00\x00", "text/plain")},
    )
    assert bad_txt.status_code == 400

    # Valid minimal DOCX zip structure succeeds
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document></w:document>")
    docx_resp = alice.post(
        "/api/documents/upload",
        files={
            "file": (
                "spec.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_resp.status_code == 201
    assert (
        docx_resp.json()["mime_type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    # Arbitrary ZIP renamed to .docx without word/ folder fails
    bad_zip_buf = io.BytesIO()
    with zipfile.ZipFile(bad_zip_buf, "w") as zf:
        zf.writestr("random.txt", "not a docx")
    bad_docx = alice.post(
        "/api/documents/upload",
        files={"file": ("fake.docx", bad_zip_buf.getvalue(), "application/octet-stream")},
    )
    assert bad_docx.status_code == 400

    # Malformed UUID path parameter returns 422 cleanly
    assert alice.get("/api/documents/not-a-valid-uuid/preview").status_code == 422


def test_admin_deactivation_immediately_revokes_user_sessions(actors):
    alice = actors["alice"]
    admin = actors["admin"]

    assert alice.get("/api/auth/me").status_code == 200

    disable_resp = admin.patch(
        f"/api/admin/users/{alice.user_id}/status",
        json={"is_active": False},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_active"] is False

    # Alice's existing session is immediately invalidated
    assert alice.get("/api/auth/me").status_code == 401

