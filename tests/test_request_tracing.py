import json
import logging
import re
import sys
from io import StringIO

import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main as main_module
from app.db.database import Base, get_session
from app.db.models import UserRow
from app.dependencies import get_device_service
from app.logging_config import SafeASGIErrorFilter
from app.security import create_access_token


@pytest.fixture
def client_and_logs(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(main_module, "engine", engine)
    Base.metadata.create_all(engine)
    with factory.begin() as session:
        session.add(UserRow(id=1, username="test-admin", hashed_password="unused", role="admin"))

    def override_session():
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    main_module.app.dependency_overrides[get_session] = override_session
    stream = StringIO()
    try:
        with TestClient(main_module.app, raise_server_exceptions=False) as client:
            client.headers.update({"Authorization": f"Bearer {create_access_token(1)}"})
            handler = next(handler for handler in logging.getLogger("app").handlers if getattr(handler, "_netpulse_json_handler", False))
            original_stream = handler.stream
            handler.setStream(stream)
            try:
                yield client, stream
            finally:
                handler.setStream(original_stream)
    finally:
        main_module.app.dependency_overrides.clear()
        engine.dispose()


def test_request_tracing_and_filters(client_and_logs):
    client, stream = client_and_logs
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}", client.get("/health").headers["X-Request-ID"])
    assert client.get("/health", headers={"X-Request-ID": "bad id"}).headers["X-Request-ID"] != "bad id"
    device = {"device_id": "router-01", "name": "Cisco router", "device_type": "router", "ip_address": "192.168.1.1", "status": "online"}
    assert client.post("/devices", json=device).status_code == 201
    assert client.post("/devices", json=device).status_code == 409
    for _ in range(2):
        response = client.patch("/devices/router-01/status", json={"status": "offline"}, headers={"X-Request-ID": "trace-123"})
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] == "trace-123"
    assert len(client.get("/alerts").json()) == 1
    assert len(client.get("/devices", params={"status": "offline", "device_type": "router", "search": "cisco"}).json()) == 1
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
        assert client.get("/devices", params=params).status_code == 422
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    traced = [event for event in events if event.get("request_id") == "trace-123"]
    assert sum(event["event"] == "offline_alert_created" for event in traced) == 1
    assert any(event["event"] == "device_status_changed" for event in traced)
    assert any(event["event"] == "request_completed" and event["status_code"] == 200 for event in traced)


def test_redaction_and_safe_unexpected_error(client_and_logs):
    client, stream = client_and_logs
    structlog.get_logger("app.test").info("redaction", token="DEMO-TOKEN", device_id="router-01")

    class FailingService:
        def get_device(self, device_id):
            raise RuntimeError("DEMO-SECRET-IN-EXCEPTION")

    main_module.app.dependency_overrides[get_device_service] = FailingService
    response = client.get("/devices/failure", headers={"X-Request-ID": "trace-500"})
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "trace-500"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    output = stream.getvalue()
    assert "DEMO-TOKEN" not in output
    assert "DEMO-SECRET-IN-EXCEPTION" not in output
    events = [json.loads(line) for line in output.splitlines()]
    assert any(event.get("token") == "***" and event.get("device_id") == "router-01" for event in events)
    assert any(event.get("event") == "request_failed" and event.get("stack") and event.get("request_id") == "trace-500" for event in events)

    with TestClient(main_module.app) as raising_client:
        raising_client.headers.update({"Authorization": f"Bearer {create_access_token(1)}"})
        with pytest.raises(RuntimeError, match="DEMO-SECRET-IN-EXCEPTION"):
            raising_client.get("/devices/failure")


def test_uvicorn_asgi_traceback_does_not_log_exception_message():
    try:
        raise RuntimeError("DEMO-SECRET-IN-EXCEPTION")
    except RuntimeError:
        record = logging.LogRecord(
            "uvicorn.error", logging.ERROR, __file__, 1,
            "Exception in ASGI application\n", (), sys.exc_info(),
        )
    assert SafeASGIErrorFilter().filter(record)
    assert record.exc_info is None
    assert "DEMO-SECRET-IN-EXCEPTION" not in logging.Formatter().format(record)