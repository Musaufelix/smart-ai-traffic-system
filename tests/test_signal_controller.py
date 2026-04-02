"""
tests/test_signal_controller.py

Unit tests for the adaptive signal-control algorithm.

These tests run without any camera hardware, without Flask, and without a
real database – everything is mocked/stubbed.
"""

from __future__ import annotations

import sys
import os
import time
from typing import Dict, List
from unittest.mock import MagicMock, patch

import pytest

# Ensure the project root is on the path regardless of how pytest is invoked.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from traffic_system.signal_controller import (
    JunctionSnapshot,
    LaneSignal,
    SignalController,
    SignalState,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_controller(counts: Dict[str, int], snapshots: List[JunctionSnapshot] | None = None):
    """Return a controller whose detector always returns *counts*."""
    collected = snapshots if snapshots is not None else []

    def _get_counts():
        return counts

    def _on_change(snap: JunctionSnapshot):
        collected.append(snap)

    ctrl = SignalController(
        get_vehicle_counts=_get_counts,
        on_state_change=_on_change,
    )
    return ctrl, collected


# ── _compute_green_times ──────────────────────────────────────────────────────

class TestComputeGreenTimes:
    """Green-time allocation is the heart of the adaptive algorithm."""

    def test_proportional_allocation(self):
        counts = {"north": 10, "south": 5, "east": 0, "west": 5}
        gt = SignalController._compute_green_times(counts)

        # Lane with most cars must get the most green time.
        assert gt["north"] > gt["south"]
        assert gt["north"] > gt["west"]
        assert gt["north"] > gt["east"]

    def test_equal_counts_equal_times(self):
        counts = {"north": 5, "south": 5, "east": 5, "west": 5}
        gt = SignalController._compute_green_times(counts)
        times = list(gt.values())
        assert len(set(round(t, 6) for t in times)) == 1

    def test_zero_counts_default_time(self):
        counts = {"north": 0, "south": 0, "east": 0, "west": 0}
        gt = SignalController._compute_green_times(counts)
        for lane in counts:
            assert gt[lane] == config.DEFAULT_GREEN_TIME

    def test_respects_min_green(self):
        counts = {"north": 100, "south": 1, "east": 1, "west": 1}
        gt = SignalController._compute_green_times(counts)
        for t in gt.values():
            assert t >= config.MIN_GREEN_TIME

    def test_respects_max_green(self):
        counts = {"north": 100, "south": 0, "east": 0, "west": 0}
        gt = SignalController._compute_green_times(counts)
        for t in gt.values():
            assert t <= config.MAX_GREEN_TIME

    def test_all_lanes_present(self):
        counts = {"north": 3, "south": 7, "east": 1, "west": 9}
        gt = SignalController._compute_green_times(counts)
        assert set(gt.keys()) == set(config.LANES)

    def test_single_lane_with_cars(self):
        counts = {"north": 8, "south": 0, "east": 0, "west": 0}
        gt = SignalController._compute_green_times(counts)
        # The busy lane gets maximum green; empty lanes get minimum.
        assert gt["north"] == config.MAX_GREEN_TIME
        for lane in ("south", "east", "west"):
            assert gt[lane] == config.MIN_GREEN_TIME


# ── SignalController API ──────────────────────────────────────────────────────

class TestSignalController:

    def test_current_snapshot_before_cycle(self):
        """Snapshot should be available immediately without running a cycle."""
        ctrl, _ = make_controller({"north": 2, "south": 4, "east": 0, "west": 1})
        snap = ctrl.current_snapshot()
        assert snap.cycle_number == 0
        assert set(snap.lane_signals.keys()) == set(config.LANES)

    def test_state_change_callback_invoked(self):
        """on_state_change must be called during a cycle."""
        snapshots: List[JunctionSnapshot] = []
        counts = {"north": 3, "south": 1, "east": 5, "west": 2}
        ctrl, snapshots = make_controller(counts, snapshots)

        # Run exactly one cycle then stop.
        with patch("time.sleep"):
            ctrl._run_cycle()

        assert len(snapshots) > 0

    def test_cycle_number_increments(self):
        """Cycle counter must go up by 1 per _run_cycle call."""
        ctrl, _ = make_controller({"north": 1, "south": 1, "east": 1, "west": 1})
        with patch("time.sleep"):
            ctrl._run_cycle()
            ctrl._run_cycle()
        assert ctrl._cycle == 2

    def test_priority_order_highest_count_first(self):
        """The lane with most vehicles should receive GREEN first."""
        snapshots: List[JunctionSnapshot] = []
        counts = {"north": 1, "south": 1, "east": 10, "west": 1}
        ctrl, snapshots = make_controller(counts, snapshots)

        with patch("time.sleep"):
            ctrl._run_cycle()

        # Find the first snapshot where east is GREEN.
        first_green_lanes = [
            lane
            for snap in snapshots
            for lane, sig in snap.lane_signals.items()
            if sig.state == SignalState.GREEN
        ]
        assert first_green_lanes[0] == "east"

    def test_stop_prevents_further_cycles(self):
        """After stop() is called the run loop should exit after the current cycle."""
        ctrl, _ = make_controller({"north": 2, "south": 2, "east": 2, "west": 2})
        cycle_count = [0]
        original_run_cycle = ctrl._run_cycle

        def one_shot_cycle():
            cycle_count[0] += 1
            ctrl.stop()  # request stop inside the first cycle

        ctrl._run_cycle = one_shot_cycle
        ctrl.run()
        assert cycle_count[0] == 1


# ── JunctionSnapshot ─────────────────────────────────────────────────────────

class TestJunctionSnapshot:

    def test_total_vehicles_sum(self):
        signals = {
            lane: LaneSignal(lane=lane, vehicle_count=i + 1)
            for i, lane in enumerate(config.LANES)
        }
        snap = JunctionSnapshot(
            cycle_number=1,
            timestamp=time.time(),
            lane_signals=signals,
            total_vehicles=sum(s.vehicle_count for s in signals.values()),
        )
        assert snap.total_vehicles == sum(range(1, len(config.LANES) + 1))
