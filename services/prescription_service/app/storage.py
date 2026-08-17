"""
Private file storage for uploaded prescriptions.

Files live under PRESCRIPTION_STORAGE_DIR (a Docker volume mounted only into
this service's container - see docker-compose.yml), never under a path any
web server serves publicly, and never under a shared /media/ directory other
services can reach. Access is only ever through this service's authenticated
/download endpoint, which checks the requester is either the prescription's
owner or a PHARMACIST/ADMIN before streaming bytes back.

Malware scanning integration point: `scan_upload()` is a stub today (always
"clean") but is the seam a real AV/EDR integration (e.g. ClamAV over its
ICAP/TCP protocol) would plug into before a file is persisted.
"""
import os
import re
import uuid

STORAGE_DIR = os.getenv("PRESCRIPTION_STORAGE_DIR", "/data/prescriptions")

ALLOWED_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class UploadValidationError(Exception):
    pass


def validate_upload(content_type: str, size_bytes: int) -> str:
    """Returns the safe file extension, or raises UploadValidationError."""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise UploadValidationError(f"Unsupported file type: {content_type}. Allowed: PDF, JPG, PNG.")
    if size_bytes <= 0:
        raise UploadValidationError("Uploaded file is empty.")
    if size_bytes > MAX_FILE_SIZE_BYTES:
        raise UploadValidationError(f"File exceeds maximum size of {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB.")
    return ALLOWED_CONTENT_TYPES[content_type]


def scan_upload(content: bytes) -> bool:
    """Stub malware-scan integration point. Returns True if 'clean'.
    Wire a real scanner (e.g. ClamAV) in here before going to production -
    this is intentionally a seam, not a real scan."""
    return True


def generate_secure_filename(extension: str) -> str:
    # Never derive the on-disk filename from user input (no original filename,
    # no user-supplied path segments) - fully server-generated.
    safe_ext = re.sub(r"[^a-z0-9.]", "", extension.lower())
    return f"{uuid.uuid4().hex}{safe_ext}"


def save_file(stored_filename: str, content: bytes) -> None:
    os.makedirs(STORAGE_DIR, exist_ok=True)
    path = os.path.join(STORAGE_DIR, stored_filename)
    with open(path, "wb") as f:
        f.write(content)


def read_file(stored_filename: str) -> bytes:
    # stored_filename always comes from our own DB row, never directly from a
    # request path, so there's no path-traversal surface here - but we still
    # defensively strip any path separators before touching the filesystem.
    safe_name = os.path.basename(stored_filename)
    path = os.path.join(STORAGE_DIR, safe_name)
    with open(path, "rb") as f:
        return f.read()


def delete_file(stored_filename: str) -> None:
    safe_name = os.path.basename(stored_filename)
    path = os.path.join(STORAGE_DIR, safe_name)
    if os.path.exists(path):
        os.remove(path)
