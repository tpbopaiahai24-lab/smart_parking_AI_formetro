# Privacy controls

- CCTV upload, recorded-video processing, and RTSP start require an explicit
  per-action confirmation that the operator is authorized and consents to the
  configured retention policy.
- `PRIVACY_RECORDING_RETENTION_DAYS` defaults to 30. The backend checks hourly
  and deletes completed, errored, or unprocessed uploads older than that limit,
  along with their sampled frame rows and local files. Set it to `0` to disable
  automatic server-side recording deletion. Active jobs are excluded.
- Plate OCR requires consent for each request and does not persist image or
  recognized text.
- My Parking includes a browser-local car finder with explicit consent,
  optional photo/notes/level, phone motion estimates, configurable automatic
  expiry, a downloadable privacy report, and delete controls. These data stay
  in IndexedDB on that browser and do not require server identity.
- The privacy report endpoint describes configured retention without returning
  any individual data. Authentication and role-based access controls remain
  required before public deployment.
