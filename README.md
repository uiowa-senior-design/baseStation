# F.L.A.S.H. Raspberry Pi Base Station

![License](https://img.shields.io/badge/license-TBD-lightgrey)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![Firebase](https://img.shields.io/badge/Firebase-Realtime%20Database-orange)

F.L.A.S.H. is a Raspberry Pi base station for collecting water-level sensor readings from a LoRa mesh network. The base station receives packets through a serial-connected LoRa radio, stores readings in Firebase Realtime Database, and provides a live web dashboard and HTTP API.

## Features

- LoRa mesh receiver with serial UART support
- Mock radio mode for development without hardware
- Firebase Realtime Database history and latest-reading storage
- Live browser dashboard with automatic five-second updates
- Per-node water-height calibration
- REST API with node, history, calibration, health, and retention endpoints
- Daily 30-day retention cleanup through systemd
- Automatic cleanup as part of the application process

## Architecture

```text
LoRa sensor mesh
       |
       | Serial / UART
       v
Raspberry Pi
  app/radio.py       <- receives and parses sensor packets
  app/models.py      <- validates reading data
  app/storage.py     <- Firebase read/write operations
  app/main.py        <- FastAPI API and dashboard server
       |
       v
Firebase Realtime Database
  /latest/{node_id}
  /readings/{push_id}
  /calibrations/{node_id}
       |
       v
Web dashboard (web/)
```

Each reading is stored both in `/readings` as append-only history and in `/latest/<node_id>` as the current value. Calibration stores a reference distance for each node; the dashboard calculates water height as `calibrated distance - current distance`.

## Requirements

### Hardware

- Raspberry Pi
- LoRa radio connected through a serial interface
- Network access for Firebase
- Sensors transmitting readings to the LoRa mesh

### Software

- Raspberry Pi OS
- Python 3.10 or newer
- A Firebase project with Realtime Database enabled
- A Firebase service account with database access

The application does not require a LoRa radio while running in mock or disabled mode.

## Quick Start

### 1. Clone the project

```bash
git clone https://github.com/uiowa-senior-design/baseStation.git
cd baseStation
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
```

### 3. Configure Firebase

Create a service account in Firebase Console or Google Cloud Console, download its JSON private key, and place it outside source control.

Copy the example environment file:

```bash
cp .env.example .env
```

Update `.env`:

```dotenv
FLASH_RADIO_MODE=mock
FIREBASE_DATABASE_URL=https://YOUR_PROJECT_ID-default-rtdb.firebaseio.com
GOOGLE_APPLICATION_CREDENTIALS=/absolute/path/to/serviceAccountKey.json
LORA_SERIAL_PORT=/dev/ttyACM0
LORA_BAUDRATE=115200
```

Never commit `.env`, a service-account key, or database credentials.

### 4. Run locally

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open the dashboard at:

```text
http://<PI_IP>:8000/
```

Open the interactive API documentation at:

```text
http://<PI_IP>:8000/docs
```

## Radio Modes

Set `FLASH_RADIO_MODE` in `.env`.

| Mode | Behavior |
|---|---|
| `disabled` | Does not start a radio receiver; readings can be submitted through the API |
| `mock` | Generates a reading for `demo-node` every five seconds |
| `hardware` | Opens the configured serial port and waits for LoRa packets |

To test without connected hardware:

```dotenv
FLASH_RADIO_MODE=mock
```

The hardware receiver accepts lines matching this format:

```text
RX node 1 distance: 1432.0 mm (SNR 6.5, 2 hops)
```

It converts this packet into:

- Node ID: `node-01`
- Distance: `143.2 cm`
- SNR: `6.5`
- Relay hops: `2`

The serial device and baud rate are configured with:

```dotenv
LORA_SERIAL_PORT=/dev/ttyACM0
LORA_BAUDRATE=115200
```

## Firebase Data Model

```text
/
├── latest/
│   └── node-01/
│       ├── node_id
│       ├── timestamp
│       ├── timestamp_ms
│       ├── distance_cm
│       ├── water_level_cm
│       ├── battery_v
│       ├── rssi
│       ├── snr
│       └── relay_hops
├── readings/
│   └── <firebase_push_id>/
│       └── same reading fields
└── calibrations/
    └── node-01/
        ├── distance_cm
        └── calibrated_at
```

The service account is used only by the server. Configure database rules and authentication separately so clients cannot receive access to server credentials.

## HTTP API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Application, radio, and Firebase status |
| `GET` | `/` | Web dashboard |
| `GET` | `/api/nodes` | Latest node summary |
| `GET` | `/api/readings/latest` | Latest reading for each node |
| `GET` | `/api/readings/{node_id}?limit=100` | Reading history for a node (maximum 5000) |
| `POST` | `/api/readings` | Submit a reading |
| `POST` | `/api/nodes/{node_id}/calibrate` | Calibrate against the latest reading |
| `GET` | `/api/calibrations` | Stored calibration values |
| `DELETE` | `/api/maintenance/prune?days=30` | Delete readings older than a number of days |

### Submit a Reading

```bash
curl -X POST http://localhost:8000/api/readings \
  -H "Content-Type: application/json" \
  -d '{
    "node_id": "node-01",
    "distance_cm": 143.2,
    "water_level_cm": 56.8,
    "battery_v": 4.01,
    "rssi": -91,
    "snr": 6.5,
    "relay_hops": 2
  }'
```

Interactive request and response schemas are available at `/docs`.

## Retention

Historical readings older than 30 days are removed by:

- The automatic cleanup task in `app/main.py`, which runs once per day
- The optional systemd timer in `systemd/flash-prune.timer`

Automatic application cleanup does not require systemd. For systemd-based cleanup:

```bash
sudo cp systemd/flash-prune.service /etc/systemd/system/
sudo cp systemd/flash-prune.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now flash-prune.timer
```

Verify the timer:

```bash
systemctl list-timers | grep flash
```

## Raspberry Pi Systemd Service

An example service is provided at `systemd/flash-base-station.service`. It assumes the project is installed at `/opt/flash-base-station` and uses the `pi` account.

```bash
sudo mkdir -p /opt/flash-base-station
sudo cp -a . /opt/flash-base-station/
sudo cp systemd/flash-base-station.service /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable --now flash-base-station
sudo systemctl status flash-base-station
```

Adjust `User`, `WorkingDirectory`, `EnvironmentFile`, and paths in the unit file to match the target Pi.

View service logs with:

```bash
journalctl -u flash-base-station -f
```

## Security

- Do not commit `.env` or service-account JSON keys.
- Restrict Firebase service-account permissions to the minimum required scope.
- Restrict API exposure with a firewall or reverse proxy when the Pi is reachable outside a trusted network.
- Replace the permissive CORS configuration if the API will be exposed publicly.
- Add authentication and authorization before exposing write endpoints to untrusted clients.

## Development and Testing

Run the server in mock mode:

```bash
FLASH_RADIO_MODE=mock uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Check the API:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/api/nodes
curl http://127.0.0.1:8000/api/readings/latest
```

## Troubleshooting

### Firebase credentials are not found

Confirm `GOOGLE_APPLICATION_CREDENTIALS` is an absolute path or a valid path relative to the process working directory. Confirm the JSON key belongs to the same Firebase project referenced by `FIREBASE_DATABASE_URL`.

### No readings appear in hardware mode

- Verify `FLASH_RADIO_MODE=hardware`.
- Confirm `LORA_SERIAL_PORT` points to the radio device.
- Confirm the baud rate matches the radio firmware.
- Run `ls /dev/ttyACM* /dev/ttyUSB*` to find serial devices.
- Confirm the packet format matches the regular expression in `app/radio.py`.

### The dashboard cannot connect

- Check that the server is listening: `curl http://localhost:8000/health`
- Check the Raspberry Pi firewall.
- Inspect server logs for Firebase or network errors.
- Verify the Pi can reach the configured Firebase database URL.

## Project Layout

```text
.
├── app/
│   ├── main.py       # FastAPI application and routes
│   ├── models.py     # Sensor reading schema
│   ├── radio.py      # Mock and hardware radio receivers
│   └── storage.py    # Firebase operations
├── systemd/
│   ├── flash-base-station.service
│   ├── flash-prune.service
│   └── flash-prune.timer
├── web/
│   ├── index.html
│   └── assets/
├── database.rules.json
├── requirements.txt
└── README2.md
```

## Connectivity Considerations

Firebase requires internet access from the Raspberry Pi. LoRa communication between sensors and the base station can operate independently, but cloud upload is unavailable during network outages. Production deployments may benefit from a local queue or offline cache that retries failed Firebase writes.

## Contributing

Contributions are welcome. Before submitting a pull request:

1. Run the application in mock mode.
2. Test relevant API endpoints.
3. Verify no credentials or private configuration are included.
4. Describe hardware-dependent changes and testing performed.

## License

License information has not yet been added to this repository. A license should be selected before the project is published for public use.
