# Device API

A small modular FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the repository stores records in SQLite, and the events module creates alerts when a device goes offline. The application code is in [`fastapiCapstone-/`](fastapiCapstone-/).

Device and alert data is stored in `fastapiCapstone-/netpulse.db` and persists across server restarts. A status change and its offline alert are committed or rolled back together.

## Setup

From the repository root, create and activate a virtual environment, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r fastapiCapstone-/requirements.txt
```

## Run

Start the development server from the application directory:

```bash
cd fastapiCapstone-
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive Swagger UI. The generated OpenAPI document is at [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).

Run the standalone asynchronous probe timing demo from `fastapiCapstone-` (no API server required):

```bash
cd fastapiCapstone-
python -m examples.async_probe_demo
```

Run the SQLite CRUD demonstration from `fastapiCapstone-`; it uses a disposable temporary database and never modifies the app database:

```bash
python -m examples.sqlite_crud_demo
```

## Runtime

Uvicorn is the ASGI server that runs the FastAPI ASGI application. ASGI supports asynchronous endpoints such as the simulated probe, unlike the older synchronous WSGI interface. The probe route performs a synchronous SQLAlchemy lookup inside its async handler; this is a small-lab trade-off. For production, keep synchronous database work in a synchronous route/dependency or use an async SQLAlchemy driver and session.

## Endpoints

- `POST /devices` registers a device and returns `201`.
- `GET /devices` lists registered devices.
- `GET /devices/summary` returns device totals, status counts, and sorted unique device types.
- `GET /devices/{device_id}` retrieves a device.
- `GET /devices/{device_id}/probe` returns a simulated reachability result without changing device state.
- `PATCH /devices/{device_id}/status` updates a device to `online` or `offline`.
- `GET /alerts` lists offline alerts. An alert is created when an existing device changes from `online` to `offline`.
- `GET /health` returns `{"status":"ok"}`.

Device types are `router`, `switch`, or `server`; IP addresses must be IPv4. Status defaults to `online` when omitted during registration.

## Tests

Run the service tests from the repository root:

```bash
python -m pytest -q
```
