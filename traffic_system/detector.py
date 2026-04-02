"""
detector.py – Vehicle detection for the Smart AI Traffic System.

Real-camera mode
----------------
Pass an integer (camera index) or a video-file path to ``VehicleDetector``.
Frames are resized, converted to grey-scale, and fed to an OpenCV
background-subtractor (MOG2).  Contours that exceed ``MIN_VEHICLE_AREA`` are
counted as vehicles.

Simulation mode
---------------
When ``source=None`` (the default) the detector generates synthetic vehicle
counts so the rest of the system can be exercised without a physical camera.
"""

from __future__ import annotations

import random
import time
from typing import Dict, Optional

import config

try:
    import cv2
    import numpy as np
    CV2_AVAILABLE = True
except ImportError:  # pragma: no cover
    CV2_AVAILABLE = False


class VehicleDetector:
    """Detect and count vehicles in a single camera feed.

    Parameters
    ----------
    source:
        Camera index (``0``, ``1``, …) or path to a video file.
        ``None`` enables simulation mode (no camera required).
    lane_name:
        Human-readable label for this lane (e.g. ``"north"``).
    """

    def __init__(self, source: Optional[int | str] = None, lane_name: str = "unknown"):
        self.lane_name = lane_name
        self._simulation = source is None

        if not self._simulation:
            if not CV2_AVAILABLE:
                raise RuntimeError(
                    "opencv-python is required for real-camera mode.  "
                    "Install it with:  pip install opencv-python"
                )
            self._cap = cv2.VideoCapture(source)
            if not self._cap.isOpened():
                raise RuntimeError(f"Cannot open video source '{source}'")
            self._bg_subtractor = cv2.createBackgroundSubtractorMOG2(
                history=500, varThreshold=50, detectShadows=True
            )
        else:
            self._cap = None
            self._bg_subtractor = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def count_vehicles(self) -> int:
        """Return the number of vehicles currently visible on this lane."""
        if self._simulation:
            return self._simulate_count()
        return self._detect_from_frame()

    def release(self) -> None:
        """Release the underlying camera resource (real-camera mode only)."""
        if self._cap is not None:
            self._cap.release()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _simulate_count(self) -> int:
        """Return a plausible random vehicle count for simulation."""
        return random.randint(0, 15)

    def _detect_from_frame(self) -> int:
        """Grab one frame from the camera and count vehicle contours."""
        ret, frame = self._cap.read()
        if not ret:
            return 0

        frame = cv2.resize(frame, (config.FRAME_WIDTH, config.FRAME_HEIGHT))
        grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        grey = cv2.GaussianBlur(grey, (5, 5), 0)

        fg_mask = self._bg_subtractor.apply(
            grey, learningRate=config.BG_SUBTRACTOR_LEARNING_RATE
        )

        # Remove shadows (grey pixels → 127) and noise.
        _, fg_mask = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(
            fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        vehicle_count = sum(
            1
            for c in contours
            if cv2.contourArea(c) >= config.MIN_VEHICLE_AREA
        )
        return vehicle_count


class FourWayJunctionDetector:
    """Manage one ``VehicleDetector`` per lane at a four-way junction.

    Parameters
    ----------
    sources:
        Mapping of lane name → camera source (index, video path, or ``None``
        for simulation).  Missing lanes default to simulation mode.

    Example
    -------
    >>> detector = FourWayJunctionDetector()            # all lanes simulated
    >>> counts = detector.get_vehicle_counts()
    >>> # {'north': 4, 'south': 11, 'east': 2, 'west': 7}
    """

    def __init__(self, sources: Optional[Dict[str, Optional[int | str]]] = None):
        if sources is None:
            sources = {}
        self._detectors: Dict[str, VehicleDetector] = {
            lane: VehicleDetector(source=sources.get(lane), lane_name=lane)
            for lane in config.LANES
        }

    def get_vehicle_counts(self) -> Dict[str, int]:
        """Return a ``{lane: count}`` mapping for all four lanes."""
        return {lane: det.count_vehicles() for lane, det in self._detectors.items()}

    def release_all(self) -> None:
        """Release all underlying camera resources."""
        for det in self._detectors.values():
            det.release()
