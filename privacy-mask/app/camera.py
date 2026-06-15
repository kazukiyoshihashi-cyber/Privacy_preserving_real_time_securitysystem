"""カメラ入力管理

ウェブカメラ / RTSPストリームからフレームを読み込み、
スレッドセーフな最新フレームバッファを提供する。
接続が切れた場合は RETRY_INTERVAL 秒ごとに自動再接続を試みる。
"""

import logging
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from app import config

logger = logging.getLogger(__name__)


def _is_local_video_file(source) -> bool:
    """sourceがローカルの動画ファイルパスかどうかを判定する（デモ用ループ再生に使用）。"""
    return isinstance(source, str) and Path(source).is_file()


class CameraReader:
    def __init__(self, source):
        self.source = source
        self.is_file = _is_local_video_file(source)
        self.cap = None
        self.frame = None
        self.lock = threading.Lock()
        self.running = False
        self.connected = False
        self.thread = None
        self._placeholder = self._make_placeholder_frame()

        self._open()
        self.start()

    def _open(self) -> bool:
        """VideoCaptureを初期化し、解像度・FPSを設定する。"""
        cap = cv2.VideoCapture(self.source)

        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.HEIGHT)
            cap.set(cv2.CAP_PROP_FPS, config.FPS_TARGET)
            logger.info("Camera opened: %s", self.source)
            self.connected = True
        else:
            logger.warning("Camera failed to open: %s", self.source)
            self.connected = False

        self.cap = cap
        return self.connected

    def start(self):
        """バックグラウンドスレッドでフレーム読み込みを開始する。"""
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._update_loop, daemon=True)
        self.thread.start()

    def _update_loop(self):
        while self.running:
            if not self.connected or self.cap is None or not self.cap.isOpened():
                self.reconnect()
                continue

            ok, frame = self.cap.read()
            if not ok or frame is None:
                if self.is_file:
                    # 動画ファイルの終端に達した場合は先頭からループ再生する（デモ用途）
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue

                logger.warning("Failed to read frame from camera %s", self.source)
                self.connected = False
                if self.cap is not None:
                    self.cap.release()
                continue

            with self.lock:
                self.frame = frame

    def reconnect(self):
        """RETRY_INTERVAL秒待機してから再接続を試みる。"""
        logger.info(
            "Camera disconnected (%s). Retrying in %.1f seconds...",
            self.source,
            config.RETRY_INTERVAL,
        )
        if self.cap is not None:
            self.cap.release()

        time.sleep(config.RETRY_INTERVAL)
        self._open()

    def read_frame(self) -> "np.ndarray | None":
        """最新フレームのコピーを返す。カメラ未接続時はプレースホルダー映像を返す。"""
        with self.lock:
            if self.frame is None:
                return self._placeholder.copy()
            return self.frame.copy()

    @staticmethod
    def _make_placeholder_frame() -> np.ndarray:
        """カメラ未接続時に表示する案内用フレームを生成する（デモ・接続待機表示用）。"""
        frame = np.zeros((config.HEIGHT, config.WIDTH, 3), dtype=np.uint8)
        frame[:] = (26, 13, 5)  # BGR: 濃紺背景 (#050D1A相当)

        # 英語タイトルはOpenCVで描画
        title = "CAMERA NOT CONNECTED"
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale, thickness = 1.2, 2
        (tw, th), _ = cv2.getTextSize(title, font, scale, thickness)
        x = (config.WIDTH - tw) // 2
        y = config.HEIGHT // 2 - 20
        cv2.putText(frame, title, (x, y), font, scale, (255, 212, 0), thickness, cv2.LINE_AA)

        # 日本語の説明文はPillow経由で描画（OpenCVは日本語フォント非対応）
        try:
            from PIL import Image, ImageDraw, ImageFont

            jp_font = None
            for path in (
                "/System/Library/Fonts/Hiragino Sans GB.ttc",  # macOS
                "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",  # Linux
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "C:\\Windows\\Fonts\\meiryo.ttc",  # Windows
            ):
                try:
                    jp_font = ImageFont.truetype(path, 28)
                    break
                except OSError:
                    continue

            if jp_font is not None:
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(rgb_frame)
                draw = ImageDraw.Draw(pil_img)
                text = "カメラ未接続 - 接続を確認してください"
                bbox = draw.textbbox((0, 0), text, font=jp_font)
                tw = bbox[2] - bbox[0]
                draw.text(
                    ((config.WIDTH - tw) // 2, y + th + 30),
                    text,
                    font=jp_font,
                    fill=(230, 241, 255),
                )
                frame = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        except Exception:
            logger.exception("Failed to draw placeholder text")

        return frame

    def is_connected(self) -> bool:
        return self.connected and self.cap is not None and self.cap.isOpened()

    def release(self):
        """スレッドを停止し、カメラを解放する。"""
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=2.0)
        if self.cap is not None:
            self.cap.release()
