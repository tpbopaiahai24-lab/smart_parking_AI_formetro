# Sensor health and data quality

`GET /api/v1/sensors/health?facility_id=1` summarizes the last seven days of
slot-linked occupancy records. It flags missing or stale observations, repeated
unchanged states, rapid state switching, and low recent confidence. The API
labels stuck and flickering results as **suspected** because a quiet bay or a
legitimate state change can look similar without an independent sensor signal.

The Analytics page displays the counts and affected bays. Empty history means
unmonitored or unrecorded data; it does not prove hardware failure. This first
version uses existing occupancy records and does not require a migration.
