"""Pydantic schemas for audit logs and admin views."""

import uuid
from datetime import datetime
from typing import Any
from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: int
    actor_id: uuid.UUID | None
    actor_email: str | None = None
    actor_name: str | None = None
    action: str
    document_id: uuid.UUID | None
    document_filename: str | None = None
    target_user_id: uuid.UUID | None
    target_user_email: str | None = None
    target_user_name: str | None = None
    timestamp: datetime
    metadata: dict[str, Any]
    previous_hash: str
    entry_hash: str


class AuditVerificationOut(BaseModel):
    valid: bool
    total_entries: int
    verified_entries: int
    broken_entry_id: int | None = None
    reason: str | None = None


class DashboardSummaryOut(BaseModel):
    owned_documents_count: int
    shared_by_me_count: int
    shared_with_me_count: int
    recent_activities: list[AuditLogOut]


class AdminStatsOut(BaseModel):
    total_users: int
    active_users: int
    total_documents: int
    active_shares: int
    total_audit_logs: int
    chain_valid: bool


class AdminUserStatusRequest(BaseModel):
    is_active: bool


class AdminDocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int
    owner_id: uuid.UUID
    owner_email: str
    owner_name: str
    active_shares_count: int
    is_deleted: bool
    created_at: datetime
