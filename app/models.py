from datetime import datetime, timezone
from pydantic import BaseModel, Field


class SensorReading(BaseModel):
    node_id: str = Field(min_length=1, max_length=64)
    distance_cm: float
    water_level_cm: float | None = None
    battery_v: float | None = None
    rssi: float | None = None
    snr: float | None = None
    relay_hops: int | None = Field(default=None, ge=0)
    timestamp: datetime | None = None

    def normalized_timestamp(self) -> datetime:
        dt = self.timestamp or datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    def to_firebase_dict(self) -> dict:
        dt = self.normalized_timestamp()
        return {
            "node_id": self.node_id,
            "timestamp": dt.isoformat(),
            "timestamp_ms": int(dt.timestamp() * 1000),
            "distance_cm": self.distance_cm,
            "water_level_cm": self.water_level_cm,
            "battery_v": self.battery_v,
            "rssi": self.rssi,
            "snr": self.snr,
            "relay_hops": self.relay_hops,
        }
