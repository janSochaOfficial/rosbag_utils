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
