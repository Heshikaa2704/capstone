import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db.database as database
from app.db.database import Base
from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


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