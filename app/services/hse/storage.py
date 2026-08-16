"""
PHEHSE 360 — ONE document/evidence storage engine.

Local-disk implementation under settings.UPLOAD_DIR (a mounted volume in
production). Filenames are UUID-randomized; the original name lives only in
DB metadata, so path traversal via upload names is impossible. Swappable
for S3-compatible storage by replacing save_file/open_file.
"""
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import settings

# Conservative allow-list for evidence/certificates.
ALLOWED_CONTENT_TYPES = {
    "image/jpeg", "image/png", "image/webp", "image/gif",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # xlsx
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # docx
    "text/csv",
    "text/plain",
}


def _upload_root() -> Path:
    root = Path(settings.UPLOAD_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


async def save_file(tenant_id: uuid.UUID, file: UploadFile) -> tuple[str, str, int]:
    """
    Persist an upload. Returns (storage_path, content_type, size_bytes).
    storage_path is relative to UPLOAD_DIR: '<tenant>/<uuid><ext>'.
    """
    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=422, detail=f"File type not allowed: {content_type}")

    data = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=422, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB limit"
        )

    ext = Path(file.filename or "").suffix.lower()[:10]
    rel = f"{tenant_id}/{uuid.uuid4().hex}{ext}"
    dest = _upload_root() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return rel, content_type, len(data)


def resolve_file(storage_path: str) -> Path:
    """Resolve a stored path safely inside UPLOAD_DIR."""
    root = _upload_root()
    dest = (root / storage_path).resolve()
    if not dest.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Invalid storage path")
    if not dest.is_file():
        raise HTTPException(status_code=404, detail="Stored file missing")
    return dest
