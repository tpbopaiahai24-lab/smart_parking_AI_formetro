# Verification report (2026-12-28)

This report records checks run against the uploaded project archive before publication.

## Results

- Python syntax compilation: **passed** for all 143 Python files.
- Backend test suite: **74 passed, 8 failed, 1 skipped**.
- Backend tests excluding the three CCTV/detection/recording workflow modules: **72 passed, 1 skipped**.
- Frontend production build: **not verified**. `npm run build` stopped at TypeScript setup because `vite/client` was unavailable in the environment after `npm ci` was interrupted. The frontend build must be rerun after a successful `npm ci`.

## Backend test failures

The eight failures are in:
- `tests/test_detection_api.py` (3)
- `tests/test_recordings.py` (4)
- `tests/test_system_workflows.py` (1)

The tested CCTV upload and processing endpoints currently require an explicit `X-Privacy-Consent: true` request header. The affected tests still call those endpoints without that header, and receive HTTP 400 before reaching the assertions they expect. This is consistent with the current API's privacy gate; the tests should be updated to explicitly supply consent where a test is intended to exercise an authorized CCTV workflow. The API privacy check was not removed or weakened.

Two test cases also assume successful recording creation and then raise `KeyError: 'id'` because the request was rejected by that same consent gate.

## Runtime requirements and limitations

- Live CCTV/RTSP processing requires a configured camera stream and the optional AI/video dependencies and model weights described in the project documentation.
- Database-backed integration requires a configured `DATABASE_URL`; the automated tests use temporary SQLite databases.
- My Parking personal endpoints require an identity provider and are not production-ready.
- No live Supabase, camera, RTSP stream, or trained model integration was exercised in this environment.

## Suggested next verification

1. In `backend`, install `requirements-dev.txt` and run `python -m pytest -q`.
2. Update the CCTV-related tests to send `X-Privacy-Consent: true` only in test cases explicitly simulating an authorized operator.
3. In `frontend`, run `npm ci`, then `npm run build` and `npm test`.
