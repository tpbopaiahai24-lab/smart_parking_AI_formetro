# Smart Parking Availability and Vehicle Localization System (prototype)

Working prototype of the mini project. It is software only: a simulator and video files stand in for physical sensors, so no hardware is needed.

## Run
```
pip install -r requirements.txt            # app and tests
pip install -r requirements-ml.txt         # optional: LSTM forecast and experiments
pip install -r requirements-vision.txt     # optional: camera / YOLO module
python simulator.py backfill     # 14 days of SIMULATED history for analytics
python app.py                    # open http://127.0.0.1:5000
python simulator.py live         # in a second terminal: live simulated sensor updates
python -m pytest -q tests        # 41 tests
```

## What works
- Live availability for two facilities, by floor (page: Availability)
- Slot suggestion: nearest free slot to the entrance, optional floor filter (Find and park)
- Parking record and car locator: floor, zone, slot (Where is my car); plates stored as a hash plus a masked hint
- Double-booking protection (409 if a slot is taken) and stale-sensor detection (no update for 10 min: slot is greyed out and never suggested)
- Analytics: average occupancy by hour, peak hours, and a time-of-day-average 30-minute forecast

## API
GET /api/facilities, /api/availability?facility=, /api/recommend?facility=&floor=, /api/locate?plate=, /api/analytics?facility=, /api/forecast?facility=&minutes=
POST /api/sensor (slot_id, status, or a list), /api/park (plate, slot_id), /api/leave (plate)

Any data source (the simulator, the camera module, or a real sensor later) only needs to POST {"slot_id": 3, "status": "occupied"} to /api/sensor.

## More features (operator tools, directions, alerts)
- **Bay types:** accessible (♿) and EV-charger (⚡) bays. Suggestions skip them unless you ask for that type (`/api/recommend?kind=accessible`).
- **Directions and floor plan:** turn-by-turn steps from the gate to a bay, or to your parked car (`/api/route?slot_id=` or `?plate=`), drawn on a
  schematic floor plan (`/api/floorplan`). Distances match the stored bay distance. The plan is schematic, not a survey of a real building.
- **Congestion alerts:** busy (80% taken or reserved), full (95%), a full floor, or a data feed that has gone quiet (`/api/alerts`, thresholds
  `ALERT_WARN` and `ALERT_FULL`). Shown as banners in the app.
- **Quietest time to arrive:** expected occupancy for the next hours and the quietest half hour (`/api/besttime`).
- **Operator tab (login needed if `OPERATOR_PASSWORD` is set):** usage statistics (stay length, turnover, busiest bays), active reservations with
  release, close or reopen bays for maintenance, change bay type, force release, and an audit log of every operator action.
- **API list:** `GET /api/docs` lists every route, its method, who can call it, and what it does.
- **Deployment files:** `Dockerfile`, `docker-compose.yml` and a GitHub Actions test workflow. The Docker files have not been run in the environment
  where this was built, so test them on your machine.

## Computer vision: CCTV video, YOLO and slot mapping (`vision/`)
```
python vision/synth.py                                   # writes sample slots, empty-lot image and a demo video
python vision/monitor.py --source vision/samples/demo_lot.mp4 --slots vision/samples/slots.json \
    --method hybrid --reference vision/samples/empty_lot.jpg --api http://127.0.0.1:5000 --facility 1 --out annotated.mp4
python vision/evaluate.py 40 --video                     # accuracy tables
```
Pipeline: OpenCV reads the video, file, webcam index or RTSP url, **YOLOv8** detects cars, motorcycles, buses and trucks, and each
vehicle's ground footprint is mapped to a slot polygon (one vehicle per slot, duplicates removed). A debounce filter stops one bad frame
flipping a slot. Changes are pushed live to `/api/sensor`, and arrive/leave events with the vehicle's floor position go to
`/api/camera/event` (read back with `GET /api/camera/events`). Three methods: `yolo`, `classical` (difference to an empty-lot image, no neural
network, runs on a small board), and `hybrid` (YOLO plus the classical check for vehicles YOLO misses).
- Define slots for your camera in a JSON file (`vision/slots.py`: `grid_slots(...)`, or `annotate_with_mouse(...)` to click the corners).
  Labels must match the database (F1-A1, F1-B3, ...). Add a `homography` to get vehicle positions in metres on the floor plan.
- Vehicles driving in the aisle are reported with their nearest slot and floor position (vehicle localization from video).
- YOLO weights (`yolov8n.pt`) download automatically on first run. Use a larger model such as `yolov8s.pt` for real footage.
- Tested only on generated scenes (bus photographs pasted into a drawn lot), not real CCTV footage. On those, a quick run gave per-slot accuracy of
  about 91% (YOLO alone, it misses some vehicles), 100% (classical, hybrid); on the 40 s demo video the debounced state was 98% correct
  with changes noticed about 0.5 s late. Real footage (angles, shadows, night, rain, occlusion) will be harder. Check on your own camera and tune
  `--conf`, the overlap threshold and the classical threshold. Not done: licence-plate reading, so a camera arrival is not tied to a driver's plate.

## Reservations
Drivers can hold a free slot for 15 minutes (`RESERVE_MINUTES`). Held slots show as reserved, are not suggested to others,
and are released automatically if the driver does not arrive (no-show). Booking is atomic, so two drivers cannot get the same
slot (tested with 8 simultaneous requests). One active reservation per vehicle; it can be cancelled.
API: POST /api/reserve, POST /api/reserve/cancel, GET /api/reserve?plate=

## Localization simulation (VeLoc-lite)
```
python localization/veloc_lite.py        # 200 simulated drives
```
Simulates noisy phone speed and heading while a car drives from the entrance to a spot, then compares plain dead reckoning with a
particle filter that uses the garage map and turn landmarks. It also reports how often the true slot is among the 3 or 5 nearest
candidate slots, which is the point of pairing it with the slot sensors. It uses SIMULATED traces, so the errors are not comparable
with the paper's field results. Real phone data from a garage is needed for that.

## Forecasting experiment (LSTM vs baselines)
```
python forecast/train_eval.py --synthetic        # pipeline test on SYNTHETIC data (about 20 s)
python forecast/train_eval.py --csv lot.csv      # real data
```
Compares persistence, time-of-day average, SVR, LSTM and LSTM with weather at 10, 20 and 30 minutes
(MAE and RMSE in occupancy percentage points, time-ordered 70/15/15 split). The CSV needs one lot per
file with columns `timestamp, occupied, total` and optionally `temperature, wind_speed, pressure, humidity`.
The Melbourne bay-sensor data is per bay, so aggregate it to occupied/total per lot per time step first.
Results on synthetic data only show the code works. Do not report them as findings.

## Security and the LSTM forecast in the app
- Set `INGEST_KEY` and sensors, simulator and camera must send it as `X-API-Key` (`--api-key` for the camera monitor). Set `OPERATOR_PASSWORD`
  and analytics, forecasts and camera logs need a login (Analytics tab asks for the password; token lasts 8 hours; set `SECRET_KEY` too).
  Both are off by default for local development. Turn them on for any shared use.
- `python forecast/serve.py train` (or POST /api/forecast/train as operator) trains one small LSTM per facility on the stored history.
  `GET /api/forecast?facility=1&minutes=30&model=lstm` then uses it (10, 20 or 30 minutes); the Analytics tab does this automatically and
  falls back to the time-of-day average. Trained on simulated history here, so the numbers are not real findings.

## Not done yet
- Real-data results: the LSTM experiment has only been run on synthetic data. Download the Melbourne data, aggregate it to one lot, and run it.
- Localization is only simulated; the live locator still uses the slot the driver confirms. Needs real phone sensor traces.
- React front end and MySQL/PostgreSQL (uses plain HTML and SQLite for now).
- The history data from `backfill` is synthetic and only for demonstration.
