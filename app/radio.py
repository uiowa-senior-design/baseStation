import os
import threading
import logging
import serial
import re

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
        print(f"Radio mode: {self.mode}", flush=True)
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
        logger = logging.getLogger(__name__)
        port = os.getenv("LORA_SERIAL_PORT", "/dev/ttyACM0")
        baudrate = int(os.getenv("LORA_BAUDRATE", "115200"))

        line_buffer = bytearray()

        rx_pattern = re.compile(
            rb"^RX\s+node\s+(?P<node>\d+)\s+"
            rb"distance:\s*(?P<distance_mm>\d+(?:\.\d+)?)\s*mm\s*"
            rb"\(SNR\s*(?P<snr>-?\d+(?:\.\d+)?)\s*,\s*"
            rb"(?P<hops>\d+)\s*hops\)\s*$"
        )

        try:
            radio = serial.Serial(port, baudrate, timeout=0.5)
        except serial.SerialException:
            logger.exception("Could not open LoRa UART %s", port)
            return

        logger.info("LoRa UART listening on %s at %s baud", port, baudrate)

        with radio:
            while not self._stop.is_set():
                line_buffer.extend(radio.read(radio.in_waiting or 1))

                while b"\n" in line_buffer:
                    raw_line, _, remainder = line_buffer.partition(b"\n")
                    line_buffer = bytearray(remainder)

                    line = raw_line.strip()
                    match = rx_pattern.match(line)

                    if not match:
                        continue

                    # Extract node ID from serial input
                    node_number = int(match.group("node"))
                    node_id = f"node-{node_number:02d}"

                    # Extract sensor measurements
                    distance_mm = float(match.group("distance_mm"))
                    snr = float(match.group("snr"))
                    relay_hops = int(match.group("hops"))

                    # Store reading in Firebase
                    self.storage.insert_reading(
                        SensorReading(
                            node_id=node_id,
                            distance_cm=distance_mm / 10.0,
                            snr=snr,
                            relay_hops=relay_hops,
                        )
                    )

                    logger.info(
                        "Received node=%s distance=%.1f mm snr=%.1f hops=%d",
                        node_id,
                        distance_mm,
                        snr,
                        relay_hops,
                    )
