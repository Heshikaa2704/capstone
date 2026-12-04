# Device API

A small modular FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the repository stores records in SQLite, and the events module creates alerts when a device goes offline.

Device and alert data is stored in `netpulse.db` in the project root and persists across server restarts. A status change and its offline alert are committed or rolled back together. The in-memory repository remains available for isolated tests.

The earlier remote project is preserved in `fastapiCapstone-/`; it is a separate snapshot with its own database path. The current application is at the repository root.

## Architecture

NetPulse is one deployable modular monolith: one FastAPI application runs under Uvicorn, while packages separate HTTP routes, domain rules, storage and alert events. Routes expose HTTP contracts, `DeviceService` enforces business rules, repositories own persistence, and `events.py` creates transition alerts. The in-memory repository remains available for isolated Hands-on 2 tests; the running Hands-on 3 app uses SQLite, intentionally replacing the earlier reset-on-restart behavior.

FastAPI generates `/openapi.json` from registered routes and their Pydantic request and response models. Swagger UI at `/docs` renders that OpenAPI schema and provides interactive requests.

## Setup

From the project root, create and activate a virtual environment, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run

Start the development server from the project root:

```bash
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive Swagger UI. The generated OpenAPI document is at [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).

Run the asynchronous probe demo with `python -m examples.async_probe_demo` and the temporary SQLite CRUD demo with `python -m examples.sqlite_crud_demo`. Neither demo changes the application database.

Run `python scripts/seed_devices.py` from the project root to add the 15 demo devices. The script skips records whose name or IP address is already present, never overwrites existing devices, and reports inserted and skipped counts. New devices receive UUID string IDs.

## Dashboard

With the API running on `127.0.0.1:8000`, start the React dashboard in another terminal:

```bash
cd frontend
npm install
npm run build
npm run dev
```

Open the Vite URL shown in the terminal. The development server proxies `/devices` to the FastAPI application; the dashboard uses the returned records for the inventory and summary counts.

The dashboard also proxies `/analytics` and displays grouped device counts, alert counts, devices with repeated alerts, and the latest alert per device. The analytics endpoint counts all alert rows; per-device results include only alerts whose device exists. Latest alerts are ordered by timestamp and then ID. SQLite has no declared foreign key on `alerts.device_id`.

To demonstrate alert analytics with existing devices, run `python scripts/seed_alerts.py`. It creates four distinctly marked demo alerts, with two for one router when available, and skips existing demo messages on subsequent runs. Every invocation first backs up the database using SQLite's backup API to the ignored `backups/` directory and prints the path. To remove only those four exact demo messages, run `python scripts/seed_alerts.py --cleanup`; it also creates a backup first. Do not remove the backup until it is no longer needed. No device rows or unmarked alerts are modified.

Uvicorn is the ASGI server for the FastAPI application; ASGI supports async endpoints unlike the older synchronous WSGI interface. The probe's synchronous SQLAlchemy lookup runs inside an async handler as a small-lab trade-off; production code should use a synchronous route or an async database driver.

## Logging and tracing

Application events are JSON records with fields such as `event`, `level`, `timestamp`, `request_id`, and `device_id`. A request ID identifies one HTTP request; a device ID identifies the device across requests. Each response has an `X-Request-ID` header; safe client-supplied values of 1-64 letters, numbers, underscores, or hyphens are accepted, and other values are replaced.

INFO records successful operations and request completion, WARNING records handled 404/409 errors, and ERROR records unexpected failures with stack locations but no exception messages. Errors are re-raised for FastAPI to handle; Uvicorn's duplicate ASGI traceback is suppressed to avoid exposing exception messages. Request bodies and query strings are not logged. Exact case-insensitive fields named `password`, `token`, `api_key`, `authorization`, or `secret` are masked. Redaction is a last-resort safety net; do not log request bodies, personal data, nested secrets, or credentials. Uvicorn startup and access logs retain their normal format.

## Endpoints

- `POST /devices` registers a device and returns `201`.
- `GET /devices` lists registered devices.
- `GET /devices/summary` returns device totals, status counts, and sorted unique device types.
- `GET /devices/{device_id}` retrieves a device.
- `GET /devices/{device_id}/probe` returns a simulated reachability result without changing device state.
- `PATCH /devices/{device_id}/status` updates a device to `online` or `offline`.
- `GET /alerts` lists offline alerts. An alert is created when an existing device changes from `online` to `offline`.
- `GET /analytics/devices` returns device and alert analytics, including devices with no alerts and the latest alert per matching device.
- `GET /health` returns `{"status":"ok"}`.

Device types are `router`, `switch`, or `server`; IP addresses must be IPv4. Status defaults to `online` when omitted during registration.

`GET /devices` accepts optional `status`, `device_type`, and case-insensitive name `search` filters. Results are sorted by device ID before pagination. `limit` must be between 1 and 100 and `offset` must be nonnegative. Without either parameter, all matches are returned; an offset without a limit uses a default page size of 20.

## Tests

Run the service tests from the project root:

```bash
python -m pytest -q
```
