# 🚗 SmartPark AI

### AI-powered smart parking management, CCTV vehicle analytics & parking-space intelligence

<p align="center">
  <strong>Turning parking-camera footage into actionable parking insights.</strong>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-Frontend-61DAFB?logo=react&logoColor=black">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-Application-3178C6?logo=typescript&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white">
  <img alt="Computer Vision" src="https://img.shields.io/badge/Computer%20Vision-YOLO%20%7C%20OpenCV-8A2BE2">
  <img alt="Database" src="https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-4169E1?logo=postgresql&logoColor=white">
</p>

<p align="center">
  <img alt="Dashboard with bay counts and facility status (demo data)" src="docs/images/dashboard.jpg" width="820">
</p>

## 🚀 Quick start

### Windows

1. Install [Python 3.11 or newer](https://www.python.org/downloads/) and tick **Add python.exe to PATH**. Install the LTS version of [Node.js](https://nodejs.org).
2. Download this project (**Code → Download ZIP**) and extract it, or clone it with Git.
3. Double-click **`start_windows.bat`**. For sample data, open a terminal in the folder and run `.\start_windows.bat --demo` instead.

The first start takes a few minutes. Your browser then opens the app. Keep the black window open while you use it, and press `Ctrl+C` in it to stop.

| Problem | Fix |
| --- | --- |
| "Windows protected your PC" | The file came from the internet. Choose **More info → Run anyway** if you trust this copy. |
| Python or Node.js was not found | Install it as in step 1, then open a **new** window. |
| Port 8000 or 5173 is already in use | Close the other SmartPark window. |
| `DLL load failed while importing cv2` | Windows N editions need the **Media Feature Pack** (Settings → Optional features). |

### macOS and Linux

Needs Python 3.11+ and Node.js 20.19+ (or 22.12+).

```bash
git clone https://github.com/tpbopaiahai24-lab/smart_parking_AI_formetro.git
cd smart_parking_AI_formetro
python start_local.py --demo
```

Your browser opens http://localhost:5173. The first run installs the packages, creates a local SQLite database and downloads the optional 34 MB vehicle finder.

**Find free bays in a photo or video:** open **Photo & Video** → choose a facility → upload → outline a row of bays with four clicks → **Save and analyse**.

| Mark bays once per camera | See free, occupied and uncertain bays |
| --- | --- |
| ![Bay editor](docs/images/bay-editor.jpg) | ![Analysis results](docs/images/analysis-results.jpg) |

<sub>Car-park pictures: [CNRPark+EXT](https://github.com/fabiocarrara/deep-parking) dataset, used under ODbL. Facilities shown are demo data.</sub>

---

## 🌟 Project overview

**SmartPark AI** is a smart parking platform that brings together parking-facility management, CCTV-based vehicle processing, parking-bay analysis, occupancy history, demand forecasting and facility recommendations.

The project is designed to help operators understand parking activity using existing camera footage and structured parking data. It combines a web application and REST API with optional computer-vision models and data-analysis workflows.

The platform includes two complementary types of camera intelligence:

- **Camera-level vehicle estimation:** detects and tracks vehicles in recorded video or a configured RTSP stream, then estimates stationary vehicles and remaining capacity for that camera.
- **Bay-level occupancy analysis:** classifies each marked parking bay as free, occupied or uncertain with the included model. Bays are marked once per camera view; automatic bay detection needs a model that you train yourself.

These outputs have different meanings. A camera-level estimate is not a count of individually identified empty spaces. Bay-level results depend on the camera view, model confidence and bay annotations. The application keeps uncertain results distinct from confirmed observations.

## ✨ Highlights

| Capability | What it does |
| --- | --- |
| 🅿️ Parking management | Organises facilities, zones, slots, cameras, vehicles and parking sessions. |
| 🎥 Photo & video analysis | Accepts most photo formats (JPG, PNG, HEIC, WebP, TIFF, BMP, GIF, AVIF, JPEG 2000) and video formats (MP4, MOV, AVI, MKV, WebM, WMV, FLV, MPEG, TS, 3GP, OGV). The content is checked, not the file name. |
| 📊 Data import | Reads past occupancy from Excel, CSV, TSV or JSON and recognises the columns. |
| 🔥 Busy hours | Weekday-by-hour heatmap in local time. |
| 📡 Camera processing | Supports configured RTSP sources and camera-level vehicle monitoring. |
| 🚘 Vehicle detection & tracking | Uses YOLO detections and ByteTrack IDs to follow vehicles across processed frames. |
| 🧩 Parking-bay detection | Optionally locates parking bays with a segmentation model that you train. None is included. |
| 🟢 Occupancy classification | A small included model classifies marked bays as free, occupied or uncertain on an ordinary CPU. |
| ✍️ Bay marking | Outline a whole row with four clicks, adjust corners, and save the layout so new files from that camera reuse it. |
| 🕒 Historical analytics | Builds occupancy trends from eligible recorded observations. |
| 📈 Forecasts | Chooses the best method per facility by testing it on that facility's own past. |
| 📍 Facility recommendations | Filters and ranks facilities using confirmed availability and requested parking requirements. |
| 🛡️ Privacy controls | Consent before processing and automatic deletion of old uploads. People and number plates are **not** blurred. |
| 🧪 Diagnostics & experiments | Provides model diagnostics, training workflows and reproducible data experiments. |

## 🆕 Operator console

| Page | What it does |
| --- | --- |
| Overview | Live bay counts, occupancy donut and per-facility status |
| Parking Map | Visual bay grid by floor and zone; change status, find a free bay, add bays in bulk |
| Entry & Exit | Check vehicles in and out, estimate fees, print an exit slip, export history as CSV |
| Photo & Video | Upload, mark bays, see results, timeline of arrivals and departures, CSV export, update the map |
| Data Import | Preview and load past occupancy from Excel, CSV, TSV or JSON |
| Analytics | Occupancy history, busy-hours heatmap and facility comparison |
| Availability Forecasts | 30, 60 and 120 minute forecasts, with their measured error at that facility |

Also: light and dark themes, and `Ctrl+K` quick search. Fees are estimates only and no payment is processed. Vehicle plates are stored by the API, which has no authentication yet, so do not expose it publicly.

![Parking map](docs/images/parking-map.jpg)

For demonstration data, start the API and run `python tools/seed_demo.py` from `backend/`. Every record it creates is labelled DEMO.

## 🧠 How it works

```mermaid
flowchart TD
    A[Photos and videos] --> B[Check format and decode]
    B --> C[Marked bays or saved camera layout]
    C --> D[Included occupancy model]
    D --> E[Free / occupied / uncertain]
    B --> F[Optional vehicle finder]
    F --> G[Vehicle count and bay suggestions]
    R[Live RTSP camera] --> Y[YOLO + ByteTrack]
    Y --> Z[Camera-level vehicle estimate]
    X[Excel, CSV, TSV, JSON] --> I[Data import]
    O[Parking map and gate] --> K[(SQLite or PostgreSQL)]
    E --> K
    G --> K
    Z --> K
    I --> K
    K --> L[Analytics and busy hours]
    K --> M[Forecasts tested on each facility's past]
    K --> N[Recommendations]
```

### Processing workflows

**1. Vehicle monitoring**

1. Select a registered camera and configure its parking capacity.
2. Upload a recorded video or start the configured RTSP source.
3. The backend samples frames and runs vehicle detection.
4. ByteTrack IDs associate detections across frames.
5. Stationary-vehicle logic and smoothing produce a camera-level estimate.
6. The monitoring interface displays the job state and available preview information.

**2. Photo and recorded-video bay analysis**

1. Select a facility and upload a supported photo or video.
2. The recording is sampled for analysis.
3. Bays come from your outlines or the camera's saved layout. Without either, vehicles are counted if the vehicle finder is installed.
4. The occupancy classifier evaluates the bay crops.
5. Results include per-bay classifications and confidence information; uncertain results should not be treated as confirmed availability.

**3. Analytics and recommendations**

Historical analytics uses eligible, timestamped observations. Forecasts are only returned when the configured data sufficiency and evaluation requirements are met. Recommendations prioritise eligible facilities and confirmed availability; forecasts do not independently establish that a space is currently available.

---

## 🖥️ Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend/API | Python, FastAPI |
| Data access & migrations | SQLAlchemy, Alembic |
| Local database | SQLite |
| Configurable hosted database | PostgreSQL / Supabase |
| Computer vision | OpenCV (included occupancy model, YOLOX vehicle finder), Ultralytics YOLO for live cameras |
| Object tracking | ByteTrack |
| Model development | PyTorch, YOLO11 detection / segmentation / classification workflows |
| Data processing | Python, CSV-based experiment pipelines |

## 📂 Repository structure

```text
smart_parking_AI_formetro/
│
├── backend/
│   ├── app/
│   │   ├── api/                 # API routes
│   │   ├── db/                  # Database integration
│   │   ├── services/            # Application and AI services
│   │   └── assets/              # Included bay-occupancy model
│   ├── models/                  # Optional downloaded models (not in Git)
│   ├── tools/                   # Demo data and model download
│   ├── training/                # Model training scripts and guides
│   ├── experiments/             # Data and model experiments
│   ├── AI_PROCESSING.md         # Vehicle-processing setup
│   ├── RECORDED_VIDEO.md        # Photo/video analysis guide
│   ├── PARKING_ANALYTICS.md     # Historical analytics and forecasts
│   └── PARKING_RECOMMENDATIONS.md
│
├── frontend/                    # React + TypeScript web application
├── docs/images/                 # README screenshots
├── datasets/                    # Dataset summaries and experiment data
├── legacy-prototype/             # Earlier prototype and sample assets
├── start_windows.bat             # Windows: double-click to start
├── start_local.py                # Local launcher for any system
├── SYSTEM_INTEGRATION.md
├── DEPLOYMENT_GUIDE.md
├── MENTOR_DEMO_GUIDE.md
├── PRODUCTION_READINESS.md
└── README.md
```

*Some raw datasets and sample media are optional and may not be present in every source bundle. See [Optional Datasets](OPTIONAL_DATASETS.md) before running data experiments.*

## ⚡ Getting started

### Prerequisites

- Python **3.11 or newer**
- Node.js **20.19+ or 22.12+**, with npm
- Git
- Optional: compatible model checkpoint files for the AI workflows
- Optional: access to an RTSP camera for live-source testing

### Option A — Start the local application

The repository includes a local launcher. From the project root:

```bash
python start_local.py
```

The first run installs everything and creates a local SQLite database. Add `--demo` for sample facilities. When the services are running, open:

- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:8000
- **Interactive API docs:** http://localhost:8000/docs

For a first walkthrough, open **Photo & Video**, select or create a facility, upload a photo or video, outline the bays and press **Save and analyse**. For an end-to-end demonstration sequence and honest fallback guidance, see [Mentor Demo Guide](MENTOR_DEMO_GUIDE.md).

### Option B — Run the backend and frontend separately

#### 1. Backend setup

From the repository root, in Windows PowerShell:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Configure `backend/.env` for the database you intend to use. Then apply migrations and start the API:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

#### 2. Frontend setup

Open a second terminal from the repository root:

```powershell
Set-Location frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm install
npm run dev
```

Open http://localhost:5173. Set `VITE_API_BASE_URL` in `frontend/.env` if the backend is hosted at a different address. Do not place database credentials in frontend environment variables.

### Optional — PostgreSQL / Supabase

SQLite is suitable for local development. PostgreSQL/Supabase can be configured through the backend environment:

1. Create a Supabase project and obtain its PostgreSQL connection string.
2. Copy `backend/.env.example` to `backend/.env` if needed.
3. Set `DATABASE_URL` to the connection string and configure the application environment.
4. Run the connection check and review the migration target before applying migrations.

See [System Integration](SYSTEM_INTEGRATION.md) for connection details, migration guidance and verification steps. Keep `.env` files private. Never commit database passwords, service-role keys or other secrets.

---

## 🔌 API overview

The REST API is versioned under `/api/v1`. Core resource groups include:

| Resource | Typical operations |
| --- | --- |
| Facilities | List, create, retrieve and delete facilities |
| Zones | List, create and retrieve zones |
| Slots | List, create, retrieve and update slot status |
| Cameras | List, create, retrieve and update camera status and capacity |
| Vehicles | List, create and retrieve vehicles |
| Parking sessions | Create sessions and close active sessions |
| Occupancy | Read occupancy records and summaries |
| Recordings | Upload, process and inspect recorded media |
| Recommendations | Retrieve eligible facilities and evaluate recommendation behaviour |

The interactive API documentation at **http://localhost:8000/docs** is the source of truth for the running backend's request schemas and available routes. Feature-specific workflows are documented in the guides below.

## 🤖 AI models and configuration

| Model | Role | Included? |
| --- | --- | --- |
| `backend/app/assets/bay_occupancy.onnx` (0.3 MB) | Free/occupied decision for marked bays | Yes |
| `yolox_s.onnx` | Counts vehicles in photos, suggests occupied bays | Downloaded by `start_local.py` or `python tools/get_models.py` |
| `yolo11n.pt` | Live camera tracking | `python tools/get_models.py --live`, plus `requirements-ai.txt` |
| `parking-bays.pt`, `bay-occupancy.pt` | Optional automatic bay detection and its classifier | No. Train them with the guide below |

For vehicle processing, install the optional AI dependencies described in [AI Processing](backend/AI_PROCESSING.md). For parking-space analysis, configure the detection and classifier paths in `backend/.env`, install the AI requirements, review the required database migrations and follow the [Recorded CCTV Analysis guide](backend/RECORDED_VIDEO.md).

### Training and evaluation

The parking-space training workflow, dataset preparation and checkpoint export instructions are in [Parking-space Training](backend/training/parking_spaces/README.md). The included occupancy model is trained with [`backend/training/bay_occupancy/train.py`](backend/training/bay_occupancy/train.py).

#### Measured accuracy of the included occupancy model

Trained on 91,341 bay images from six cameras of [CNRPark+EXT](https://github.com/fabiocarrara/deep-parking) (ODbL). Camera 9 was used for stopping and calibration. The test cameras were never used for training or any choice.

| Test (never seen in training) | Bay images | Accuracy, every bay | In the app: correct when it gives an answer | In the app: uncertain |
| --- | ---: | ---: | ---: | ---: |
| CNR-EXT camera 4 | 16,576 | 98.5% | 99.2% | 3.1% |
| CNR-EXT camera 8 | 24,084 | 98.2% | 99.4% | 3.9% |
| CNRPark cameras A and B (other months) | 12,584 | 93.6% | not run | not run |

With outlines drawn carelessly (moved up to 15% and resized up to 20%), the app was correct on 98.0% and 99.0% of its answers for cameras 4 and 8.

**Limits.** All these cameras watch the same research campus, and cameras 4 and 8 overlook the same car park as the training cameras, so the same cars can appear from another angle. Expect lower accuracy at a new site, and check it there first. Straight-down drone views, motorcycles, multi-storey interiors and real night footage were not tested.

#### Measured forecast error

Average error in occupancy percentage points. Methods were chosen on the first 70% of the history and measured on the last 30%.

| Data | Ahead | Previous method (mean of 3) | No change | Now |
| --- | ---: | ---: | ---: | ---: |
| CNR car park, average of 9 cameras | 30 min | 13.5 | 6.4 | 4.3 |
| CNR car park, average of 9 cameras | 120 min | 23.4 | 21.5 | 8.7 |
| Queen Street, Melbourne | 120 min | 0.81 | 0.73 | 0.73 |

The CNR history covers only 23 days.

## 📊 Datasets and experiments

The project includes Melbourne parking inventory and occupancy time-series experiments. These sources serve different purposes:

- **On-street bay inventory:** geographic and road-segment inventory information. Inventory row counts are not live occupancy.
- **Queen Street occupancy series:** 52,560 ten-minute occupancy observations derived from 2019 sensor events.
- **Weather-enriched series:** occupancy data joined with historical weather and public-holiday features.
- **Model evaluation outputs:** chronological evaluation results and forecast interval data.

Read [Datasets README](datasets/README.md) for source descriptions and regeneration details, [Optional Datasets](OPTIONAL_DATASETS.md) for raw files that may be omitted from a source bundle, and [Melbourne real-data results](datasets/melbourne-real-data-results.md) for experiment methodology and limitations.

The original event archive used to regenerate the Queen Street series is not bundled with the project. The repository includes a streaming parser workflow so the large source archive can be processed without first extracting its full multi-gigabyte CSV.

## 🧪 Testing and verification

Run backend tests from the `backend` directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run frontend checks from the `frontend` directory:

```bash
npm test
npm run build
```

Every push is also started and tested on Windows and Linux by GitHub Actions ([results](https://github.com/tpbopaiahai24-lab/smart_parking_AI_formetro/actions)). With the app running, `python tools/smoke_test.py` in `backend/` checks it from start to finish.

See [Verification Report](VERIFICATION_REPORT.md) for the recorded verification scope. Live RTSP processing, hosted database connectivity and model inference depend on the relevant configuration, credentials, hardware and input footage. A successful application startup is not by itself evidence of detection accuracy.

## 🔐 Security, privacy and responsible use

- Keep backend `.env` files, API secrets and database credentials out of Git.
- Never expose Supabase service-role keys or database URLs to the browser.
- Process only camera footage you are authorised to use.
- Review [Privacy Features](PRIVACY_FEATURES.md) for the implemented privacy behaviour and its limitations.
- Review [Production Readiness](PRODUCTION_READINESS.md) before exposing the application beyond a trusted development environment.
- The current API documentation and project readiness notes describe authentication limitations; do not assume a production identity system is configured.
- Verify model outputs against manually reviewed footage before using them for operational decisions.

## ⚠️ Current limitations to keep in mind

- Camera-level vehicle estimates and individual bay occupancy are separate outputs.
- Automatic bay detection can be unreliable on unfamiliar layouts; manual bay marking may be needed.
- Real night performance has not been measured.
- Camera movement, occlusion, distant vehicles, unusual viewpoints and low image quality can affect results.
- Analytics and forecasts require sufficient, correctly timestamped observations. Missing or uncertain observations should not be interpreted as confirmed availability.
- Recommendations depend on eligibility rules and confirmed observations; they do not guarantee a space will still be available on arrival.
- RTSP streams, hosted databases and optional model inference require local configuration and should be verified in the target environment.

## 📚 Documentation

| Document | What you'll find |
| --- | --- |
| [System Integration](SYSTEM_INTEGRATION.md) | Environment setup, database configuration, migrations and integration checks |
| [Deployment Guide](DEPLOYMENT_GUIDE.md) | Local deployment and operational setup |
| [Mentor Demo Guide](MENTOR_DEMO_GUIDE.md) | Suggested project demonstration and fallback scenarios |
| [Production Readiness](PRODUCTION_READINESS.md) | Security, authentication and deployment gaps |
| [AI Processing](backend/AI_PROCESSING.md) | Vehicle detection, tracking, configuration and camera processing |
| [Recorded CCTV Analysis](backend/RECORDED_VIDEO.md) | Photo/video upload, bay marking and recording APIs |
| [Parking Diagnostics](backend/PARKING_DIAGNOSTICS.md) | Detection diagnostics and comparisons |
| [Parking Analytics](backend/PARKING_ANALYTICS.md) | Historical occupancy analysis and forecast requirements |
| [Parking Recommendations](backend/PARKING_RECOMMENDATIONS.md) | Facility eligibility, ranking and recommendation APIs |
| [Parking-space Training](backend/training/parking_spaces/README.md) | Training data preparation and model training workflow |
| [Datasets](datasets/README.md) | Melbourne data sources and experiment files |
| [Optional Datasets](OPTIONAL_DATASETS.md) | Raw datasets and media that may be absent from a source bundle |
| [Privacy Features](PRIVACY_FEATURES.md) | Privacy-related processing behaviour |
| [Verification Report](VERIFICATION_REPORT.md) | Recorded test and verification scope |
| [Experiments](EXPERIMENTS.md) | Research and experiment overview |

---

<p align="center">
  <strong>SmartPark AI</strong><br>
  <em>Smarter parking insights through computer vision and data-driven analysis.</em>
</p>
