import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db.database as database
from app.db.database import Base
from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService
from scripts.seed_devices import DEMO_DEVICES, seed_devices


def test_persistence_and_atomic_rollback(tmp_path, monkeypatch) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(database, "SessionLocal", session_factory)

    unit_of_work = database.get_session()
    service = DeviceService(SQLAlchemyDeviceRepository(next(unit_of_work)))
    service.register(DeviceCreate(
        device_id="router-01", name="Router", device_type="router",
        ip_address="192.168.1.1", status="online",
    ))
    with pytest.raises(StopIteration):
        next(unit_of_work)

    unit_of_work = database.get_session()
    session = next(unit_of_work)
    service = DeviceService(SQLAlchemyDeviceRepository(session))
    service.update_status("router-01", "offline")
    session.flush()
    with pytest.raises(RuntimeError):
        unit_of_work.throw(RuntimeError("rollback"))

    with session_factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert repository.get_device("router-01").status == "online"
        assert repository.list_alerts() == []

    with session_factory.begin() as session:
        DeviceService(SQLAlchemyDeviceRepository(session)).update_status("router-01", "offline")
    with session_factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert repository.get_device("router-01").status == "offline"
        assert len(repository.list_alerts()) == 1
    engine.dispose()


def test_seed_is_repeatable_and_preserves_existing_devices(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False)
    with session_factory.begin() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        service.register(DeviceCreate(
            device_id="original", name="Original device", device_type="server",
            ip_address="172.16.0.1", status="offline",
        ))

    with session_factory.begin() as session:
        assert seed_devices(session) == (15, 0)
    with session_factory.begin() as session:
        assert seed_devices(session) == (0, 15)
    with session_factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        devices = repository.list_devices()
        assert len(devices) == 16
        assert repository.get_device("original").name == "Original device"
        assert repository.get_device("original").status == "offline"
        assert {(device.name, device.device_type, str(device.ip_address), device.status)
                for device in devices if device.device_id != "original"} == set(DEMO_DEVICES)
        assert repository.list_alerts() == []
    engine.dispose()


def test_seed_skips_existing_name_or_ip_without_overwriting(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'collisions.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False)
    with session_factory.begin() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        service.register(DeviceCreate(
            device_id="existing-name", name="Cisco-Core-Router-01", device_type="server",
            ip_address="172.16.0.1", status="offline",
        ))
        service.register(DeviceCreate(
            device_id="existing-ip", name="Existing device", device_type="server",
            ip_address="192.168.60.12", status="online",
        ))
    with session_factory.begin() as session:
        assert seed_devices(session) == (13, 2)
    with session_factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert len(repository.list_devices()) == 15
        assert repository.get_device("existing-name").status == "offline"
        assert repository.get_device("existing-ip").name == "Existing device"
    engine.dispose()