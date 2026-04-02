"""
main.py – Entry point for the Smart AI Traffic System.

Quick start
-----------
1. Install dependencies::

       pip install -r requirements.txt

2. Run the system (simulation mode – no camera required)::

       python main.py

3. Open the dashboard in your browser::

       http://localhost:5000

Real-camera mode
----------------
Edit the ``CAMERA_SOURCES`` dictionary below to map each lane name to an
integer camera index (0, 1, 2, …) or a video-file path.  Leave a lane as
``None`` to keep it in simulation mode.

Example::

    CAMERA_SOURCES = {
        "north": 0,        # USB camera on /dev/video0
        "south": 1,        # USB camera on /dev/video1
        "east":  "east.mp4",  # pre-recorded test clip
        "west":  None,     # simulated
    }
"""

from __future__ import annotations

import signal
import sys
import time

import config
from traffic_system.database import DatabaseManager
from traffic_system.dashboard import run_dashboard
from traffic_system.detector import FourWayJunctionDetector
from traffic_system.signal_controller import JunctionSnapshot, SignalController


# ── Camera sources ────────────────────────────────────────────────────────────
# Set to None for simulation mode (no physical cameras needed).
CAMERA_SOURCES: dict = {
    "north": None,
    "south": None,
    "east":  None,
    "west":  None,
}


def main() -> None:
    print("=" * 60)
    print(" Smart AI Traffic System")
    print("=" * 60)

    # Initialise subsystems.
    db = DatabaseManager(url=config.DATABASE_URL)
    detector = FourWayJunctionDetector(sources=CAMERA_SOURCES)
    run_dashboard(db=db)

    # Callback: persists every state change to the database.
    def on_state_change(snap: JunctionSnapshot) -> None:
        for lane, sig in snap.lane_signals.items():
            db.record_signal_event(
                cycle_number=sig.cycle_number,
                lane=lane,
                state=sig.state.value,
                green_time=sig.green_time,
                vehicle_count=sig.vehicle_count,
            )

        # Record traffic reading once per cycle (when cycle number changes).
        if all(s.state.value == "RED" for s in snap.lane_signals.values()):
            counts = {lane: sig.vehicle_count for lane, sig in snap.lane_signals.items()}
            db.record_traffic_reading(
                cycle_number=snap.cycle_number,
                counts=counts,
            )
        _print_snapshot(snap)

    controller = SignalController(
        get_vehicle_counts=detector.get_vehicle_counts,
        on_state_change=on_state_change,
    )

    # Graceful shutdown on Ctrl-C or SIGTERM.
    def _shutdown(signum, frame):
        print("\n[Main] Shutdown requested – stopping controller …")
        controller.stop()
        detector.release_all()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    print("[Main] Starting control loop.  Press Ctrl-C to stop.\n")
    controller.run()


def _print_snapshot(snap: JunctionSnapshot) -> None:
    """Pretty-print a junction snapshot to the terminal."""
    states = {
        lane: f"{sig.state.value:<6} (cars={sig.vehicle_count:>2}, "
              f"green={sig.green_time:>5.1f}s)"
        for lane, sig in snap.lane_signals.items()
    }
    line = "  |  ".join(f"{k.upper()}: {v}" for k, v in states.items())
    print(f"[Cycle {snap.cycle_number:>4}] {line}")


if __name__ == "__main__":
    main()
