from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main as main_module
from app.db.database import Base, get_session
from app.db.models import AlertRow, DeviceRow, UserRow
from app.repositories.analytics_repository import device_analytics
from app.security import create_access_token
from scripts.seed_alerts import DEMO_MESSAGES, cleanup_alerts, seed_alerts


def test_analytics_grouping_joins_and_latest(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'analytics.db'}")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine).begin() as session:
        session.add_all([
            DeviceRow(device_id="r1", name="Router", device_type="router", ip_address="10.0.0.1", status="online"),
            DeviceRow(device_id="s1", name="Server", device_type="server", ip_address="10.0.0.2", status="offline"),
            AlertRow(device_id="r1", message="old", timestamp=datetime(2024, 1, 1)),
            AlertRow(device_id="r1", message="new", timestamp=datetime(2024, 1, 2)),
            AlertRow(device_id="r1", message="tie winner", timestamp=datetime(2024, 1, 2)),
            AlertRow(device_id="missing", message="orphan", timestamp=datetime(2024, 1, 3)),
        ])
    with sessionmaker(bind=engine)() as session:
        result = device_analytics(session)
        assert (result["total_devices"], result["online_count"], result["offline_count"]) == (2, 1, 1)
        assert result["device_groups"] == [{"device_type": "router", "status": "online", "count": 1}, {"device_type": "server", "status": "offline", "count": 1}]
        assert result["total_alerts"] == 4
        assert [row["alert_count"] for row in result["alerts_per_device"]] == [3, 0]
        assert result["repeated_alert_devices"] == [{"device_id": "r1", "name": "Router", "alert_count": 3}]
        assert [row["message"] for row in result["latest_alerts"]] == ["tie winner"]
    engine.dispose()


def test_empty_analytics_endpoint(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'empty.db'}", connect_args={"check_same_thread": False})
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(main_module, "engine", engine)
    Base.metadata.create_all(engine)
    with factory.begin() as session:
        session.add(UserRow(id=1, username="test-admin", hashed_password="unused", role="admin"))

    def override_session():
        with factory() as session:
            yield session

    main_module.app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(main_module.app) as client:
            response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-test", "Authorization": f"Bearer {create_access_token(1)}"})
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] == "analytics-test"
        assert response.json() == {"total_devices": 0, "online_count": 0, "offline_count": 0, "device_groups": [], "total_alerts": 0, "alerts_per_device": [], "repeated_alert_devices": [], "latest_alerts": []}
    finally:
        main_module.app.dependency_overrides.clear()
        engine.dispose()


def test_demo_seed_is_repeatable_and_cleanup_preserves_data(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory.begin() as session:
        session.add_all([
            DeviceRow(device_id="r1", name="Router", device_type="router", ip_address="10.0.0.1", status="offline"),
            DeviceRow(device_id="s1", name="Switch", device_type="switch", ip_address="10.0.0.2", status="online"),
            DeviceRow(device_id="s2", name="Server", device_type="server", ip_address="10.0.0.3", status="online"),
            AlertRow(device_id="r1", message="existing alert", timestamp=datetime(2023, 1, 1)),
            AlertRow(device_id="r1", message="[NetPulse Hands-on 7 DEMO] unrelated", timestamp=datetime(2023, 1, 1)),
        ])
    with factory.begin() as session:
        ids, skipped = seed_alerts(session)
        assert len(ids) == 4 and skipped == 0
    with factory.begin() as session:
        assert seed_alerts(session) == ([], 4)
        result = device_analytics(session)
        assert result["total_alerts"] == 6
        assert result["repeated_alert_devices"] == [{"device_id": "r1", "name": "Router", "alert_count": 4}]
        assert len(result["latest_alerts"]) == 3
        assert result["latest_alerts"][-1]["message"] == DEMO_MESSAGES[1]
    with factory.begin() as session:
        assert cleanup_alerts(session) == 4
    with factory() as session:
        assert device_analytics(session)["total_alerts"] == 2
        assert session.get(DeviceRow, "r1").status == "offline"
        assert cleanup_alerts(session) == 0
    engine.dispose()