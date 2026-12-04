from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, true
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db.database import Base


class UTCDateTime(TypeDecorator):
	impl = DateTime
	cache_ok = True

	def process_bind_param(self, value, dialect):
		if value is not None:
			if value.tzinfo is None or value.utcoffset() is None:
				raise ValueError("An aware datetime is required")
			return value.astimezone(timezone.utc).replace(tzinfo=None)
		return None

	def process_result_value(self, value, dialect):
		return value.replace(tzinfo=timezone.utc) if value is not None else None


class DeviceRow(Base):
	__tablename__ = "devices"

	device_id: Mapped[str] = mapped_column(String, primary_key=True)
	name: Mapped[str] = mapped_column(String, nullable=False)
	device_type: Mapped[str] = mapped_column(String, nullable=False)
	ip_address: Mapped[str] = mapped_column(String, nullable=False)
	status: Mapped[str] = mapped_column(String, nullable=False)


class AlertRow(Base):
	__tablename__ = "alerts"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
	device_id: Mapped[str] = mapped_column(String, nullable=False)
	message: Mapped[str] = mapped_column(String, nullable=False)
	timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserRow(Base):
	__tablename__ = "users"
	__table_args__ = (CheckConstraint("role IN ('admin', 'viewer')", name="ck_users_role"),)

	id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
	username: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
	hashed_password: Mapped[str] = mapped_column(String, nullable=False)
	role: Mapped[str] = mapped_column(String(6), nullable=False)
	is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
	created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=lambda: datetime.now(timezone.utc))