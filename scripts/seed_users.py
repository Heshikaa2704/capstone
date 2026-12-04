from pathlib import Path
import sys

if __package__ in (None, ""):
	sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import dotenv_values
from pwdlib.exceptions import PwdlibError
from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import ENV_PATH
from app.db.database import DATABASE_PATH, SessionLocal, engine
from app.db.models import UserRow
from app.security import hash_password


DEMO_USERS = (("demo_admin", "admin", "DEMO_ADMIN_PASSWORD"),
	("demo_viewer", "viewer", "DEMO_VIEWER_PASSWORD"))


def seed_users(session: Session, passwords: dict[str, str | None]) -> tuple[int, int]:
	valid_passwords: dict[str, str] = {}
	for _, _, key in DEMO_USERS:
		password = passwords.get(key)
		if not password or not password.strip() or not 12 <= len(password) <= 1024:
			raise ValueError(f"{key} must be set in .env and be 12-1024 characters")
		valid_passwords[key] = password
	existing = set(session.scalars(select(UserRow.username).where(
		UserRow.username.in_([username for username, _, _ in DEMO_USERS])
	)))
	inserted = 0
	for username, role, key in DEMO_USERS:
		if username not in existing:
			session.add(UserRow(username=username, hashed_password=hash_password(valid_passwords[key]),
				role=role, is_active=True))
			inserted += 1
	return inserted, len(DEMO_USERS) - inserted


def main() -> None:
	if not DATABASE_PATH.is_file() or not inspect(engine).has_table("users"):
		raise SystemExit("The existing database and users table are required; no data was changed.")
	passwords = dotenv_values(ENV_PATH)
	try:
		with SessionLocal.begin() as session:
			inserted, skipped = seed_users(session, passwords)
	except ValueError as error:
		raise SystemExit(str(error)) from None
	except (SQLAlchemyError, PwdlibError):
		raise SystemExit("Unable to seed demo users; no changes were committed.") from None
	print(f"Demo users inserted: {inserted}; existing users skipped: {skipped}")
	if skipped:
		print("Existing accounts were not modified; verify their roles and credentials separately.")


if __name__ == "__main__":
	main()