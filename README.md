# Device API

A small modular FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the repository stores records in SQLite, and the events module creates alerts when a device goes offline.

Device and alert data is stored in `netpulse.db` in the project root and persists across server restarts. A status change and its offline alert are committed or rolled back together. The in-memory repository remains available for isolated tests.

Hands-on 9 adds the [security assessment](SECURITY_ASSESSMENT.md), a `users` table, JWT login, and server-side role checks. The table is created on application startup without replacing existing tables. Usernames are unique, roles are restricted to `admin` or `viewer`, and user creation timestamps are stored in UTC.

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

On first startup, if no `JWT_SECRET_KEY` is provided in the environment or project `.env`, the application generates a random key in the ignored `.env` file. Keep this file private and back it up separately from source. An explicitly configured key must be at least 32 bytes; provision a strong shared key before starting multiple workers or deploying. Rotating it invalidates existing tokens. `.env.example` lists supported variables without containing a real key. `CORS_ORIGINS` is a comma-separated list of explicit frontend origins; defaults are `http://127.0.0.1:5173` and `http://localhost:5173`.

Passwords are stored as salted Argon2 hashes and checked against the submitted password; hashes are not reversible credentials. JWTs are signed with HS256, not encrypted: the signature verifies integrity while the 30-minute expiration limits token lifetime. Do not put secrets in JWT claims. Each request reloads the user and current role, so disabling or deleting a user and changing a role take effect immediately. Tokens are not individually revocable. Use HTTPS, protect the signing key, and add an appropriate login rate limit before deployment.

For local demonstration, set `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` privately in the ignored `.env` file, each 12-1024 characters. Never put passwords in chat, committed files, screenshots, or command-line arguments. Run `python -m scripts.seed_users` twice: it creates active `demo_admin` and `demo_viewer` accounts if missing and skips existing usernames without changing their hashes, roles, or active status. A skipped account may have different credentials or permissions and must be checked separately. Changing `.env` passwords does not reset existing accounts. These accounts are for local practice only.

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

The React application starts at a login screen and calls `/auth/login`, followed by `/auth/me`. The access token and profile live only in memory; a browser refresh or logout clears the session and requires another login. A 401 returns to login, while a 403 displays a permission error. Admins can register devices and change status; viewers have read-only controls. The backend remains the authorization boundary. The Vite proxy also forwards `/auth` and `/alerts` to the API. Successful login requires the local accounts to be provisioned first.

The dashboard also proxies `/analytics` and displays grouped device counts, alert counts, devices with repeated alerts, and the latest alert per device. The analytics endpoint counts all alert rows; per-device results include only alerts whose device exists. Latest alerts are ordered by timestamp and then ID. SQLite has no declared foreign key on `alerts.device_id`.

To demonstrate alert analytics with existing devices, run `python scripts/seed_alerts.py`. It creates four distinctly marked demo alerts, with two for one router when available, and skips existing demo messages on subsequent runs. Every invocation first backs up the database using SQLite's backup API to the ignored `backups/` directory and prints the path. To remove only those four exact demo messages, run `python scripts/seed_alerts.py --cleanup`; it also creates a backup first. Do not remove the backup until it is no longer needed. No device rows or unmarked alerts are modified.

Uvicorn is the ASGI server for the FastAPI application; ASGI supports async endpoints unlike the older synchronous WSGI interface. The probe's synchronous SQLAlchemy lookup runs inside an async handler as a small-lab trade-off; production code should use a synchronous route or an async database driver.

## Logging and tracing

Application events are JSON records with fields such as `event`, `level`, `timestamp`, `request_id`, and `device_id`. A request ID identifies one HTTP request; a device ID identifies the device across requests. Each response has an `X-Request-ID` header; safe client-supplied values of 1-64 letters, numbers, underscores, or hyphens are accepted, and other values are replaced.

INFO records successful operations and request completion, WARNING records handled 404/409 errors, and ERROR records unexpected failures with stack locations but no exception messages. Errors are re-raised for FastAPI to handle; Uvicorn's duplicate ASGI traceback is suppressed to avoid exposing exception messages. Request bodies and query strings are not logged. Exact case-insensitive fields named `password`, `token`, `api_key`, `authorization`, or `secret` are masked. Redaction is a last-resort safety net; do not log request bodies, personal data, nested secrets, or credentials. Uvicorn startup and access logs retain their normal format.

## Endpoints

- Public: `GET /health`, `POST /auth/login`, `/docs`, and `/openapi.json`.
- Authenticated admin or viewer: `GET /auth/me`, all `GET /devices` routes including the simulated probe, `GET /alerts`, and `GET /analytics/devices`.
- Admin only: `POST /devices` and `PATCH /devices/{device_id}/status`.

`POST /auth/login` accepts JSON with `username` and `password`, and returns an access token and bearer token type. Send the token as `Authorization: Bearer <token>` on protected requests. Missing or invalid credentials produce a generic 401 with `WWW-Authenticate: Bearer`; insufficient role produces 403. The user profile never includes a password hash.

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
