from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path
from fastapi.staticfiles import StaticFiles

from .models import SensorReading
from .storage import FirebaseStorage
from .radio import RadioReceiver

storage = FirebaseStorage()
radio = RadioReceiver(storage)
web_dir = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    storage.initialize()
    radio.start()
    yield
    radio.stop()


app = FastAPI(
    title="F.L.A.S.H. Base Station",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/assets",
    StaticFiles(directory=web_dir / "assets"),
    name="assets",
)


@app.get("/")
def root():
    return FileResponse(web_dir / "index.html")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "radio_mode": radio.mode,
        "database": "firebase-realtime-database",
        "firebase_connected": storage.is_ready,
    }


@app.post("/api/readings", status_code=201)
def ingest_reading(reading: SensorReading):
    key = storage.insert_reading(reading)
    return {"stored": True, "key": key}


@app.get("/api/readings/latest")
def latest_readings():
    return storage.latest_per_node()


@app.get("/api/readings/{node_id}")
def readings_for_node(node_id: str, limit: int = 100):
    if limit < 1 or limit > 5000:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 5000")
    return storage.for_node(node_id, limit)


@app.get("/api/nodes")
def nodes():
    return storage.node_summary()


@app.delete("/api/maintenance/prune")
def prune_old_readings(days: int = 30):
    if days < 1:
        raise HTTPException(status_code=400, detail="days must be >= 1")
    deleted = storage.prune_older_than(days)
    return {"deleted": deleted, "retention_days": days}
