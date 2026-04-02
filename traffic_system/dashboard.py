"""
dashboard.py – Flask web dashboard for the Smart AI Traffic System.

How to access
-------------
Start the main system (``python main.py``) and open a browser at::

    http://localhost:5000

The page auto-refreshes every ``DASHBOARD_REFRESH_INTERVAL`` seconds
(configurable in ``config.py``).

REST endpoints
--------------
GET /
    Full HTML dashboard (signal states + live charts).
GET /api/status
    JSON snapshot of the current signal states for each lane.
GET /api/history
    JSON array of the last 60 traffic readings (vehicle counts over time).

Linking to Grafana
------------------
If you prefer Grafana for dashboarding:

1. Point Grafana at the same database (see ``database.py`` for details).
2. Use the ``/api/status`` and ``/api/history`` endpoints as a JSON data
   source via the **Infinity** Grafana plugin.
3. Or skip this Flask dashboard entirely and rely purely on Grafana panels.
"""

from __future__ import annotations

import threading
from typing import Optional

from flask import Flask, jsonify, render_template

import config
from traffic_system.database import DatabaseManager


def create_app(db: Optional[DatabaseManager] = None) -> Flask:
    """Create and configure the Flask application.

    Parameters
    ----------
    db:
        A ``DatabaseManager`` instance to query.  If ``None`` a new one is
        created using ``config.DATABASE_URL``.
    """
    if db is None:
        db = DatabaseManager()

    app = Flask(__name__, template_folder="templates")

    # ------------------------------------------------------------------ #
    # Routes                                                               #
    # ------------------------------------------------------------------ #

    @app.route("/")
    def index():
        lane_states = db.current_lane_states()
        return render_template(
            "index.html",
            lanes=config.LANES,
            lane_states=lane_states,
            refresh_interval=config.DASHBOARD_REFRESH_INTERVAL,
        )

    @app.route("/api/status")
    def api_status():
        return jsonify(db.current_lane_states())

    @app.route("/api/history")
    def api_history():
        readings = db.latest_readings(limit=60)
        data = [
            {
                "timestamp": r.timestamp,
                "cycle": r.cycle_number,
                "north": r.north_count,
                "south": r.south_count,
                "east": r.east_count,
                "west": r.west_count,
                "total": r.total_count,
            }
            for r in reversed(readings)
        ]
        return jsonify(data)

    return app


def run_dashboard(db: Optional[DatabaseManager] = None) -> None:
    """Start the Flask dashboard in a background daemon thread."""
    app = create_app(db)

    thread = threading.Thread(
        target=lambda: app.run(
            host=config.DASHBOARD_HOST,
            port=config.DASHBOARD_PORT,
            debug=False,
            use_reloader=False,
        ),
        daemon=True,
        name="dashboard-thread",
    )
    thread.start()
    print(
        f"[Dashboard] Running at http://{config.DASHBOARD_HOST}:{config.DASHBOARD_PORT}"
    )
