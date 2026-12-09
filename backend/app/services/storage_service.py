"""Private document storage abstraction supporting local disk and Supabase Storage."""

import uuid
from collections.abc import Iterator
from pathlib import Path
import httpx

from app.core.config import Settings, get_settings


class StorageError(RuntimeError):
    """Raised when private storage operations fail."""


class StorageService:
    """Private object storage client kept strictly server-side."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.backend = self.settings.STORAGE_BACKEND.strip().lower()
        self.local_root = Path(self.settings.LOCAL_STORAGE_DIR).resolve()
        if self.backend == "local":
            self.local_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def generate_storage_path(owner_id: uuid.UUID) -> str:
        """Generate an opaque random storage key without using any client-supplied filename."""
        return f"docs/{owner_id}/{uuid.uuid4().hex}.bin"

    def _resolve_local_path(self, storage_path: str) -> Path:
        candidate = (self.local_root / storage_path).resolve()
        if not candidate.is_relative_to(self.local_root):
            raise StorageError("Invalid storage path traversal attempt.")
        return candidate

    def _supabase_headers(self, content_type: str | None = None) -> dict[str, str]:
        key = self.settings.SUPABASE_SERVICE_ROLE_KEY
        if not self.settings.SUPABASE_URL or not key:
            raise StorageError("Supabase storage credentials are not configured.")
        headers = {
            "Authorization": f"Bearer {key}",
            "apikey": key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def upload_bytes(self, storage_path: str, content: bytes, mime_type: str) -> None:
        """Upload raw document bytes into the private storage backend."""
        if self.backend == "local":
            target = self._resolve_local_path(storage_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            return

        if self.backend == "supabase":
            url = (
                f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/"
                f"{self.settings.SUPABASE_STORAGE_BUCKET}/{storage_path}"
            )
            headers = self._supabase_headers(content_type=mime_type)
            headers["x-upsert"] = "false"
            try:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.post(url, content=content, headers=headers)
                if resp.status_code >= 400:
                    raise StorageError(f"Supabase upload failed with status {resp.status_code}")
            except httpx.HTTPError as exc:
                raise StorageError("Failed to connect to private storage.") from exc
            return

        raise StorageError(f"Unsupported storage backend: {self.backend}")

    def stream_bytes(self, storage_path: str, chunk_size: int = 65536) -> Iterator[bytes]:
        """Stream private document bytes through FastAPI without exposing storage URLs."""
        if self.backend == "local":
            target = self._resolve_local_path(storage_path)
            if not target.is_file():
                raise StorageError("Stored object not found.")

            def _local_iter() -> Iterator[bytes]:
                with target.open("rb") as fh:
                    while True:
                        chunk = fh.read(chunk_size)
                        if not chunk:
                            break
                        yield chunk

            return _local_iter()

        if self.backend == "supabase":
            url = (
                f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/"
                f"{self.settings.SUPABASE_STORAGE_BUCKET}/{storage_path}"
            )
            headers = self._supabase_headers()

            def _supabase_iter() -> Iterator[bytes]:
                try:
                    with httpx.Client(timeout=60.0) as client:
                        with client.stream("GET", url, headers=headers) as resp:
                            if resp.status_code >= 400:
                                raise StorageError(
                                    f"Supabase download failed with status {resp.status_code}"
                                )
                            for chunk in resp.iter_bytes(chunk_size=chunk_size):
                                if chunk:
                                    yield chunk
                except httpx.HTTPError as exc:
                    raise StorageError("Failed to stream object from private storage.") from exc

            return _supabase_iter()

        raise StorageError(f"Unsupported storage backend: {self.backend}")

    def read_bytes(self, storage_path: str) -> bytes:
        """Verify and read all bytes from private storage (used for existence checks/tests)."""
        return b"".join(self.stream_bytes(storage_path))

    def delete_object(self, storage_path: str) -> None:
        """Remove an object from private storage."""
        if self.backend == "local":
            target = self._resolve_local_path(storage_path)
            if target.exists():
                target.unlink()
            return

        if self.backend == "supabase":
            url = (
                f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/"
                f"{self.settings.SUPABASE_STORAGE_BUCKET}"
            )
            headers = self._supabase_headers(content_type="application/json")
            try:
                with httpx.Client(timeout=20.0) as client:
                    resp = client.request("DELETE", url, json={"prefixes": [storage_path]}, headers=headers)
                if resp.status_code >= 400 and resp.status_code != 404:
                    raise StorageError(f"Supabase delete failed with status {resp.status_code}")
            except httpx.HTTPError as exc:
                raise StorageError("Failed to delete object from private storage.") from exc
            return

        raise StorageError(f"Unsupported storage backend: {self.backend}")

    def check_health(self) -> tuple[bool, str]:
        """Verify storage backend connectivity without modifying objects."""
        if self.backend == "local":
            self.local_root.mkdir(parents=True, exist_ok=True)
            return True, "local-storage-ready"

        if self.backend == "supabase":
            url = (
                f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/bucket/"
                f"{self.settings.SUPABASE_STORAGE_BUCKET}"
            )
            try:
                headers = self._supabase_headers()
                with httpx.Client(timeout=10.0) as client:
                    resp = client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("public") is True:
                        return False, "bucket-must-not-be-public"
                    return True, "supabase-private-bucket-ready"
                return False, f"supabase-bucket-status-{resp.status_code}"
            except Exception as exc:  # noqa: BLE001
                return False, f"supabase-error: {exc.__class__.__name__}"

        return False, f"unknown-backend-{self.backend}"
