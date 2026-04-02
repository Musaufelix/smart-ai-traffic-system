"""
database.py – Persistent storage for the Smart AI Traffic System.

Two tables
----------
* ``traffic_readings``  – vehicle counts captured at the start of every cycle.
* ``signal_events``     – log of every state change (GREEN / YELLOW / RED).

Recommended databases
---------------------
Development / single-machine deployment
    SQLite (the default).  No extra setup required – a ``traffic_data.db``
    file is created automatically in the working directory.

Production / multi-instance deployment
    PostgreSQL.  Change ``DATABASE_URL`` in ``config.py`` to::

        postgresql+psycopg2://user:password@host:5432/traffic_db

    and install the driver::

        pip install psycopg2-binary

    The SQLAlchemy models below work with both backends without code changes.

Linking to a Grafana dashboard
-------------------------------
1. Install Grafana (https://grafana.com/grafana/download).
2. Add a **PostgreSQL** (or **SQLite** via the SQLite plugin) data source that
   points to the same database this module writes to.
3. Create panels that query ``traffic_readings`` and ``signal_events``.
   Example Grafana SQL for a time-series panel::

       SELECT timestamp AS time, north_count, south_count,
              east_count, west_count
       FROM traffic_readings
       ORDER BY timestamp;

4. Set the panel refresh interval to match ``DASHBOARD_REFRESH_INTERVAL``
   in ``config.py``.
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional

from sqlalchemy import Column, Float, Integer, String, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

import config


# ── ORM base ─────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


# ── Models ────────────────────────────────────────────────────────────────────

class TrafficReading(Base):
    """Vehicle counts recorded at the beginning of each signal cycle."""
    __tablename__ = "traffic_readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(Float, nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False)
    north_count = Column(Integer, nullable=False, default=0)
    south_count = Column(Integer, nullable=False, default=0)
    east_count = Column(Integer, nullable=False, default=0)
    west_count = Column(Integer, nullable=False, default=0)
    total_count = Column(Integer, nullable=False, default=0)

    def __repr__(self) -> str:
        return (
            f"<TrafficReading cycle={self.cycle_number} "
            f"N={self.north_count} S={self.south_count} "
            f"E={self.east_count} W={self.west_count}>"
        )


class SignalEvent(Base):
    """Log entry created whenever a lane changes its signal state."""
    __tablename__ = "signal_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(Float, nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False)
    lane = Column(String(10), nullable=False)
    state = Column(String(10), nullable=False)   # GREEN / YELLOW / RED
    green_time = Column(Float, nullable=False, default=0.0)
    vehicle_count = Column(Integer, nullable=False, default=0)

    def __repr__(self) -> str:
        return (
            f"<SignalEvent cycle={self.cycle_number} "
            f"lane={self.lane} state={self.state}>"
        )


# ── Database manager ─────────────────────────────────────────────────────────

class DatabaseManager:
    """Thin wrapper around SQLAlchemy that provides helper write/read methods.

    Parameters
    ----------
    url:
        SQLAlchemy database URL.  Defaults to the value in ``config.py``.
    """

    def __init__(self, url: str = config.DATABASE_URL):
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self._engine = create_engine(url, connect_args=connect_args)
        Base.metadata.create_all(self._engine)
        self._Session = sessionmaker(bind=self._engine)

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    def record_traffic_reading(
        self, cycle_number: int, counts: Dict[str, int]
    ) -> None:
        """Persist the vehicle counts for one cycle."""
        reading = TrafficReading(
            timestamp=time.time(),
            cycle_number=cycle_number,
            north_count=counts.get("north", 0),
            south_count=counts.get("south", 0),
            east_count=counts.get("east", 0),
            west_count=counts.get("west", 0),
            total_count=sum(counts.values()),
        )
        with self._Session() as session:
            session.add(reading)
            session.commit()

    def record_signal_event(
        self,
        cycle_number: int,
        lane: str,
        state: str,
        green_time: float,
        vehicle_count: int,
    ) -> None:
        """Persist a single signal-state change."""
        event = SignalEvent(
            timestamp=time.time(),
            cycle_number=cycle_number,
            lane=lane,
            state=state,
            green_time=green_time,
            vehicle_count=vehicle_count,
        )
        with self._Session() as session:
            session.add(event)
            session.commit()

    # ------------------------------------------------------------------
    # Reads (used by the dashboard)
    # ------------------------------------------------------------------

    def latest_readings(self, limit: int = 60) -> List[TrafficReading]:
        """Return the *limit* most recent traffic readings, newest first."""
        with self._Session() as session:
            return (
                session.query(TrafficReading)
                .order_by(TrafficReading.timestamp.desc())
                .limit(limit)
                .all()
            )

    def latest_signal_events(self, limit: int = 50) -> List[SignalEvent]:
        """Return the *limit* most recent signal events, newest first."""
        with self._Session() as session:
            return (
                session.query(SignalEvent)
                .order_by(SignalEvent.timestamp.desc())
                .limit(limit)
                .all()
            )

    def current_lane_states(self) -> Dict[str, dict]:
        """Return the most recent signal event per lane."""
        result: Dict[str, dict] = {}
        with self._Session() as session:
            for lane in config.LANES:
                event = (
                    session.query(SignalEvent)
                    .filter(SignalEvent.lane == lane)
                    .order_by(SignalEvent.timestamp.desc())
                    .first()
                )
                if event:
                    result[lane] = {
                        "state": event.state,
                        "green_time": event.green_time,
                        "vehicle_count": event.vehicle_count,
                        "cycle": event.cycle_number,
                    }
                else:
                    result[lane] = {
                        "state": "RED",
                        "green_time": 0,
                        "vehicle_count": 0,
                        "cycle": 0,
                    }
        return result
