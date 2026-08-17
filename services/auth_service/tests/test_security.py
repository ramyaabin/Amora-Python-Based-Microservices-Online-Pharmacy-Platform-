"""Unit tests for password hashing + JWT logic (no DB required)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root, for `shared`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # service root, for `app`

from shared.authentication import (
    Role,
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)


def test_password_hash_roundtrip():
    hashed = hash_password("correct-horse-battery-staple")
    assert hashed != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_roundtrip():
    token = create_access_token("user-123", "demo@amora.test", Role.CUSTOMER)
    payload = decode_token(token)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"
    assert payload["role"] == "CUSTOMER"


def test_refresh_token_has_different_type():
    token = create_refresh_token("user-123", "demo@amora.test", Role.PHARMACIST)
    payload = decode_token(token)
    assert payload["type"] == "refresh"
    assert payload["role"] == "PHARMACIST"
