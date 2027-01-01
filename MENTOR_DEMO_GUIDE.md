# SmartPark AI mentor demo

## Before the meeting

Start the application using [the deployment guide](DEPLOYMENT_GUIDE.md). Check API health and database readiness. Use an actual registered facility and a video you are permitted to use. The database was unavailable during the Phase 11 check, so confirm it is available before promising a live data demonstration. If unavailable, show the application shell and explain the limitation.

## Suggested sequence

1. Open Overview and introduce the facility, recorded-video and analytics workflows.
2. Show a real facility and its zones or slots when available. If the catalog is empty, explain the empty state.
3. Open Photo & Video, select the facility, upload a photo or video, outline the bays and press Save and analyse.
4. Start processing and show the real job status. Open the result when processing completes. Processing time depends on hardware and footage.
5. If diagnostics are enabled in the local demonstration environment, run a diagnostic comparison and show its actual report. Candidate counts do not establish accuracy.
6. Open Analytics and Availability Forecasts. Explain that insufficient history produces no forecast. Distinguish uncertain and estimated observations from confirmed availability.
7. Open Recommendations. Explain that stale or missing observations and estimated-only availability do not establish eligibility.
8. Open My Parking. Explain that account history is unavailable until a real identity provider is integrated.

## Honest fallback

The earlier read-only parkinglot.mp4 smoke check completed but returned zero vehicle and bay detections at its sampled times. This is a processing demonstration, not a detection-accuracy result. If the database is unavailable, do not present a successful upload, recommendation or saved session. Show the documented test results and explain what remains blocked.

Do not substitute fabricated counts, forecasts, accounts or camera feeds.
