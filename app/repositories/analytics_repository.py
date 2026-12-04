from datetime import timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import AlertRow, DeviceRow


def device_analytics(session: Session) -> dict:
	device_totals = session.execute(select(
		func.count(DeviceRow.device_id).label("total_devices"),
		func.count(case((DeviceRow.status == "online", 1))).label("online_count"),
		func.count(case((DeviceRow.status == "offline", 1))).label("offline_count"),
	)).one()
	groups = session.execute(
		select(DeviceRow.device_type, DeviceRow.status, func.count().label("count"))
		.group_by(DeviceRow.device_type, DeviceRow.status)
		.order_by(DeviceRow.device_type, DeviceRow.status)
	).all()
	counts = session.execute(
		select(DeviceRow.device_id, DeviceRow.name, func.count(AlertRow.id).label("alert_count"))
		.outerjoin(AlertRow, DeviceRow.device_id == AlertRow.device_id)
		.group_by(DeviceRow.device_id, DeviceRow.name)
		.order_by(DeviceRow.name, DeviceRow.device_id)
	).all()
	repeated = session.execute(
		select(DeviceRow.device_id, DeviceRow.name, func.count(AlertRow.id).label("alert_count"))
		.join(AlertRow, DeviceRow.device_id == AlertRow.device_id)
		.group_by(DeviceRow.device_id, DeviceRow.name)
		.having(func.count(AlertRow.id) > 1)
		.order_by(func.count(AlertRow.id).desc(), DeviceRow.name, DeviceRow.device_id)
	).all()
	newer = aliased(AlertRow)
	newer_alert = select(newer.id).where(
		and_(newer.device_id == AlertRow.device_id, or_(
			newer.timestamp > AlertRow.timestamp,
			and_(newer.timestamp == AlertRow.timestamp, newer.id > AlertRow.id),
		))
	).exists()
	latest = session.execute(
		select(AlertRow.id, AlertRow.device_id, DeviceRow.name, AlertRow.message, AlertRow.timestamp)
		.join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
		.where(~newer_alert)
		.order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
	).all()
	return {
		**device_totals._mapping,
		"device_groups": [dict(row._mapping) for row in groups],
		"total_alerts": session.scalar(select(func.count(AlertRow.id))),
		"alerts_per_device": [dict(row._mapping) for row in counts],
		"repeated_alert_devices": [dict(row._mapping) for row in repeated],
		"latest_alerts": [
			{**row._mapping, "timestamp": row.timestamp.replace(tzinfo=timezone.utc)
				if row.timestamp.tzinfo is None else row.timestamp}
			for row in latest
		],
	}