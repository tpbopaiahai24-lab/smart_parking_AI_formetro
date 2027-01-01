# 🚗 SmartPark AI

### Find free parking bays from photos, videos and past data

<p align="center">
  <a href="https://github.com/tpbopaiahai24-lab/smart_parking_AI_formetro/actions/workflows/check.yml"><img alt="Automatic Windows and Linux checks" src="https://github.com/tpbopaiahai24-lab/smart_parking_AI_formetro/actions/workflows/check.yml/badge.svg?branch=main"></a>
  <img alt="Windows and Linux" src="https://img.shields.io/badge/Runs%20on-Windows%20%7C%20Linux-0078D4">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white">
  <img alt="OpenCV" src="https://img.shields.io/badge/OpenCV-Vision-5C3EE8?logo=opencv&logoColor=white">
  <img alt="Database" src="https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-4169E1?logo=postgresql&logoColor=white">
</p>

<p align="center">
  <img alt="Dashboard with bay counts and facility status (demo data)" src="docs/images/dashboard.jpg" width="820">
</p>

SmartPark AI is a web app for running car parks, such as metro park-and-ride sites. Outline the bays in a camera picture once, and it tells you which are **free, occupied or uncertain**. It also handles vehicle entry and exit, shows busy hours and forecasts how full a site will be.

- 🧠 **AI included.** A 0.3 MB model runs on an ordinary computer. No graphics card or cloud account is needed.
- 🖼️ **Most photo and video formats.** JPG, PNG, HEIC, WebP, MP4, MOV, AVI, MKV, WebM and more.
- 📊 **Your own data.** Import past occupancy from Excel, CSV, TSV or JSON.
- 📏 **Measured, with limits stated.** See [accuracy](#-how-accurate-is-it).

**Contents:** [Quick start](#-quick-start) · [First steps](#-first-steps) · [Features](#-features) · [Accuracy](#-how-accurate-is-it) · [How it works](#-how-it-works) · [Limits](#%EF%B8%8F-limits) · [For developers](#%EF%B8%8F-for-developers) · [Privacy](#-privacy-and-security) · [Documentation](#-documentation)

## 🚀 Quick start

### Windows

1. Install [Python 3.11 or newer](https://www.python.org/downloads/) and tick **Add python.exe to PATH**. Install the LTS version of [Node.js](https://nodejs.org).
2. Choose **Code → Download ZIP** on this page and extract it.
3. Double-click **`start_windows.bat`**.

Keep the black window open while you use the app, and press `Ctrl+C` in it to stop. To start with sample data, open a terminal in the folder and run `.\start_windows.bat --demo`.

| Problem | Fix |
| --- | --- |
| "Windows protected your PC" | The file came from the internet. Choose **More info → Run anyway** if you trust this copy. |
| Python or Node.js was not found | Install it as in step 1, then open a **new** window. |
| "The project files are not next to this file" | You opened it inside the ZIP. Right-click the ZIP, choose **Extract All**, then use the extracted folder. |
| "This is the ARM version of Python" (Snapdragon laptops) | Uninstall it and install **Windows installer (64-bit)** from [python.org](https://www.python.org/downloads/windows/). |
| Port 8000 or 5173 is already in use | Close the other SmartPark window. |
| `DLL load failed while importing cv2` | Windows N editions need the **Media Feature Pack** (Settings → Optional features). |

### VS Code

1. Install Python and Node.js as above, then choose **File → Open Folder** and pick the folder that contains `start_windows.bat`.
2. Choose **Terminal → New Terminal** and run:

   ```powershell
   .\start_windows.bat --demo
   ```

On Linux or macOS, run `python3 start_local.py --demo` instead. Keep that terminal open. It starts both the API and the website, so no second terminal is needed.

### Linux and macOS

Needs Python 3.11+ and Node.js 20.19+ (or 22.12+). macOS has not been tested.

```bash
git clone https://github.com/tpbopaiahai24-lab/smart_parking_AI_formetro.git
cd smart_parking_AI_formetro
python3 start_local.py --demo
```

The app opens at **http://localhost:5173**. The first start takes a few minutes: it installs the packages, creates a local database and downloads an optional 34 MB vehicle finder. Later starts take seconds.

| Option | Effect |
| --- | --- |
| `--demo` | Adds sample facilities, all labelled DEMO |
| `--no-models` | Skips the vehicle-finder download |
| `--no-browser` | Does not open a browser window |

## 👣 First steps

1. Open **Photo & Video** and choose a facility, or add one there.
2. Tick the permission box, choose a photo or video and press **Upload**.
3. Click the four corners of a row of bays, enter how many bays it has, and press **Add**.
4. Press **Save and analyse**.
5. Save the layout. New files from the same registered camera then use it automatically.

| Mark the bays once | See which are free |
| --- | --- |
| ![Bay editor](docs/images/bay-editor.jpg) | ![Analysis results](docs/images/analysis-results.jpg) |

<sub>Car-park pictures: [CNRPark+EXT](https://github.com/fabiocarrara/deep-parking) dataset, used under ODbL.</sub>

Showing the project to someone? Follow the [Mentor Demo Guide](MENTOR_DEMO_GUIDE.md).

## ✨ Features

| Page | What you can do |
| --- | --- |
| **Overview** | See free, occupied and unknown bays for every facility |
| **Parking Map** | View bays by floor and zone, change their status, find a free bay, add bays in bulk |
| **Entry & Exit** | Check vehicles in and out, estimate fees in ₹, print an exit slip, export history as CSV |
| **Photo & Video** | Mark bays, analyse files, see arrivals and departures over time, export results, update the map |
| **CCTV Cameras**, **Live Parking** | Register cameras and estimate vehicles from a live RTSP stream (extra setup, see [AI Processing](backend/AI_PROCESSING.md)) |
| **Analytics** | Occupancy history, a busy-hours heatmap in your local time, facility comparison |
| **Data Import** | Preview and load past occupancy. Totals, readings per bay, and entry/exit logs are all recognised |
| **Availability Forecasts** | Occupancy 30, 60 and 120 minutes ahead, with the error measured at that facility |
| **Recommendations** | Compare facilities by confirmed free bays and your requirements |
| **Research** | Parking simulations and experiments on real Melbourne data |
| **My Parking** | Remember where you parked. The details stay in your browser |

There are light and dark themes, and `Ctrl+K` jumps to any page. Fees are estimates; no payment is taken.

![Parking map](docs/images/parking-map.jpg)

## 🎯 How accurate is it?

### Free or occupied

Trained on 91,341 bay images from six cameras of [CNRPark+EXT](https://github.com/fabiocarrara/deep-parking) (ODbL). Camera 9 was used for stopping and calibration. The test cameras were never used for training or any choice.

| Test (never seen in training) | Bay images | Accuracy, every bay | In the app: correct when it gives an answer | In the app: uncertain |
| --- | ---: | ---: | ---: | ---: |
| CNR-EXT camera 4 | 16,576 | 98.5% | 99.2% | 3.1% |
| CNR-EXT camera 8 | 24,084 | 98.2% | 99.4% | 3.9% |
| CNRPark cameras A and B (other months) | 12,584 | 93.6% | not run | not run |

With outlines drawn carelessly (moved up to 15% and resized up to 20%), the app was correct on 98.0% and 99.0% of its answers for cameras 4 and 8.

**Limits.** All these cameras watch the same research campus, and cameras 4 and 8 overlook the same car park as the training cameras, so the same cars can appear from another angle. Expect lower accuracy at a new site, and check it there first. Straight-down drone views, motorcycles, multi-storey interiors and real night footage were not tested.

### Forecasts

The app tries several methods on each facility's own history and uses the one with the smallest error.

Average error in occupancy percentage points. Methods were chosen on the first 70% of the history and measured on the last 30%.

| Data | Ahead | Previous method (mean of 3) | No change | Now |
| --- | ---: | ---: | ---: | ---: |
| CNR car park, average of 9 cameras | 30 min | 13.5 | 6.4 | 4.3 |
| CNR car park, average of 9 cameras | 120 min | 23.4 | 21.5 | 8.7 |
| Queen Street, Melbourne | 120 min | 0.81 | 0.73 | 0.73 |

The CNR history covers only 23 days.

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

Results the model is unsure about are shown as **uncertain** and never counted as free. In videos, evidence is averaged over time, so one odd frame does not flip a bay.

## ⚠️ Limits

- **Check accuracy at your own site first.** The model has only been measured on one campus.
- **You mark the bays.** "Find vehicles" can suggest occupied bays, but not empty ones. Fully automatic bay detection needs a model that you train yourself.
- **Keep the camera still.** If the view moves, mark the bays again.
- **Live RTSP cameras** have not been tested with a real camera.
- **Forecasts need history:** at least 8 readings over 3 days, and a reading from the last 2 hours.
- **A free bay can be taken** before you arrive. Recommendations are not reservations.
- **There is no login yet.** Use it on your own computer or a trusted network only.

## 🛠️ For developers

### Technology

| Part | Built with |
| --- | --- |
| Website | React, TypeScript, Vite, Tailwind CSS |
| API | Python, FastAPI, SQLAlchemy, Alembic |
| Database | SQLite by default, PostgreSQL or Supabase optional |
| Vision | OpenCV with the included model, YOLOX vehicle finder, Ultralytics YOLO and ByteTrack for live cameras |
| Training | PyTorch |

### Project structure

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

### Run each part yourself

<details>
<summary>Windows PowerShell commands</summary>

```powershell
# Terminal 1: API
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2: website
Set-Location frontend
npm.cmd install
npm.cmd run dev
```

</details>

<details>
<summary>Linux and macOS commands</summary>

```bash
# Terminal 1: API
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp -n .env.example .env
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
# Terminal 2: website
cd frontend
npm install
npm run dev
```

</details>

If the API runs at another address, set `VITE_API_BASE_URL` in `frontend/.env`.

**PostgreSQL or Supabase:** put the connection string in `DATABASE_URL` in `backend/.env`, then run the `alembic upgrade head` command above. Details are in [System Integration](SYSTEM_INTEGRATION.md).

### Tests

| Check | Folder | Command |
| --- | --- | --- |
| API tests | `backend` | `python -m pytest -q`, using the Python in `.venv` |
| Website tests and build | `frontend` | `npm test`, then `npm run build` |
| Whole app, while it is running | `backend` | `python tools/smoke_test.py`, using the Python in `.venv` |

GitHub Actions starts the app and runs all of these on Windows and Linux after every push ([results](https://github.com/tpbopaiahai24-lab/smart_parking_AI_formetro/actions)). The [Verification Report](VERIFICATION_REPORT.md) lists what was and was not checked.

### API

With the app running, the full interactive reference is at http://127.0.0.1:8000/docs. All routes start with `/api/v1`.

| Resource | Use |
| --- | --- |
| `/facilities`, `/zones`, `/slots` | Sites, floors and bays |
| `/vehicles`, `/parking-sessions` | Entry and exit |
| `/recordings`, `/bay-layouts` | Photos, videos, marked bays and results |
| `/cameras` | Camera registration and live processing |
| `/occupancy`, `/analytics`, `/predictions` | Current state, history and forecasts |
| `/data-import` | Preview and import data files |
| `/recommendations` | Compare facilities and assign bays |

### Models

| Model | Used for | How to get it |
| --- | --- | --- |
| `bay_occupancy.onnx` | Free or occupied | Included in `backend/app/assets/` |
| `yolox_s.onnx` | Finding vehicles in photos | Downloaded on first start, or `python tools/get_models.py` |
| `yolo11n.pt` | Live camera tracking | `python tools/get_models.py --live`, plus `requirements-ai.txt` |
| `parking-bays.pt`, `bay-occupancy.pt` | Optional automatic bay detection | Not included. [Train them yourself](backend/training/parking_spaces/README.md) |

The included model can be retrained with [`train.py`](backend/training/bay_occupancy/train.py).

### Datasets

`datasets/` holds City of Melbourne parking data: a bay inventory and 52,560 ten-minute occupancy readings for Queen Street in 2019, also joined with weather. The Queen Street file works as a sample for **Data Import**. See the [Datasets README](datasets/README.md) and the [Melbourne results](datasets/melbourne-real-data-results.md).

## 🔐 Privacy and security

- Only process footage that you are allowed to use. The app asks for confirmation each time.
- Uploads stay on the computer running the app and are deleted after 30 days by default.
- People and number plates are **not blurred**, and number plates from Entry & Exit are stored in the database.
- Never commit `.env` files, database passwords or real CCTV footage.
- Read [Production Readiness](PRODUCTION_READINESS.md) before putting this on the internet.

## 📚 Documentation

| Guide | Contents |
| --- | --- |
| [Mentor Demo Guide](MENTOR_DEMO_GUIDE.md) | Suggested demonstration |
| [System Integration](SYSTEM_INTEGRATION.md) · [Deployment](DEPLOYMENT_GUIDE.md) | Databases, migrations and hosting |
| [Production Readiness](PRODUCTION_READINESS.md) · [Privacy Features](PRIVACY_FEATURES.md) | Gaps and safeguards |
| [Verification Report](VERIFICATION_REPORT.md) | What has been tested |
| [AI Processing](backend/AI_PROCESSING.md) · [Plate Reading](PLATE_READING.md) | Live cameras and optional number-plate reading |
| [Recorded Video](backend/RECORDED_VIDEO.md) · [Diagnostics](backend/PARKING_DIAGNOSTICS.md) | Setup for your own bay-detection model |
| [Analytics](backend/PARKING_ANALYTICS.md) · [Recommendations](backend/PARKING_RECOMMENDATIONS.md) · [Sensor Health](SENSOR_HEALTH.md) | How the figures are worked out |
| [My Parking](MY_PARKING.md) | Saved parking locations |
| [Experiments](EXPERIMENTS.md) · [Optional Datasets](OPTIONAL_DATASETS.md) | Research material |

---

<p align="center"><strong>SmartPark AI</strong><br><em>Know which bays are free.</em></p>
