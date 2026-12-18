"""
Vehicle detection adapter.

Provider model (no weights bundled):
  * "opencv-mog2"  — built-in background subtraction + contour filtering.
                     Zero external downloads. Detects *moving* vehicles and estimates
                     trajectory; cannot classify make/model reliably.
  * "yolo-external" — optional YOLO (e.g. Ultralytics YOLOv8n, AGPL/commercial licence
                     considerations apply) loaded from a path the user provides.
                     NOT bundled. Documented in README; user downloads under their licence.

Speed estimation is only possible with a calibrated scene (pixel-to-metre homography +
frame rate). Without calibration the adapter reports pixel displacement and refuses
to print km/h — see `SpeedEstimator`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Iterator

import cv2
import numpy as np


@dataclass
class Detection:
    frame_index: int
    bbox: tuple[int, int, int, int]   # x, y, w, h
    centroid: tuple[int, int]
    confidence: float                 # MOG2 has no calibrated confidence — reported as shape-quality heuristic in [0,1]
    label: str = "vehicle"


@dataclass
class SpeedEstimator:
    """Pixel-to-speed conversion requires calibration. Uncalibrated ⇒ refuses."""
    homography: np.ndarray | None = None   # 3x3 image→ground-plane matrix
    fps: float = 25.0

    @property
    def calibrated(self) -> bool:
        return self.homography is not None

    def ground_distance_m(self, p1: tuple[int, int], p2: tuple[int, int]) -> float | None:
        if not self.calibrated:
            return None
        a = np.array([[p1[0], p1[1], 1.0], [p2[0], p2[1], 1.0]]) @ self.homography.T
        g = a[:, :2] / a[:, 2:3]
        return float(np.linalg.norm(g[1] - g[0]))

    def speed_kmh(self, p1: tuple[int, int], p2: tuple[int, int], dt_seconds: float) -> float | None:
        dist = self.ground_distance_m(p1, p2)
        if dist is None or dt_seconds <= 0:
            return None
        return dist / dt_seconds * 3.6


class Mog2VehicleDetector:
    """Background-subtraction detector for fixed roadside cameras."""

    def __init__(self, min_area: int = 350, history: int = 300, var_threshold: float = 40.0) -> None:
        self._bg = cv2.createBackgroundSubtractorMOG2(history=history, varThreshold=var_threshold, detectShadows=True)
        self._min_area = min_area

    def detect_frame(self, frame: np.ndarray, frame_index: int) -> list[Detection]:
        fg = self._bg.apply(frame)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        fg = cv2.dilate(fg, np.ones((5, 5), np.uint8), iterations=2)
        contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detections: list[Detection] = []
        for c in contours:
            area = cv2.contourArea(c)
            if area < self._min_area:
                continue
            x, y, w, h = cv2.boundingRect(c)
            aspect = w / max(h, 1)
            if not (0.4 < aspect < 6.0):
                continue
            fill = area / float(w * h)
            detections.append(Detection(frame_index=frame_index, bbox=(x, y, w, h),
                                        centroid=(x + w // 2, y + h // 2),
                                        confidence=round(min(1.0, 0.35 + fill * 0.65), 3)))
        return detections


def iter_video(path: str) -> Iterator[tuple[int, np.ndarray]]:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {path}")
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        yield idx, frame
        idx += 1
    cap.release()


def analyse_video(path: str) -> dict:
    """End-to-end pass: returns per-frame detections and object count. Uncalibrated by default."""
    detector = Mog2VehicleDetector()
    frames: list[dict] = []
    for idx, frame in iter_video(path):
        dets = detector.detect_frame(frame, idx)
        frames.append({"frame": idx, "count": len(dets),
                       "detections": [{"centroid": d.centroid, "bbox": d.bbox, "confidence": d.confidence} for d in dets]})
    return {"video": path, "frames_processed": len(frames),
            "total_detections": sum(f["count"] for f in frames),
            "speed": "not computed — homography calibration not configured (see SpeedEstimator)",
            "frames": frames}
