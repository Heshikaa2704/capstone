import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import sys

if __package__ in (None, ""):
	sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, inspect, select
from sqlalchemy.orm import Session

from app.db.database import DATABASE_PATH, SessionLocal, engine
from app.db.models import AlertRow, DeviceRow


DEMO_MESSAGES = (
	"[NetPulse Hands-on 7 DEMO 1] Connectivity interrupted",
	"[NetPulse Hands-on 7 DEMO 2] Connectivity interrupted again",
	"[NetPulse Hands-on 7 DEMO 3] Device response delayed",
	"[NetPulse Hands-on 7 DEMO 4] Health check failed",
)


def seed_alerts(session: Session) -> tuple[list[int], int]:
	devices = session.scalars(select(DeviceRow).order_by(
		(DeviceRow.device_type != "router"), DeviceRow.name, DeviceRow.device_id,
	)).all()
	if not devices:
		raise ValueError("At least one existing device is required to seed alerts")
	existing = set(session.scalars(select(AlertRow.message).where(AlertRow.message.in_(DEMO_MESSAGES))))
	created = []
	now = datetime.now(timezone.utc)
	for index, message in enumerate(DEMO_MESSAGES):
		if message not in existing:
			device_index = 0 if index < 2 else (index - 1) % len(devices)
			row = AlertRow(device_id=devices[device_index].device_id, message=message,
				timestamp=now + timedelta(microseconds=index))
			session.add(row)
			created.append(row)
	session.flush()
	return [row.id for row in created], len(DEMO_MESSAGES) - len(created)


def cleanup_alerts(session: Session) -> int:
	result = session.execute(delete(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES)))
	return result.rowcount


def backup_database() -> Path:
	if not DATABASE_PATH.is_file():
		raise FileNotFoundError(f"Database does not exist: {DATABASE_PATH}")
	backup_dir = DATABASE_PATH.parent / "backups"
	backup_dir.mkdir(exist_ok=True)
	backup_path = backup_dir / f"netpulse-hands-on-7-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.db"
	with sqlite3.connect(f"{DATABASE_PATH.as_uri()}?mode=ro", uri=True) as source:
		with sqlite3.connect(backup_path) as destination:
			source.backup(destination)
	return backup_path


def main() -> None:
	parser = argparse.ArgumentParser(description="Seed or remove NetPulse Hands-on 7 demo alerts")
	parser.add_argument("--cleanup", action="store_true", help="Remove only the four marked demo alert messages")
	args = parser.parse_args()
	if not DATABASE_PATH.is_file():
		parser.error(f"Database does not exist: {DATABASE_PATH}")
	inspector = inspect(engine)
	for table, required in {"devices": {"device_id", "name", "device_type"}, "alerts": {"id", "device_id", "message", "timestamp"}}.items():
		if not inspector.has_table(table) or not required.issubset({column["name"] for column in inspector.get_columns(table)}):
			parser.error(f"Required {table} schema is missing; no data was changed")
	backup = backup_database()
	print(f"Backup: {backup}")
	with SessionLocal.begin() as session:
		if args.cleanup:
			print(f"Removed demo alerts: {cleanup_alerts(session)}")
		else:
			created, skipped = seed_alerts(session)
			print(f"Created alert IDs: {created}; skipped: {skipped}")


if __name__ == "__main__":
	main()