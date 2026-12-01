from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
	with TemporaryDirectory(prefix="netpulse-crud-") as temporary_directory:
		database_path = Path(temporary_directory) / "crud-demo.db"
		engine = create_engine(
			f"sqlite:///{database_path}",
			connect_args={"check_same_thread": False},
		)
		Base.metadata.create_all(bind=engine)
		session_factory = sessionmaker(bind=engine)

		try:
			with session_factory.begin() as session:
				device = DeviceRow(
					device_id="demo-router",
					name="CRUD demo router",
					device_type="router",
					ip_address="192.168.1.30",
					status="online",
				)
				session.add(device)
				session.flush()
				print(f"Create: added {device.device_id} with session.add().")

				device = session.get(DeviceRow, "demo-router")
				if device is None:
					raise RuntimeError("The demo device could not be read")
				print(f"Read: loaded {device.name} from the temporary database.")

				device.status = "offline"
				session.flush()
				print("Update: changed the device status to offline.")

				session.delete(device)
				session.flush()

			with session_factory() as verification_session:
				deleted_device = verification_session.get(DeviceRow, "demo-router")
				assert deleted_device is None
			print("Delete: removed the sample with session.delete() and verified it.")
		finally:
			engine.dispose()


if __name__ == "__main__":
	main()