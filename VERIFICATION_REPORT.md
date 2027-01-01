# Verification report (2027-01-02)

Checks run on Linux with Python 3.13 and Node.js 22.

| Check | Result |
| --- | --- |
| Backend tests (`python -m pytest -q`) | 146 passed, 1 skipped |
| Frontend tests (`npm test`) | 17 passed |
| Frontend production build | Passed |
| `start_local.py --demo` from a clean copy, SQLite | Started and served the app |
| PostgreSQL 16: migrations up and down, import, forecast | Passed |
| Browser run: HEIC photo, MKV video, bay marking, map update, CSV import, analytics | Passed with no browser errors |
| Accuracy and forecast error | See the tables in [README](README.md) |

## Not verified

- Windows and macOS.
- Live RTSP cameras and Ultralytics tracking.
- Hosted Supabase.
- Accuracy at any site other than the CNRPark+EXT car parks.
- My Parking server history, which needs a login provider that does not exist yet.

Earlier report (2026-12-28): 8 backend tests failed because they did not send the privacy-consent header, and the frontend build had not been verified. Both are resolved.
