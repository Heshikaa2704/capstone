# Security assessment: Hands-on 9

This assessment describes the application after the authentication and frontend login steps. The optional demo-user seed adds only missing accounts and leaves existing users unchanged. The React application keeps the token and profile in memory only, clears them on logout or refresh, and sends bearer tokens only to same-origin API paths. Real-account browser checks are pending until local passwords are configured and accounts are seeded.

| Area | Classification | Evidence and limits |
| --- | --- | --- |
| Authentication | Already protected, with limits | Login verifies Argon2 hashes; protected routes require signed, unexpired tokens and an active user. Health, login, and documentation remain public. Add rate limiting before deployment. |
| Authorization | Already protected, with limits | All data reads require an active user; device registration and status updates require an admin. Role is read from the database for every request. The dashboard hides write controls for viewers, but the backend is the security boundary. |
| Validation | Already protected, with limits | Pydantic validates IPv4 addresses, device types and statuses, and nonempty bounded device IDs and names; FastAPI constrains pagination. Login validation errors do not echo request data. |
| SQL queries | Already protected, with limits | The application repositories construct SQLAlchemy expressions and bind values instead of concatenating request data into SQL. Future raw SQL requires separate review. |
| XSS | Already protected, with limits | React renders device and alert strings as text; the inspected dashboard does not use `dangerouslySetInnerHTML`. Future HTML rendering and external content require review. |
| Error handling | Already protected, with limits | Unexpected errors return a generic 500 response with a request ID; application logs record stack locations without exception messages. Other deployment-level error handlers require review. |
| Secrets | Requires review | A random local signing key is generated when absent and stored in ignored `.env`; production secret provisioning, rotation, backups, and TLS require deployment-specific controls. Password hashes and bearer tokens must not be logged. |
| Logging | Already protected, with limits | Request IDs are validated, and selected top-level sensitive fields are redacted. Nested or differently named secrets are not automatically protected; never log credentials, request bodies, or bearer tokens. |
| CORS | Already protected, with limits | Explicit configured origins, required methods, and headers are allowed; wildcard origins are rejected. Review production origins and credential policy. CORS is not authentication. |
| Security headers | Already protected, with limits | Responses set `nosniff`, `DENY`, and `strict-origin-when-cross-origin`; review additional headers and TLS at the deployment boundary. |

The SQLite database has `devices`, `alerts`, and `users` tables; the alert device ID is not a declared foreign key. SQLite has no native timezone-aware datetime type, so the user model stores UTC values and restores their UTC timezone on reads. The probe is simulated and does not change device state.

The local demo runs over HTTP and has no MFA, refresh tokens, individual token revocation, password reset, or production login rate limiting. These controls and deployment-specific TLS and secret management must be addressed before production use.