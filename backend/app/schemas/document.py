"""Pydantic schemas for documents and sharing."""

import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int
    created_at: datetime
    updated_at: datetime
    recipient_count: int = 0
    is_shared: bool = False


class SharedDocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int
    owner_id: uuid.UUID
    owner_name: str
    owner_email: str
    permission: Literal["view", "download"]
    shared_at: datetime


class ShareCreateRequest(BaseModel):
    recipient_email: EmailStr
    permission: Literal["view", "download"] = Field(...)


class ShareUpdateRequest(BaseModel):
    permission: Literal["view", "download"] = Field(...)


class ShareOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    owner_id: uuid.UUID
    recipient_id: uuid.UUID
    recipient_name: str
    recipient_email: str
    permission: Literal["view", "download"]
    is_active: bool
    created_at: datetime
    revoked_at: datetime | None = None


class DocumentDetailOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int
    owner_id: uuid.UUID
    owner_name: str
    owner_email: str
    is_owner: bool
    permission: Literal["view", "download"]
    created_at: datetime
    updated_at: datetime
