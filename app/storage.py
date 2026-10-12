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
        return [
            value
            for _, value in sorted(data.items(), key=lambda item: item[0])
        ]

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
