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

---

## 🌟 Project overview

**SmartPark AI** is a smart parking platform that brings together parking-facility management, CCTV-based vehicle processing, parking-bay analysis, occupancy history, demand forecasting and facility recommendations.

The project is designed to help operators understand parking activity using existing camera footage and structured parking data. It combines a web application and REST API with optional computer-vision models and data-analysis workflows.

The platform includes two complementary types of camera intelligence:

- **Camera-level vehicle estimation:** detects and tracks vehicles in recorded video or a configured RTSP stream, then estimates stationary vehicles and remaining capacity for that camera.
- **Bay-level occupancy analysis:** optionally detects individual parking bays and classifies them as free, occupied or uncertain using parking-specific model checkpoints. Bays can also be marked manually.

These outputs have different meanings. A camera-level estimate is not a count of individually identified empty spaces. Bay-level results depend on the camera view, model confidence and bay annotations. The application keeps uncertain results distinct from confirmed observations.

## ✨ Highlights

| Capability | What it does |
| --- | --- |
| 🅿️ Parking management | Organises facilities, zones, slots, cameras, vehicles and parking sessions. |
| 🎥 Recorded CCTV analysis | Accepts supported photos and recorded videos, samples frames and presents analysis results. |
| 📡 Camera processing | Supports configured RTSP sources and camera-level vehicle monitoring. |
| 🚘 Vehicle detection & tracking | Uses YOLO detections and ByteTrack IDs to follow vehicles across processed frames. |
| 🧩 Parking-bay detection | Optionally locates parking bays with a segmentation model. |
| 🟢 Occupancy classification | Classifies detected or marked bays as free, occupied or uncertain. |
| ✍️ Manual bay marking | Allows an operator to define bay polygons when automatic detection is unsuitable. |
| 🕒 Historical analytics | Builds occupancy trends from eligible recorded observations. |
| 📈 Forecast experiments | Evaluates simple occupancy forecasts against a persistence baseline. |
| 📍 Facility recommendations | Filters and ranks facilities using confirmed availability and requested parking requirements. |
| 🛡️ Privacy-aware processing | Includes people/number-plate-region blurring controls; review the privacy guide and limitations. |
| 🧪 Diagnostics & experiments | Provides model diagnostics, training workflows and reproducible data experiments. |

## 🧠 How it works

```mermaid
flowchart TD
    A[Parking facilities and camera footage] --> B[SmartPark AI web application]
    B --> C[FastAPI backend]
    C --> D[Recorded video and RTSP processing]
    D --> E[YOLO vehicle detection]
    E --> F[ByteTrack vehicle tracking]
    F --> G[Camera-level stationary vehicle estimate]
    D --> H[Optional parking-bay segmentation]
    H --> I[Bay occupancy classification]
    I --> J[Confirmed / uncertain bay observations]
    C --> K[Parking and occupancy database]
    G --> K
    J --> K
    K --> L[Historical analytics and forecast evaluation]
    K --> M[Facility recommendation workflow]
    L --> N[React dashboard]
    M --> N
    G --> N
    I --> N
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
3. Parking bays are detected automatically when a compatible bay model is configured, or supplied through manual bay marking.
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
| Computer vision | OpenCV, Ultralytics YOLO |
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
│   │   └── services/            # Application and AI services
│   ├── models/                  # Optional local model checkpoints
│   ├── training/                # Parking-space model training guides
│   ├── experiments/             # Data and model experiments
│   ├── AI_PROCESSING.md         # Vehicle-processing setup
│   ├── RECORDED_VIDEO.md        # Photo/video analysis guide
│   ├── PARKING_ANALYTICS.md     # Historical analytics and forecasts
│   └── PARKING_RECOMMENDATIONS.md
│
├── frontend/                    # React + TypeScript web application
├── datasets/                    # Dataset summaries and experiment data
├── legacy-prototype/             # Earlier prototype and sample assets
├── start_local.py                # Local development launcher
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

Follow the launcher's setup output. When the services are running, open:

- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:8000
- **Interactive API docs:** http://localhost:8000/docs

For a first walkthrough, open **Video Analysis**, select or create a facility, and upload a supported photo or video. For an end-to-end demonstration sequence and honest fallback guidance, see [Mentor Demo Guide](MENTOR_DEMO_GUIDE.md).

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

The repository contains distinct model roles. The model files must be available locally at the configured paths; the application does not assume that every model is installed or enabled.

| Checkpoint | Role |
| --- | --- |
| `yolo11n.pt` | Vehicle detection and tracking using the pretrained Ultralytics COCO model |
| `parking-bays.pt` | Automatic parking-bay segmentation |
| `bay-occupancy.pt` | Free/occupied bay classification |
| `bay-occupancy-dark.pt` | Optional classifier selected for low-brightness frames |

For vehicle processing, install the optional AI dependencies described in [AI Processing](backend/AI_PROCESSING.md). For parking-space analysis, configure the detection and classifier paths in `backend/.env`, install the AI requirements, review the required database migrations and follow the [Recorded CCTV Analysis guide](backend/RECORDED_VIDEO.md).

### Training and evaluation

The parking-space training workflow, dataset preparation and checkpoint export instructions are in [Parking-space Training](backend/training/parking_spaces/README.md). Model measurements, training-data description and known limitations are recorded in [Bundled Checkpoints](backend/models/README.md).

#### Reported model measurements

The project's model report records the following results on its described test-camera evaluation:

| Evaluation set | Occupancy accuracy (outlined bays) | Automatic bay detection F1 (IoU 0.5) |
| --- | ---: | ---: |
| CNR camera 8 | 99.7% | 0.92 |
| PKLot UFPR05 | 96.2% | 0.44 |
| Pooled by bay | 97.4% | 0.59 |

**Interpret these as project-specific experimental measurements, not a guarantee of performance at a new parking site.** The report notes that test cameras may share locations represented in training, automatic bay detection varies substantially by site, and real night footage was not available. Review the full [model report](backend/models/README.md) before drawing conclusions or deploying the models.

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
- Low-light results are based on simulated dark-image testing; real night performance is not established in the model report.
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
| [Bundled Checkpoints](backend/models/README.md) | Model roles, measured results and limitations |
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
