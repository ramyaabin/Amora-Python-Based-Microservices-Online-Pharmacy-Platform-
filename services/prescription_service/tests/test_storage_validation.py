"""Unit tests for upload validation (no DB, no filesystem writes)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from app.storage import validate_upload, generate_secure_filename, UploadValidationError, MAX_FILE_SIZE_BYTES


def test_accepts_pdf():
    ext = validate_upload("application/pdf", 1024)
    assert ext == ".pdf"


def test_accepts_jpeg_and_png():
    assert validate_upload("image/jpeg", 1024) == ".jpg"
    assert validate_upload("image/png", 1024) == ".png"


def test_rejects_unsupported_type():
    with pytest.raises(UploadValidationError):
        validate_upload("application/exe", 1024)


def test_rejects_empty_file():
    with pytest.raises(UploadValidationError):
        validate_upload("application/pdf", 0)


def test_rejects_oversized_file():
    with pytest.raises(UploadValidationError):
        validate_upload("application/pdf", MAX_FILE_SIZE_BYTES + 1)


def test_generated_filename_has_no_user_input():
    name = generate_secure_filename(".pdf")
    assert name.endswith(".pdf")
    assert "/" not in name and ".." not in name
    # two calls never collide
    assert generate_secure_filename(".pdf") != name
