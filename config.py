"""
Central configuration for the Smart AI Traffic System.
"""

# ── Junction ──────────────────────────────────────────────────────────────────
# Names of the four lanes at the junction.
LANES = ["north", "south", "east", "west"]

# ── Signal timing (seconds) ───────────────────────────────────────────────────
MIN_GREEN_TIME = 10      # minimum green time any lane can receive
MAX_GREEN_TIME = 60      # maximum green time any lane can receive
DEFAULT_GREEN_TIME = 20  # fallback when no vehicles are detected on any lane
YELLOW_TIME = 3          # fixed yellow (amber) duration before switching lanes
ALL_RED_TIME = 2         # all-red clearance interval between phases

# ── Vehicle detection ─────────────────────────────────────────────────────────
# Resolution to which each frame is resized before processing.
FRAME_WIDTH = 640
FRAME_HEIGHT = 480

# Minimum contour area (px²) for a blob to be counted as a vehicle.
MIN_VEHICLE_AREA = 1500

# Background-subtractor learning rate (0 = static background).
BG_SUBTRACTOR_LEARNING_RATE = 0.005

# ── Database ──────────────────────────────────────────────────────────────────
# SQLite is used by default.  Replace with a PostgreSQL URL for production:
#   "postgresql+psycopg2://user:password@host:5432/traffic_db"
DATABASE_URL = "sqlite:///traffic_data.db"

# ── Dashboard ─────────────────────────────────────────────────────────────────
DASHBOARD_HOST = "0.0.0.0"
DASHBOARD_PORT = 5000
DASHBOARD_DEBUG = False

# How often (seconds) the dashboard polls for fresh data.
DASHBOARD_REFRESH_INTERVAL = 2
