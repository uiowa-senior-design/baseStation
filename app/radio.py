import os
import threading
import time

from .models import SensorReading


class RadioReceiver:
    """
    LoRa integration shell.

    FLASH_RADIO_MODE:
      disabled -> use POST /api/readings for testing
      mock     -> insert a fake reading every five seconds
      hardware -> placeholder for the Raspberry Pi LoRa HAT receive loop
    """

    def __init__(self, storage):
        self.storage = storage
        self.mode = os.getenv("FLASH_RADIO_MODE", "disabled").lower()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self.mode == "disabled":
            return

        target = self._run_mock if self.mode == "mock" else self._run_hardware
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run_mock(self):
        n = 0
        while not self._stop.is_set():
            n += 1

            self.storage.insert_reading(
                SensorReading(
                    node_id="demo-node-01",
                    distance_cm=150.0 - (n % 20),
                    water_level_cm=50.0 + (n % 20),
                    battery_v=4.05,
                    rssi=-82,
                    snr=7.5,
                    relay_hops=1,
                )
            )

            self._stop.wait(5)

    def _run_hardware(self):
        """
        Replace this loop with the API for the selected LoRa HAT.

        Expected decoded payload:
        {
          "node_id": "node-01",
          "distance_cm": 143.2,
          "water_level_cm": 56.8,
          "battery_v": 4.01,
          "relay_hops": 2
        }

        RSSI and SNR can be added from the receiver/HAT metadata before
        constructing SensorReading.
        """
        while not self._stop.is_set():
            time.sleep(1)
