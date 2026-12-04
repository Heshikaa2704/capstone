from datetime import datetime, timedelta, timezone

import jwt
import pytest

import app.config as config
from app.config import get_settings
from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_argon2_verification_and_malformed_hash():
    hashed = hash_password("correct horse")
    assert hashed.startswith("$argon2")
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("correct horse", "invalid-hash")
    assert not verify_password("correct horse", "$argon2id$broken")


def test_token_requires_signed_current_claims():
    secret = get_settings()[0]
    now = datetime.now(timezone.utc)
    token = create_access_token(12)
    assert decode_access_token(token) == 12
    claims = jwt.decode(token, secret, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 30 * 60
    for payload in (
        {"sub": "12", "iat": now, "exp": now - timedelta(seconds=1)},
        {"sub": "12", "iat": now},
        {"sub": "invalid", "iat": now, "exp": now + timedelta(minutes=1)},
        {"sub": "9999999999999999999", "iat": now, "exp": now + timedelta(minutes=1)},
    ):
        with pytest.raises(jwt.InvalidTokenError):
            decode_access_token(jwt.encode(payload, secret, algorithm="HS256"))
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(jwt.encode({"sub": "12", "iat": now, "exp": now + timedelta(minutes=1)}, "other-secret-key-with-at-least-32-bytes", algorithm="HS256"))


def test_local_secret_is_generated_once_and_invalid_configuration_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / ".env")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    config.get_settings.cache_clear()
    try:
        secret, origins = config.get_settings()
        assert len(secret) >= 32
        assert origins == ("http://127.0.0.1:5173", "http://localhost:5173")
        assert config.ENV_PATH.stat().st_mode & 0o077 == 0
        config.get_settings.cache_clear()
        assert config.get_settings()[0] == secret
        monkeypatch.setenv("JWT_SECRET_KEY", "short")
        config.get_settings.cache_clear()
        with pytest.raises(ValueError):
            config.get_settings()
        monkeypatch.setenv("JWT_SECRET_KEY", secret)
        monkeypatch.setenv("CORS_ORIGINS", "*")
        config.get_settings.cache_clear()
        with pytest.raises(ValueError):
            config.get_settings()
    finally:
        config.get_settings.cache_clear()