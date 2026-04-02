# 🚦 Smart AI Traffic System

An adaptive traffic-signal controller that uses **computer vision** to count
vehicles in real time and automatically allocates green-light time based on how
busy each lane is at a four-way junction.

---

## Table of Contents

1. [Features](#features)
2. [Architecture](#architecture)
3. [Signal-processing algorithm](#signal-processing-algorithm)
4. [Project structure](#project-structure)
5. [Quick start (simulation mode)](#quick-start-simulation-mode)
6. [Real-camera mode](#real-camera-mode)
7. [Database](#database)
8. [Dashboard](#dashboard)
9. [Linking to Grafana](#linking-to-grafana)
10. [Configuration](#configuration)
11. [Running tests](#running-tests)

---

## Features

| Capability | Detail |
|---|---|
| **Computer vision** | OpenCV MOG2 background subtraction detects and counts moving vehicles per lane |
| **Adaptive signal control** | Green time is proportional to vehicle count – busy lanes wait less |
| **Priority scheduling** | The most congested lane always gets served first within each cycle |
| **Safe fallback** | When no vehicles are detected every lane receives a default green time |
| **Persistent storage** | SQLAlchemy ORM writes every reading and state change to SQLite or PostgreSQL |
| **Live dashboard** | Flask web UI with Chart.js shows current signal states and historical vehicle counts |
| **Simulation mode** | Full system runs without any physical cameras for development and testing |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         main.py  (entry point)                      │
│                                                                      │
│  ┌──────────────────────┐    ┌──────────────────────┐               │
│  │  FourWayJunction     │    │  SignalController    │               │
│  │  Detector            │───▶│  (algorithm)         │               │
│  │  (OpenCV / sim)      │    └──────────┬───────────┘               │
│  └──────────────────────┘               │  on_state_change()        │
│                                         ▼                            │
│                              ┌──────────────────────┐               │
│                              │  DatabaseManager     │               │
│                              │  (SQLAlchemy ORM)    │               │
│                              └──────────┬───────────┘               │
│                                         │                            │
│                              ┌──────────▼───────────┐               │
│                              │  Flask Dashboard     │               │
│                              │  (REST + Chart.js)   │               │
│                              └──────────────────────┘               │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Signal-processing algorithm

The core algorithm lives in `traffic_system/signal_controller.py`.

### Green-time allocation

At the start of every cycle the controller reads the vehicle count for each
lane and computes a **proportional** green time:

```
green_i = MIN_GREEN + (MAX_GREEN - MIN_GREEN) × (count_i / total_count)
```

| count_i / total_count | Result |
|---|---|
| 0.0 | MIN_GREEN_TIME (10 s default) |
| 1.0 | MAX_GREEN_TIME (60 s default) |
| 0.5 | 35 s |

When `total_count == 0` (no vehicles on any lane) every lane receives
`DEFAULT_GREEN_TIME` (20 s).

### Phase sequence (per cycle)

```
For each lane in priority order (highest count first):
    GREEN  → wait green_i seconds
    YELLOW → wait YELLOW_TIME (3 s)
    ALL-RED clearance → wait ALL_RED_TIME (2 s)
    Move to next lane
```

### Example cycle

| Lane | Vehicles | Green time |
|------|----------|-----------|
| North | 12 | 36.0 s |
| South |  8 | 28.0 s |
| East  |  4 | 20.0 s |
| West  |  0 | 10.0 s |

North is served first, then South, East, West.

---

## Project structure

```
smart-ai-traffic-system/
├── config.py                          # All tunable parameters
├── main.py                            # Entry point
├── requirements.txt
├── traffic_system/
│   ├── __init__.py
│   ├── detector.py                    # OpenCV vehicle detection + simulation
│   ├── signal_controller.py           # Adaptive signal algorithm
│   ├── database.py                    # SQLAlchemy models + DatabaseManager
│   ├── dashboard.py                   # Flask app factory + background thread
│   └── templates/
│       └── index.html                 # Live dashboard UI
└── tests/
    ├── test_signal_controller.py      # Algorithm unit tests
    └── test_database.py               # ORM unit tests
```

---

## Quick start (simulation mode)

No cameras required – vehicle counts are randomly generated.

```bash
# 1. Clone and enter the project
git clone https://github.com/Musaufelix/smart-ai-traffic-system.git
cd smart-ai-traffic-system

# 2. Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the system
python main.py
```

Open **http://localhost:5000** in your browser to see the live dashboard.

Terminal output will look like:

```
[Cycle    1] NORTH: GREEN  (cars= 4, green= 22.0s)  |  SOUTH: RED    ...
```

---

## Real-camera mode

Edit the `CAMERA_SOURCES` dict near the top of `main.py`:

```python
CAMERA_SOURCES = {
    "north": 0,          # USB cam index 0  (e.g. /dev/video0)
    "south": 1,          # USB cam index 1
    "east":  "east.mp4", # pre-recorded test clip
    "west":  None,       # keep in simulation mode
}
```

Each camera should be aimed at the **stop-line** area of its respective lane
so that waiting vehicles are visible in the frame.

### Camera placement tips

* Mount the camera above the junction or at the side of the road, facing
  the oncoming traffic.
* Use a wide-angle lens to cover all lanes in one direction.
* Ensure adequate lighting for night-time operation (IR cameras recommended).
* Keep the background as static as possible to improve MOG2 accuracy.

---

## Database

### Default: SQLite

A `traffic_data.db` file is created automatically in the working directory.
No configuration is required.

### Production: PostgreSQL

1. Install the driver:
   ```bash
   pip install psycopg2-binary
   ```
2. Create the database:
   ```sql
   CREATE DATABASE traffic_db;
   ```
3. Update `DATABASE_URL` in `config.py`:
   ```python
   DATABASE_URL = "postgresql+psycopg2://user:password@host:5432/traffic_db"
   ```

The SQLAlchemy models (`TrafficReading`, `SignalEvent`) work identically with
both backends.

### Tables

| Table | Description |
|---|---|
| `traffic_readings` | Vehicle counts per lane recorded at the start of every cycle |
| `signal_events` | Every GREEN / YELLOW / RED transition with timestamp and lane |

---

## Dashboard

The Flask dashboard is started automatically when you run `main.py`.

| URL | Description |
|---|---|
| `http://localhost:5000/` | HTML dashboard (signal lights + chart) |
| `http://localhost:5000/api/status` | JSON – current signal state per lane |
| `http://localhost:5000/api/history` | JSON – last 60 traffic readings |

### Changing the port

Edit `config.py`:

```python
DASHBOARD_PORT = 8080
```

---

## Linking to Grafana

[Grafana](https://grafana.com) provides richer dashboards with alerting.

### Steps

1. **Install Grafana** (see https://grafana.com/grafana/download).

2. **Add a data source.**
   - For *PostgreSQL*: Settings → Data Sources → Add → PostgreSQL.
     Fill in the same credentials used in `config.py`.
   - For *SQLite*: Install the
     [Frser SQLite plugin](https://grafana.com/grafana/plugins/frser-sqlite-datasource/)
     and point it at `traffic_data.db`.

3. **Create panels.** Example SQL for a time-series vehicle count panel:

   ```sql
   SELECT
     to_timestamp(timestamp)  AS time,
     north_count,
     south_count,
     east_count,
     west_count
   FROM traffic_readings
   ORDER BY timestamp;
   ```

4. **Create a signal-state panel.** Example SQL for a table panel:

   ```sql
   SELECT lane, state, vehicle_count, green_time,
          to_timestamp(timestamp) AS time
   FROM signal_events
   ORDER BY timestamp DESC
   LIMIT 20;
   ```

5. Set the dashboard **refresh interval** to match
   `DASHBOARD_REFRESH_INTERVAL` in `config.py` (default 2 s).

6. **Alerting** – create a Grafana alert that fires when any lane's
   `vehicle_count` exceeds a threshold for a sustained period, indicating
   unexpected congestion.

### REST / Infinity plugin alternative

Use the
[Infinity Grafana plugin](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
to consume the Flask REST endpoints directly without a database data source:

| Panel | URL |
|---|---|
| Current signal states | `http://localhost:5000/api/status` |
| Historical vehicle counts | `http://localhost:5000/api/history` |

---

## Configuration

All parameters are in `config.py`.

| Parameter | Default | Description |
|---|---|---|
| `LANES` | `["north","south","east","west"]` | Lane names |
| `MIN_GREEN_TIME` | `10` | Minimum green time (s) |
| `MAX_GREEN_TIME` | `60` | Maximum green time (s) |
| `DEFAULT_GREEN_TIME` | `20` | Green time when no vehicles detected (s) |
| `YELLOW_TIME` | `3` | Yellow (amber) phase duration (s) |
| `ALL_RED_TIME` | `2` | All-red clearance between phases (s) |
| `MIN_VEHICLE_AREA` | `1500` | Minimum contour area to count as a vehicle (px²) |
| `DATABASE_URL` | `sqlite:///traffic_data.db` | SQLAlchemy DB URL |
| `DASHBOARD_PORT` | `5000` | Flask dashboard port |
| `DASHBOARD_REFRESH_INTERVAL` | `2` | Dashboard auto-refresh interval (s) |

---

## Running tests

```bash
python -m pytest tests/ -v
```

The test suite covers:

* Green-time proportional allocation and boundary conditions
* Priority-order scheduling
* Cycle counter increments
* Graceful stop behaviour
* Database read/write operations

---

## Technology stack

| Layer | Technology |
|---|---|
| Computer vision | [OpenCV](https://opencv.org/) 4.8+ |
| Signal algorithm | Pure Python |
| Database ORM | [SQLAlchemy](https://www.sqlalchemy.org/) 2.0 |
| Web dashboard | [Flask](https://flask.palletsprojects.com/) 3.0 |
| Charts | [Chart.js](https://www.chartjs.org/) 4.4 (CDN) |
| Recommended DB (prod) | PostgreSQL 15+ |
| Recommended dashboard (prod) | Grafana 10+ |
