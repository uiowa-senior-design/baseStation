import os
import threading
import time
import json
import logging
import serial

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
        port = os.getenv("LORA_SERIAL_PORT", "/dev/serial0")
        baudrate = int(os.getenv("LORA_BAUDRATE", "9600"))

        logging.basicConfig(level=logging.INFO)
        logger = logging.getLogger(__name__)

        try:
            radio = serial.Serial(port, baudrate, timeout=0.5)
        except serial.SerialException:
            logger.exception("Could not open LoRa UART %s", port)
            return

        logger.info("LoRa UART listening on %s at %s baud", port, baudrate)

        with radio:
            while not self._stop.is_set():
                raw_packet = radio.readline()

                if not raw_packet:
                    continue

                logger.info("Raw LoRa packet: %r", raw_packet)

                try:
                    payload = json.loads(raw_packet.decode("utf-8").strip())
                    reading = SensorReading.model_validate(payload)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                    logger.warning("Ignoring invalid LoRa packet: %s", error)
                    continue

                self.storage.insert_reading(reading)
