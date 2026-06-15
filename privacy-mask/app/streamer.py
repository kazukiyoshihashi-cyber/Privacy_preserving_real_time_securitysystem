"""MJPEGストリーミング生成"""

import logging
import time
from typing import Callable, Generator

import cv2
import numpy as np

from app import config

logger = logging.getLogger(__name__)

MJPEG_BOUNDARY = "frame"


def generate_mjpeg(frame_getter: Callable[[], "np.ndarray | None"]) -> Generator[bytes, None, None]:
    """frame_getter()から取得したフレームをMJPEGとしてyieldする。

    multipart/x-mixed-replace 形式。
    エラー発生時はそのフレームをスキップし、処理を継続する。
    """
    encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), config.JPEG_QUALITY]
    frame_interval = 1.0 / config.FPS_TARGET

    while True:
        start = time.time()

        try:
            frame = frame_getter()
            if frame is None:
                time.sleep(0.05)
                continue

            ok, buffer = cv2.imencode(".jpg", frame, encode_params)
            if not ok:
                continue

            jpg_bytes = buffer.tobytes()

            yield (
                b"--" + MJPEG_BOUNDARY.encode() + b"\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(jpg_bytes)).encode() + b"\r\n\r\n"
                + jpg_bytes + b"\r\n"
            )
        except GeneratorExit:
            break
        except Exception:
            logger.exception("Error while generating MJPEG frame, skipping")
            time.sleep(0.1)
            continue

        elapsed = time.time() - start
        sleep_time = frame_interval - elapsed
        if sleep_time > 0:
            time.sleep(sleep_time)
