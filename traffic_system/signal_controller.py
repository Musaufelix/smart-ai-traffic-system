"""
signal_controller.py – Adaptive traffic-signal algorithm.

Algorithm overview
------------------
At the start of every cycle the controller:

1. Reads the vehicle count for each of the four lanes.
2. Calculates a proportional green time for every lane::

       green_i = MIN_GREEN + (MAX_GREEN - MIN_GREEN) * count_i / total_count

   where ``total_count`` is the sum of all lane counts.

3. If *no* vehicles are detected anywhere, every lane receives
   ``DEFAULT_GREEN_TIME`` so the junction keeps cycling safely.

4. Each green phase is followed by a fixed yellow phase (``YELLOW_TIME``)
   and a brief all-red clearance interval (``ALL_RED_TIME``).

5. The lane with the **highest vehicle count** is always served first in a
   given cycle (priority scheduling).

Signal states
-------------
Each lane is always in one of three states: ``GREEN``, ``YELLOW``, or ``RED``.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional

import config


class SignalState(Enum):
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


@dataclass
class LaneSignal:
    """Current signal state for a single lane."""
    lane: str
    state: SignalState = SignalState.RED
    green_time: float = 0.0       # seconds of green allocated this cycle
    vehicle_count: int = 0
    cycle_number: int = 0


@dataclass
class JunctionSnapshot:
    """Immutable record of the junction state at a point in time."""
    cycle_number: int
    timestamp: float
    lane_signals: Dict[str, LaneSignal]
    total_vehicles: int


class SignalController:
    """Adaptive four-way traffic signal controller.

    Parameters
    ----------
    get_vehicle_counts:
        Callable that returns a ``{lane: count}`` dict when invoked.
        Inject a ``FourWayJunctionDetector.get_vehicle_counts`` in production
        or a custom mock in tests.
    on_state_change:
        Optional callback invoked with a ``JunctionSnapshot`` every time the
        active lane changes.  Useful for logging and dashboard updates.
    """

    def __init__(
        self,
        get_vehicle_counts: Callable[[], Dict[str, int]],
        on_state_change: Optional[Callable[[JunctionSnapshot], None]] = None,
    ):
        self._get_counts = get_vehicle_counts
        self._on_state_change = on_state_change
        self._cycle = 0
        self._signals: Dict[str, LaneSignal] = {
            lane: LaneSignal(lane=lane) for lane in config.LANES
        }
        self._running = True

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Start the control loop.  Blocks until ``stop()`` is called."""
        self._running = True
        while self._running:
            self._run_cycle()

    def stop(self) -> None:
        """Signal the control loop to exit after the current phase ends."""
        self._running = False

    def current_snapshot(self) -> JunctionSnapshot:
        """Return the current junction state without advancing the cycle."""
        signals_copy = {
            lane: copy.copy(sig) for lane, sig in self._signals.items()
        }
        return JunctionSnapshot(
            cycle_number=self._cycle,
            timestamp=time.time(),
            lane_signals=signals_copy,
            total_vehicles=sum(s.vehicle_count for s in self._signals.values()),
        )

    # ------------------------------------------------------------------
    # Core algorithm
    # ------------------------------------------------------------------

    def _run_cycle(self) -> None:
        """Execute one full signal cycle across all four lanes."""
        self._cycle += 1

        # Step 1 – read vehicle counts.
        counts: Dict[str, int] = self._get_counts()

        # Step 2 – compute proportional green times.
        green_times = self._compute_green_times(counts)

        # Step 3 – update signal objects.
        for lane in config.LANES:
            self._signals[lane].vehicle_count = counts[lane]
            self._signals[lane].green_time = green_times[lane]
            self._signals[lane].cycle_number = self._cycle
            self._signals[lane].state = SignalState.RED

        # Step 4 – serve lanes in priority order (most cars first).
        priority_order: List[str] = sorted(
            config.LANES, key=lambda l: counts[l], reverse=True
        )

        for active_lane in priority_order:
            if not self._running:
                return

            # Green phase.
            self._signals[active_lane].state = SignalState.GREEN
            self._emit_snapshot()
            time.sleep(green_times[active_lane])

            # Yellow phase.
            self._signals[active_lane].state = SignalState.YELLOW
            self._emit_snapshot()
            time.sleep(config.YELLOW_TIME)

            # Return to red.
            self._signals[active_lane].state = SignalState.RED
            self._emit_snapshot()
            time.sleep(config.ALL_RED_TIME)

    # ------------------------------------------------------------------
    # Green-time calculation
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_green_times(counts: Dict[str, int]) -> Dict[str, float]:
        """Allocate green time proportionally to vehicle counts.

        Rules
        -----
        * Every lane receives at least ``MIN_GREEN_TIME``.
        * No lane exceeds ``MAX_GREEN_TIME``.
        * When the total count is zero every lane gets ``DEFAULT_GREEN_TIME``.
        """
        total = sum(counts.values())
        green_range = config.MAX_GREEN_TIME - config.MIN_GREEN_TIME

        if total == 0:
            return {lane: float(config.DEFAULT_GREEN_TIME) for lane in counts}

        return {
            lane: config.MIN_GREEN_TIME + green_range * (count / total)
            for lane, count in counts.items()
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_snapshot(self) -> None:
        snap = self.current_snapshot()
        if self._on_state_change is not None:
            self._on_state_change(snap)
