import os
from datetime import datetime, timedelta, timezone

import firebase_admin
from firebase_admin import credentials, db
from dotenv import load_dotenv

from .models import SensorReading

load_dotenv()


class FirebaseStorage:
    def __init__(self):
        self.database_url = os.getenv("FIREBASE_DATABASE_URL")
        self.credentials_path = os.getenv(
            "GOOGLE_APPLICATION_CREDENTIALS",
            "serviceAccountKey.json",
        )
        self.is_ready = False

    def initialize(self):
        if not self.database_url:
            raise RuntimeError(
                "FIREBASE_DATABASE_URL is not set. "
                "Example: https://your-project-default-rtdb.firebaseio.com"
            )

        if not firebase_admin._apps:
            cred = credentials.Certificate(self.credentials_path)
            firebase_admin.initialize_app(
                cred,
                {"databaseURL": self.database_url},
            )

        self.is_ready = True

    def insert_reading(self, reading: SensorReading) -> str:
        payload = reading.to_firebase_dict()

        # Append immutable historical reading.
        history_ref = db.reference("/readings").push(payload)

        # Maintain one easy-to-read current value per node.
        db.reference(f"/latest/{reading.node_id}").set(payload)

        return history_ref.key

    def latest_per_node(self):
        data = db.reference("/latest").get() or {}
        calibrations = self.get_calibrations()

        results = []

        for node_id, reading in sorted(data.items()):
            calibration = calibrations.get(node_id, {})
            calibrated_distance = calibration.get("distance_cm")
            current_distance = reading.get("distance_cm")

            water_height = None

            if calibrated_distance is not None and current_distance is not None:
                water_height = max(
                    0.0,
                    float(calibrated_distance) - float(current_distance)
                )

            results.append({
                **reading,
                "calibrated_distance_cm": calibrated_distance,
                "calibrated_at": calibration.get("calibrated_at"),
                "water_height_cm": water_height
            })

        return results

    def for_node(self, node_id: str, limit: int):
        # Query the flat readings collection by node_id.
        snapshot = (
            db.reference("/readings")
            .order_by_child("node_id")
            .equal_to(node_id)
            .get()
            or {}
        )

        rows = list(snapshot.values())
        rows.sort(key=lambda x: x.get("timestamp_ms", 0), reverse=True)
        return rows[:limit]

    def node_summary(self):
        latest = db.reference("/latest").get() or {}
        summaries = []

        for node_id, reading in sorted(latest.items()):
            summaries.append(
                {
                    "node_id": node_id,
                    "last_seen": reading.get("timestamp"),
                    "battery_v": reading.get("battery_v"),
                    "rssi": reading.get("rssi"),
                    "snr": reading.get("snr"),
                    "relay_hops": reading.get("relay_hops"),
                }
            )

        return summaries

    def prune_older_than(self, days: int) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        cutoff_ms = int(cutoff.timestamp() * 1000)

        print(f"30-day cutoff: {cutoff_ms}")
        print(f"Cutoff date: {cutoff.isoformat()}")

        readings = (
            db.reference("/readings")
            .order_by_key()
            .limit_to_first(5)
            .get()
            or {}
        )

        for key, reading in readings.items():
            timestamp_ms = reading.get("timestamp_ms")


        old_rows = (
            db.reference("/readings")
            .order_by_child("timestamp_ms")
            .end_at(cutoff_ms)
            .get()
            or {}
        )

        if not old_rows:
            return 0

        updates = {key: None for key in old_rows.keys()}
        db.reference("/readings").update(updates)
        return len(updates)

    def latest_for_node(self, node_id: str):
        return db.reference(f"/latest/{node_id}").get()

    def calibrate_node(self, node_id: str):
        latest = self.latest_for_node(node_id)

        if not latest:
            return None

        distance_cm = latest.get("distance_cm")

        if distance_cm is None:
            return None

        calibration = {
            "distance_cm": float(distance_cm),
            "calibrated_at": datetime.now(timezone.utc).isoformat()
        }

        db.reference(f"/calibrations/{node_id}").set(calibration)

        return calibration

    def get_calibrations(self):
        data = db.reference("/calibrations").get() or {}

        if isinstance(data, list):
            return {
                str(i): value
                for i, value in enumerate(data)
                if value is not None
            }

        return data