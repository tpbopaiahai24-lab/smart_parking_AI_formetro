# Verification report (2027-01-02)

Checks run on Linux (Python 3.13, Node.js 22), and on every push by GitHub Actions on Windows 11, Windows Server and Ubuntu.

| Check | Result |
| --- | --- |
| Backend tests (`python -m pytest -q`) | 146 passed, 1 skipped |
| Frontend tests (`npm test`) | 17 passed |
| Frontend production build | Passed |
| `start_local.py --demo` from a clean copy, SQLite | Started and served the app |
| Windows 11 (build 26200), 64-bit Python 3.13, started from PowerShell; Windows Server 2022 and 2025 with Python 3.11, 3.14 and 3.15. Folder with spaces and Hindi letters | `start_windows.bat` started the app; photo and video analysis, data import, every page except My Parking in Microsoft Edge, and all tests passed |
| Windows, second start and `Ctrl+C` | Started in 7 seconds and stopped with nothing left running |
| PostgreSQL 16: migrations up and down, import, forecast | Passed |
| Browser run: HEIC photo, MKV video, bay marking, map update, CSV import, analytics | Passed with no browser errors |
| Accuracy and forecast error | See the tables in [README](README.md) |

## Not verified

- macOS, and Windows 10. Windows 11 was tested on GitHub's machines, which have ARM processors, not on an Intel or AMD laptop.
- My Parking on Windows.
- Live RTSP cameras and Ultralytics tracking.
- Hosted Supabase.
- Accuracy at any site other than the CNRPark+EXT car parks.
- My Parking server history, which needs a login provider that does not exist yet.

Earlier report (2026-12-28): 8 backend tests failed because they did not send the privacy-consent header, and the frontend build had not been verified. Both are resolved.
