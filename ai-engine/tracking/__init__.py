"""Centroid-based multi-object tracker (no external deps)."""
import math
from dataclasses import dataclass, field


@dataclass
class Track:
    track_id: str
    centroid: tuple[float, float]
    age: int = 0
    missed: int = 0
    path: list[tuple[float, float]] = field(default_factory=list)


class CentroidTracker:
    def __init__(self, max_distance: float = 80.0, max_missed: int = 15) -> None:
        self.max_distance = max_distance
        self.max_missed = max_missed
        self._tracks: dict[str, Track] = {}
        self._counter = 0

    def update(self, detections: list[tuple[float, float]]) -> list[Track]:
        unmatched = list(range(len(detections)))
        for track in list(self._tracks.values()):
            best_j, best_d = None, self.max_distance
            for j in unmatched:
                d = math.dist(track.centroid, detections[j])
                if d < best_d:
                    best_d, best_j = d, j
            if best_j is not None:
                track.centroid = detections[best_j]
                track.path.append(track.centroid)
                track.age += 1
                track.missed = 0
                unmatched.remove(best_j)
            else:
                track.missed += 1
        for j in unmatched:
            self._counter += 1
            tid = f"TRK-{self._counter:04d}"
            self._tracks[tid] = Track(tid, detections[j], age=1, path=[detections[j]])
        self._tracks = {k: t for k, t in self._tracks.items() if t.missed <= self.max_missed}
        return list(self._tracks.values())
