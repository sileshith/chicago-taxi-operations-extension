"""Month boundaries and safe Socrata keyset queries for Chicago taxi trips.
The source timestamps are local wall times rounded by the City; they are not UTC.
"""

from dataclasses import dataclass
from datetime import datetime
import re

_MONTH = re.compile(r"\d{4}-\d{2}\Z")
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\Z")
_ID = re.compile(r"[A-Za-z0-9_-]+\Z")


@dataclass(frozen=True)
class Partition:
    year: int
    month: int

    def __post_init__(self):
        if not 2024 <= self.year < 9999:
            raise ValueError("Taxi Trips (2024-) requires year 2024 or later")
        datetime(self.year, self.month, 1)

    @classmethod
    def parse(cls, value: str):
        if not _MONTH.fullmatch(value):
            raise ValueError("partition must be YYYY-MM")
        return cls(int(value[:4]), int(value[5:]))

    @property
    def start(self):
        return datetime(self.year, self.month, 1)

    @property
    def end(self):
        return datetime(self.year + 1, 1, 1) if self.month == 12 else datetime(self.year, self.month + 1, 1)

    @property
    def split(self):
        if self.year == 2024:
            return "train"
        if self.year == 2025 and self.month <= 3:
            return "validation"
        if self.year == 2025 and self.month <= 6:
            return "test"
        return "update"

    def params(self, limit: int, cursor=None):
        """Build a half-open month query; cursor is (timestamp, trip_id)."""
        if not 1 <= limit <= 50000:
            raise ValueError("limit must be between 1 and 50000")
        lo = self.start.isoformat(timespec="seconds")
        hi = self.end.isoformat(timespec="seconds")
        where = f"trip_start_timestamp >= '{lo}' AND trip_start_timestamp < '{hi}'"
        if cursor is not None:
            timestamp, trip_id = cursor
            if not _TIMESTAMP.fullmatch(timestamp) or not _ID.fullmatch(trip_id):
                raise ValueError("invalid cursor")
            dt = datetime.fromisoformat(timestamp)
            if not self.start <= dt < self.end:
                raise ValueError("cursor is outside the partition")
            where += (f" AND (trip_start_timestamp > '{timestamp}' OR "
                      f"(trip_start_timestamp = '{timestamp}' AND trip_id > '{trip_id}'))")
        return {"$where": where, "$order": "trip_start_timestamp ASC, trip_id ASC", "$limit": str(limit)}
