"""Privacy Mask - FastAPI エントリーポイント

カメラ映像をリアルタイムでAI匿名化し、ブラウザにMJPEGで配信する。
クラウド送信は一切行わず、すべての処理はローカルで完結する。
"""

import logging
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from app import config
from app.camera import CameraReader
from app.detector import PoseDetector
from app.masker import Masker
from app.streamer import MJPEG_BOUNDARY, generate_mjpeg

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

VALID_MODES = ("mosaic", "silhouette", "skeleton")
MODE_LABELS = {"mosaic": "モザイク", "silhouette": "シルエット", "skeleton": "スケルトン"}


class AppState:
    """アプリケーション全体で共有する状態。"""

    def __init__(self):
        self.camera: CameraReader | None = None
        self.detector: PoseDetector | None = None
        self.masker: Masker | None = None

        self.mode: str = config.DEFAULT_MODE
        self.detections: list[dict] = []
        self.fps: float = 0.0
        self.latency_ms: float = 0.0

        self.running = False
        self.lock = threading.Lock()
        self.detection_thread: threading.Thread | None = None

        self.events: deque = deque(maxlen=config.EVENT_LOG_SIZE)


state = AppState()


def add_event(message: str, event_type: str = "info"):
    """検知・モード変更・システムイベントをログに追加する（映像は保存しない）。"""
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "type": event_type,
        "message": message,
    }
    with state.lock:
        state.events.append(entry)


def detection_loop():
    """バックグラウンドで人物検知を継続実行し、最新結果を保持する。"""
    last_time = time.time()
    last_person_count = -1

    while state.running:
        frame = state.camera.read_frame()
        if frame is None:
            time.sleep(0.05)
            continue

        infer_start = time.time()
        try:
            detections = state.detector.detect(frame)
        except Exception:
            logger.exception("Detection error, skipping frame")
            detections = state.detections

        latency_ms = (time.time() - infer_start) * 1000.0

        now = time.time()
        dt = now - last_time
        last_time = now
        fps = (1.0 / dt) if dt > 0 else 0.0

        person_count = len(detections)
        if person_count != last_person_count:
            if person_count > 0:
                add_event(f"人物を検知しました（{person_count}名）", "detection")
            elif last_person_count > 0:
                add_event("人物が画面から見えなくなりました", "detection")
            last_person_count = person_count

        with state.lock:
            state.detections = detections
            state.latency_ms = latency_ms
            state.fps = fps


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Privacy Mask application...")

    state.camera = CameraReader(config.CAMERA_SOURCE)
    state.detector = PoseDetector()
    state.masker = Masker()

    state.running = True
    state.detection_thread = threading.Thread(target=detection_loop, daemon=True)
    state.detection_thread.start()

    add_event("システムを起動しました（監視開始）", "system")
    logger.info("Privacy Mask application started")

    yield

    logger.info("Shutting down Privacy Mask application...")
    state.running = False
    if state.camera is not None:
        state.camera.release()


app = FastAPI(title="Privacy Mask", lifespan=lifespan)


# ----------------------------------------------------------------------
# frame getters (MJPEGストリームへ渡す)
# ----------------------------------------------------------------------
def get_raw_frame() -> "np.ndarray | None":
    if state.camera is None:
        return None
    return state.camera.read_frame()


def get_processed_frame() -> "np.ndarray | None":
    if state.camera is None or state.masker is None:
        return None

    frame = state.camera.read_frame()
    if frame is None:
        return None

    with state.lock:
        detections = state.detections
        mode = state.mode

    try:
        return state.masker.process(frame, detections, mode)
    except Exception:
        logger.exception("Masking error, returning raw frame")
        return frame


# ----------------------------------------------------------------------
# routes
# ----------------------------------------------------------------------
@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/raw_feed")
async def raw_feed():
    return StreamingResponse(
        generate_mjpeg(get_raw_frame),
        media_type=f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}",
    )


@app.get("/processed_feed")
async def processed_feed():
    return StreamingResponse(
        generate_mjpeg(get_processed_frame),
        media_type=f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}",
    )


@app.post("/config")
async def update_config(request: Request):
    payload = await request.json()
    mode = payload.get("mode")

    if mode not in VALID_MODES:
        return JSONResponse(
            {"error": f"invalid mode: {mode!r}. must be one of {VALID_MODES}"},
            status_code=400,
        )

    with state.lock:
        state.mode = mode

    add_event(f"匿名化モードを「{MODE_LABELS[mode]}」に変更しました", "mode")
    logger.info("Mode changed to: %s", mode)
    return {"mode": mode}


@app.get("/health")
async def health():
    camera_ok = state.camera.is_connected() if state.camera is not None else False
    model_ok = state.detector is not None

    return {
        "status": "ok",
        "camera": camera_ok,
        "model": model_ok,
    }


@app.get("/stats")
async def stats():
    with state.lock:
        return {
            "fps": round(state.fps, 1),
            "persons": len(state.detections),
            "mode": state.mode,
            "latency_ms": round(state.latency_ms, 1),
        }


@app.get("/events")
async def events():
    """検知・モード変更・システムイベントのログ（新しい順）。映像は含まない。"""
    with state.lock:
        return {"events": list(reversed(state.events))}
