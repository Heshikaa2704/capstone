from datetime import datetime, timedelta, timezone
from io import StringIO
import logging

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main as main_module
from app.config import get_settings
from app.db.database import Base, get_session
from app.db.models import DeviceRow, UserRow
from app.security import create_access_token, hash_password


PASSWORD_HASH = hash_password("correct-password")


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory.begin() as session:
        session.add_all([
            UserRow(id=1, username="admin", hashed_password=PASSWORD_HASH, role="admin"),
            UserRow(id=2, username="viewer", hashed_password=PASSWORD_HASH, role="viewer"),
            UserRow(id=3, username="inactive", hashed_password=PASSWORD_HASH, role="viewer", is_active=False),
            UserRow(id=4, username="bad-hash", hashed_password="not-a-hash", role="viewer"),
            DeviceRow(device_id="existing", name="Existing", device_type="router", ip_address="10.0.0.1", status="online"),
        ])
    monkeypatch.setattr(main_module, "engine", engine)

    def override_session():
        with factory() as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    main_module.app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(main_module.app, raise_server_exceptions=False) as client:
            yield client, factory
    finally:
        main_module.app.dependency_overrides.clear()
        engine.dispose()


def auth_headers(user_id):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def test_login_profile_and_public_routes(auth_client):
    client, _ = auth_client
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    response = client.post("/auth/login", json={"username": "admin", "password": "correct-password"})
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    profile = client.get("/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"})
    assert profile.status_code == 200
    assert profile.json()["username"] == "admin"
    assert profile.json()["role"] == "admin"
    assert "password" not in profile.text and "hash" not in profile.text


@pytest.mark.parametrize("username,role", [("admin", "admin"), ("viewer", "viewer")])
def test_both_roles_can_login_and_receive_safe_profiles(auth_client, username, role):
    client, _ = auth_client
    response = client.post("/auth/login", json={"username": username, "password": "correct-password"})
    assert response.status_code == 200
    profile = client.get("/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"})
    assert profile.status_code == 200
    assert profile.json()["username"] == username
    assert profile.json()["role"] == role
    assert set(profile.json()) == {"id", "username", "role", "is_active", "created_at"}


@pytest.mark.parametrize("username,password", [
    ("admin", "wrong"), ("missing", "correct-password"),
    ("inactive", "correct-password"), ("bad-hash", "correct-password"),
    ("' OR 1=1 --", "correct-password"),
])
def test_invalid_logins_are_generic(auth_client, username, password):
    client, _ = auth_client
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("method,path", [
    ("get", "/devices"), ("get", "/devices/summary"), ("get", "/devices/existing"),
    ("get", "/devices/existing/probe"), ("get", "/alerts"), ("get", "/analytics/devices"),
    ("get", "/auth/me"), ("post", "/devices"), ("patch", "/devices/existing/status"),
])
def test_missing_token_cannot_access_data(auth_client, method, path):
    client, _ = auth_client
    response = getattr(client, method)(path)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_expired_tampered_and_wrong_algorithm_tokens(auth_client):
    client, _ = auth_client
    now = datetime.now(timezone.utc)
    secret = get_settings()[0]
    valid_payload = {"sub": "1", "iat": now, "exp": now + timedelta(minutes=1)}
    parts = create_access_token(1).split(".")
    parts[2] = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
    tokens = [
        "not-a-jwt",
        ".".join(parts),
        jwt.encode({**valid_payload, "exp": now - timedelta(seconds=1)}, secret, algorithm="HS256"),
        jwt.encode(valid_payload, "wrong-signing-key-with-at-least-32-bytes", algorithm="HS256"),
        jwt.encode(valid_payload, secret, algorithm="HS384"),
        jwt.encode({"sub": "1", "exp": now + timedelta(minutes=1)}, secret, algorithm="HS256"),
    ]
    for token in tokens:
        response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
    assert client.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401


def test_inactive_deleted_and_changed_role_take_effect(auth_client):
    client, factory = auth_client
    viewer_token = auth_headers(2)
    assert client.get("/auth/me", headers=auth_headers(3)).status_code == 401
    with factory.begin() as session:
        session.get(UserRow, 2).role = "admin"
    assert client.post("/devices", headers=viewer_token, json={"device_id": "new", "name": "New", "device_type": "switch", "ip_address": "10.0.0.2"}).status_code == 201
    with factory.begin() as session:
        session.get(UserRow, 2).role = "viewer"
    assert client.patch("/devices/existing/status", headers=viewer_token, json={"status": "offline"}).status_code == 403
    with factory.begin() as session:
        session.get(UserRow, 2).is_active = False
    assert client.get("/auth/me", headers=viewer_token).status_code == 401
    with factory.begin() as session:
        session.delete(session.get(UserRow, 1))
    assert client.get("/auth/me", headers=auth_headers(1)).status_code == 401


def test_viewer_reads_and_admin_writes(auth_client):
    client, factory = auth_client
    viewer = auth_headers(2)
    for path in ("/devices", "/devices/summary", "/devices/existing", "/devices/existing/probe", "/alerts", "/analytics/devices"):
        assert client.get(path, headers=viewer).status_code == 200
    payload = {"device_id": "new", "name": "New", "device_type": "switch", "ip_address": "10.0.0.2"}
    assert client.post("/devices", headers=viewer, json=payload).status_code == 403
    assert client.patch("/devices/existing/status", headers=viewer, json={"status": "offline"}).status_code == 403
    with factory() as session:
        assert session.get(DeviceRow, "new") is None
        assert session.get(DeviceRow, "existing").status == "online"
    assert client.post("/devices", headers=auth_headers(1), json=payload).status_code == 201
    assert client.patch("/devices/existing/status", headers=auth_headers(1), json={"status": "offline"}).status_code == 200
    assert len(client.get("/alerts", headers=viewer).json()) == 1


def test_validation_never_echoes_password_and_checks_device_fields(auth_client):
    client, _ = auth_client
    stream = StringIO()
    handler = next(item for item in logging.getLogger("app").handlers if getattr(item, "_netpulse_json_handler", False))
    original = handler.stream
    handler.setStream(stream)
    try:
        secret = "SENSITIVE-PASSWORD-" + "x" * 1024
        response = client.post("/auth/login", json={"username": "admin", "password": secret})
        assert response.status_code == 422
        assert secret not in response.text and secret not in stream.getvalue()
        wrong_password = "DEMO-LOG-REDACTION-PASSWORD"
        response = client.post("/auth/login", json={"username": "admin", "password": wrong_password})
        assert response.status_code == 401
        assert wrong_password not in response.text and wrong_password not in stream.getvalue()
        for field, value in (("device_id", "   "), ("name", ""), ("name", "x" * 256), ("ip_address", "bad")):
            device = {"device_id": "valid", "name": "Valid", "device_type": "router", "ip_address": "10.0.0.1", field: value}
            assert client.post("/devices", headers=auth_headers(1), json=device).status_code == 422
    finally:
        handler.setStream(original)


def test_security_headers_and_cors(auth_client):
    client, _ = auth_client
    for path in ("/health", "/auth/me", "/docs"):
        response = client.get(path)
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    request_headers = {"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}
    for origin in ("http://127.0.0.1:5173", "http://localhost:5173"):
        response = client.options("/auth/login", headers={**request_headers, "Origin": origin})
        assert response.status_code == 200
        assert response.headers["Access-Control-Allow-Origin"] == origin
    response = client.options("/auth/login", headers={**request_headers, "Origin": "https://untrusted.example"})
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
    response = client.options("/auth/login", headers={**request_headers, "Access-Control-Request-Method": "DELETE"})
    assert response.status_code == 400