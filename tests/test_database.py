"""
tests/test_database.py – Unit tests for DatabaseManager.

Uses an in-memory SQLite database so no files are created on disk.
"""

from __future__ import annotations

import sys
import os
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from traffic_system.database import DatabaseManager


@pytest.fixture
def db():
    """Fresh in-memory database for each test."""
    return DatabaseManager(url="sqlite:///:memory:")


class TestTrafficReadings:

    def test_record_and_retrieve(self, db):
        counts = {"north": 3, "south": 7, "east": 1, "west": 5}
        db.record_traffic_reading(cycle_number=1, counts=counts)
        readings = db.latest_readings(limit=10)
        assert len(readings) == 1
        r = readings[0]
        assert r.north_count == 3
        assert r.south_count == 7
        assert r.east_count == 1
        assert r.west_count == 5
        assert r.total_count == 16

    def test_latest_readings_limit(self, db):
        for i in range(5):
            db.record_traffic_reading(cycle_number=i, counts={l: i for l in config.LANES})
        assert len(db.latest_readings(limit=3)) == 3

    def test_newest_first_ordering(self, db):
        for i in range(3):
            db.record_traffic_reading(cycle_number=i + 1, counts={l: i for l in config.LANES})
        readings = db.latest_readings()
        cycles = [r.cycle_number for r in readings]
        assert cycles == sorted(cycles, reverse=True)


class TestSignalEvents:

    def test_record_and_retrieve(self, db):
        db.record_signal_event(
            cycle_number=1, lane="north", state="GREEN",
            green_time=30.5, vehicle_count=8,
        )
        events = db.latest_signal_events(limit=10)
        assert len(events) == 1
        e = events[0]
        assert e.lane == "north"
        assert e.state == "GREEN"
        assert e.green_time == pytest.approx(30.5)
        assert e.vehicle_count == 8

    def test_current_lane_states_defaults_red(self, db):
        states = db.current_lane_states()
        for lane in config.LANES:
            assert states[lane]["state"] == "RED"

    def test_current_lane_states_reflect_last_event(self, db):
        db.record_signal_event(
            cycle_number=2, lane="east", state="GREEN",
            green_time=25.0, vehicle_count=12,
        )
        states = db.current_lane_states()
        assert states["east"]["state"] == "GREEN"
        assert states["east"]["vehicle_count"] == 12
        # Other lanes still default to RED.
        for lane in ("north", "south", "west"):
            assert states[lane]["state"] == "RED"
