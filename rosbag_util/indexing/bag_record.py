"""Data describing one indexed rosbag."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class BagRecord:
    path: str
    duration_seconds: float
    size_bytes: int
    start_time: datetime
    topics: frozenset[str] = field(default_factory=frozenset)

    def to_cache_data(self) -> dict:
        return {
            "duration_seconds": self.duration_seconds,
            "size_bytes": self.size_bytes,
            "start_time": self.start_time.isoformat(),
            "topics": sorted(self.topics),
        }

    @classmethod
    def from_cache_data(cls, path: str, data: dict) -> "BagRecord":
        return cls(
            path=path,
            duration_seconds=float(data["duration_seconds"]),
            size_bytes=int(data["size_bytes"]),
            start_time=datetime.fromisoformat(data["start_time"]),
            topics=frozenset(data["topics"]),
        )
