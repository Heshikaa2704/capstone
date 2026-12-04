from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError, StatementError
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import verify_password
import scripts.seed_users as user_seed
from scripts.seed_users import seed_users


@pytest.fixture
def sessions(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    engine.dispose()


def test_username_is_unique_and_role_is_constrained(sessions):
    with sessions.begin() as session:
        session.add(UserRow(username="operator", hashed_password="example-hash", role="admin"))
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.add(UserRow(username="operator", hashed_password="another-hash", role="viewer"))
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.add(UserRow(username="other", hashed_password="example-hash", role="superuser"))
    with sessions() as session:
        user = session.scalar(select(UserRow))
        assert user.is_active is True
        assert user.created_at.tzinfo == timezone.utc


def test_created_at_normalizes_to_utc_and_rejects_naive_values(sessions):
    original = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2)))
    with sessions.begin() as session:
        session.add(UserRow(username="viewer", hashed_password="example-hash", role="viewer", created_at=original))
    with sessions() as session:
        assert session.scalar(select(UserRow)).created_at == datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
    with pytest.raises(StatementError), sessions.begin() as session:
        session.add(UserRow(username="naive", hashed_password="example-hash", role="viewer", created_at=datetime(2026, 1, 1)))


def test_schemas_do_not_expose_passwords_or_hashes(sessions):
    with sessions.begin() as session:
        session.add(UserRow(username="viewer", hashed_password="secret-hash", role="viewer"))
    with sessions() as session:
        response = UserResponse.model_validate(session.scalar(select(UserRow)))
        assert "secret-hash" not in response.model_dump_json()
        assert "hashed_password" not in response.model_dump()
    login = LoginRequest(username="viewer", password="secret-password")
    assert "secret-password" not in repr(login)
    assert "secret-password" not in login.model_dump_json()
    assert TokenResponse(access_token="jwt-token").model_dump() == {"access_token": "jwt-token", "token_type": "bearer"}
    assert "jwt-token" not in repr(TokenResponse(access_token="jwt-token"))
    with pytest.raises(ValidationError):
        LoginRequest(username="", password="")


def test_demo_users_seed_is_idempotent_and_preserves_existing(sessions):
    passwords = {"DEMO_ADMIN_PASSWORD": "first-admin-password", "DEMO_VIEWER_PASSWORD": "first-viewer-password"}
    with sessions.begin() as session:
        session.add(UserRow(username="other", hashed_password="original-hash", role="viewer", is_active=False))
    with sessions.begin() as session:
        assert seed_users(session, passwords) == (2, 0)
    with sessions() as session:
        first = {user.username: (user.hashed_password, user.role, user.is_active) for user in session.scalars(select(UserRow))}
        assert verify_password(passwords["DEMO_ADMIN_PASSWORD"], first["demo_admin"][0])
        assert verify_password(passwords["DEMO_VIEWER_PASSWORD"], first["demo_viewer"][0])
        assert first["demo_admin"][1:] == ("admin", True)
        assert first["demo_viewer"][1:] == ("viewer", True)
    with sessions.begin() as session:
        assert seed_users(session, {"DEMO_ADMIN_PASSWORD": "different-admin-password", "DEMO_VIEWER_PASSWORD": "different-viewer-password"}) == (0, 2)
    with sessions() as session:
        assert {user.username: (user.hashed_password, user.role, user.is_active) for user in session.scalars(select(UserRow))} == first
        assert first["other"] == ("original-hash", "viewer", False)


@pytest.mark.parametrize("passwords", [
    {}, {"DEMO_ADMIN_PASSWORD": "short", "DEMO_VIEWER_PASSWORD": "valid-viewer-password"},
    {"DEMO_ADMIN_PASSWORD": "valid-admin-password", "DEMO_VIEWER_PASSWORD": " " * 12},
    {"DEMO_ADMIN_PASSWORD": "valid-admin-password", "DEMO_VIEWER_PASSWORD": "x" * 1025},
])
def test_demo_seed_rejects_invalid_passwords_before_writing(sessions, passwords):
    with pytest.raises(ValueError), sessions.begin() as session:
        seed_users(session, passwords)
    with sessions() as session:
        assert session.scalars(select(UserRow)).all() == []


def test_demo_seed_does_not_replace_colliding_account(sessions):
    with sessions.begin() as session:
        session.add(UserRow(username="demo_admin", hashed_password="existing-hash", role="viewer", is_active=False))
    with sessions.begin() as session:
        assert seed_users(session, {"DEMO_ADMIN_PASSWORD": "valid-admin-password", "DEMO_VIEWER_PASSWORD": "valid-viewer-password"}) == (1, 1)
    with sessions() as session:
        existing = session.scalar(select(UserRow).where(UserRow.username == "demo_admin"))
        assert (existing.hashed_password, existing.role, existing.is_active) == ("existing-hash", "viewer", False)


def test_seed_errors_do_not_expose_database_details(sessions, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(user_seed, "DATABASE_PATH", tmp_path / "users.db")
    monkeypatch.setattr(user_seed, "engine", sessions.kw["bind"])
    monkeypatch.setattr(user_seed, "SessionLocal", sessions)
    monkeypatch.setattr(user_seed, "dotenv_values", lambda _: {})

    def failing_seed(session, passwords):
        raise SQLAlchemyError("sensitive-hash-in-error")

    monkeypatch.setattr(user_seed, "seed_users", failing_seed)
    with pytest.raises(SystemExit) as error:
        user_seed.main()
    assert str(error.value) == "Unable to seed demo users; no changes were committed."
    assert "sensitive-hash-in-error" not in capsys.readouterr().out
    with sessions() as session:
        assert session.scalars(select(UserRow)).all() == []