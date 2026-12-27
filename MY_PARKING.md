# My Parking persistence

## Architecture

My Parking uses the FastAPI personal-session API and SQLAlchemy. Facility, zone and slot references use the existing catalog. Personal records have a separate table because the legacy parking-session table requires a registered vehicle and is exposed through shared endpoints. Existing legacy routes are unchanged.

Revision 0007 adds personal_parking_sessions, its foreign keys, timestamps, state and time checks, and indexes for history and active vehicle uniqueness. It does not modify existing rows. The owner reference is an opaque string because the project has no user table.

## Identity dependency

The project has no verified authentication provider. The new routes currently return HTTP 503 with an explicit message until an authenticated identity provider is integrated at the current_parking_owner dependency. No shared or client-supplied identity is used. Tests supply isolated identities through dependency overrides only. The frontend displays the error and never falls back to browser storage.

The service accepts an owner reference from that dependency and uses it for personal-session queries. A real identity integration is required before users can use this feature. The tests do not verify a real login flow.

## Endpoints

The prefix is /api/v1/my-parking/sessions.

- POST creates a session with facility_id, optional zone_id and slot_id, nickname, notes and timezone-aware started_at.
- GET returns paginated history. Filters include status, nickname, facility_id, start and end. Start is inclusive and end is exclusive.
- GET /current returns active sessions.
- GET /{session_id} returns a session.
- PATCH /{session_id}/complete accepts an optional ended_at.
- DELETE /{session_id} deletes a session.

A slot can be omitted. When supplied without a zone, its zone is inferred from the catalog. Conflicting references are rejected. An active nickname can only be used once per owner. An omitted nickname represents one unnamed vehicle per owner.

## Windows PowerShell

From the project root, in separate terminals

```powershell
cd backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
cd frontend
npm.cmd run dev
```

Open http://localhost:5173/my-parking. The identity dependency must be integrated before personal records can be used.

After configuring DATABASE_URL in backend/.env and reviewing revision 0007, an operator can apply the migration explicitly

```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
```

No migration is automatically applied. Back up and review the target database before applying migrations. Downgrading 0007 drops the new table and its records.

## Verification

```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -q
```

```powershell
cd frontend
npm.cmd test
npm.cmd run build
```

Backend tests use isolated SQLite databases and apply migrations there. Frontend tests mock API responses. Supabase connectivity and production CRUD require separate verification.
