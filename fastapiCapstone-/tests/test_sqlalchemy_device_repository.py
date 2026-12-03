from collections.abc import Generator, Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

import app.db.database as database
from app.db.database import Base
from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import (
	DeviceAlreadyExistsError,
	DeviceNotFoundError,
	DeviceService,
)


@pytest.fixture
def session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
	engine = create_engine(
		f"sqlite:///{tmp_path / 'netpulse.db'}",
		connect_args={"check_same_thread": False},
	)
	Base.metadata.create_all(engine)
	factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
	yield factory
	engine.dispose()


@pytest.fixture
def repository(
	session_factory: sessionmaker[Session],
) -> Iterator[SQLAlchemyDeviceRepository]:
	with session_factory() as session:
		yield SQLAlchemyDeviceRepository(session)


def make_device(
	device_id: str,
	device_type: str = "router",
	status: str = "online",
) -> DeviceCreate:
	return DeviceCreate(
		device_id=device_id,
		name=f"{device_id} device",
		device_type=device_type,
		ip_address="192.168.1.20",
		status=status,
	)


def finish_unit_of_work(unit_of_work: Generator[Session, None, None]) -> None:
	with pytest.raises(StopIteration):
		next(unit_of_work)


def test_application_database_path_is_independent_of_working_directory() -> None:
	expected_path = Path(database.__file__).resolve().parents[2] / "netpulse.db"

	assert Path(database.engine.url.database) == expected_path


def test_repository_implements_device_and_alert_operations(
	session_factory: sessionmaker[Session],
) -> None:
	with session_factory() as session:
		repository = SQLAlchemyDeviceRepository(session)
		device = DeviceResponse(
		device_id="router-01",
		name="Main router",
		device_type="router",
		ip_address="192.168.1.10",
		status="online",
		)

		assert repository.add_device(device) == device
		session.flush()
		assert repository.list_devices() == [device]
		assert repository.get_device("router-01") == device
		assert repository.get_device("missing-device") is None

		updated_device = repository.update_status(
			"router-01", StatusUpdate(status="offline")
		)
		assert updated_device is not None
		assert updated_device.status == "offline"
		assert repository.update_status("missing-device", "offline") is None

		alert = AlertResponse(
			device_id="router-01",
			message="Device router-01 went offline.",
			timestamp=datetime.now(timezone.utc),
		)
		assert repository.save_alert(alert) == alert
		session.flush()
		assert repository.list_alerts() == [alert]


def test_service_persists_crud_summary_and_alert_rules_across_sessions(
	monkeypatch: pytest.MonkeyPatch,
	session_factory: sessionmaker[Session],
) -> None:
	monkeypatch.setattr(database, "SessionLocal", session_factory)

	registration_unit_of_work = database.get_session()
	registration_session = next(registration_unit_of_work)
	registration_service = DeviceService(
		SQLAlchemyDeviceRepository(registration_session)
	)
	registration_service.register(make_device("router-01"))
	registration_service.register(make_device("switch-01", "switch", "offline"))
	finish_unit_of_work(registration_unit_of_work)

	request_unit_of_work = database.get_session()
	request_session = next(request_unit_of_work)
	repository = SQLAlchemyDeviceRepository(request_session)
	service = DeviceService(repository)

	assert service.get_device("router-01").status == "online"
	assert service.get_device_summary().model_dump() == {
		"total_devices": 2,
		"online_count": 1,
		"offline_count": 1,
		"device_types": ["router", "switch"],
	}
	with pytest.raises(DeviceAlreadyExistsError):
		service.register(make_device("router-01"))
	with pytest.raises(DeviceNotFoundError):
		service.get_device("missing-device")
	with pytest.raises(DeviceNotFoundError):
		service.update_status("missing-device", "offline")

	updated_device = service.update_status("router-01", "offline")
	assert updated_device.status == "offline"
	request_session.flush()
	assert len(repository.list_alerts()) == 1
	service.update_status("router-01", "offline")
	request_session.flush()
	assert len(repository.list_alerts()) == 1
	finish_unit_of_work(request_unit_of_work)

	verification_unit_of_work = database.get_session()
	verification_session = next(verification_unit_of_work)
	verification_repository = SQLAlchemyDeviceRepository(verification_session)
	assert verification_repository.get_device("router-01").status == "offline"
	assert len(verification_repository.list_alerts()) == 1
	finish_unit_of_work(verification_unit_of_work)


def test_failed_offline_transition_rolls_back_device_and_alert(
	monkeypatch: pytest.MonkeyPatch,
	session_factory: sessionmaker[Session],
) -> None:
	monkeypatch.setattr(database, "SessionLocal", session_factory)

	setup_unit_of_work = database.get_session()
	setup_session = next(setup_unit_of_work)
	setup_service = DeviceService(SQLAlchemyDeviceRepository(setup_session))
	setup_service.register(make_device("router-rollback"))
	finish_unit_of_work(setup_unit_of_work)

	unit_of_work = database.get_session()
	request_session = next(unit_of_work)
	repository = SQLAlchemyDeviceRepository(request_session)
	service = DeviceService(repository)
	updated_device = service.update_status("router-rollback", "offline")
	request_session.flush()

	assert updated_device.status == "offline"
	assert len(repository.list_alerts()) == 1

	with pytest.raises(RuntimeError, match="simulated request failure"):
		unit_of_work.throw(RuntimeError("simulated request failure"))

	with session_factory() as verification_session:
		device = verification_session.get(DeviceRow, "router-rollback")
		alerts = verification_session.scalars(select(AlertRow)).all()
		assert device is not None
		assert device.status == "online"
		assert alerts == []