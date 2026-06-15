"""YOLOv8-pose による人物検知・骨格推定"""

import logging
from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO

from app import config

logger = logging.getLogger(__name__)

# モデルファイルの保存先 (privacy-mask/models/<MODEL_NAME>)
MODEL_DIR = Path(__file__).resolve().parent.parent / "models"

# PyTorch 2.6+ では torch.load の weights_only デフォルトが True に変更され、
# ultralytics 8.2.0 が読み込む公式チェックポイント(信頼済みソース)が
# UnpicklingError になるため、weights_only=False を既定値として補正する。
_torch_load = torch.load


def _torch_load_weights_only_false(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _torch_load(*args, **kwargs)


torch.load = _torch_load_weights_only_false


class PoseDetector:
    def __init__(self):
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        model_path = MODEL_DIR / config.MODEL_NAME

        logger.info("Loading pose model: %s", model_path)
        # ファイルが存在しない場合、ultralyticsが自動的にダウンロードする
        self.model = YOLO(str(model_path))
        logger.info("Pose model loaded successfully")

    def detect(self, frame: np.ndarray) -> list[dict]:
        """フレームから人物を検知し、bbox・confidence・keypointsを返す。

        Returns:
            [
              {
                "bbox": [x1, y1, x2, y2],
                "confidence": float,
                "keypoints": [{"x": float, "y": float, "score": float}, ...]  # 17点
              },
              ...
            ]
        """
        detections: list[dict] = []

        results = self.model.predict(
            frame,
            conf=config.CONFIDENCE_THRESHOLD,
            max_det=config.MAX_PERSONS,
            verbose=False,
        )

        if not results:
            return detections

        result = results[0]
        boxes = result.boxes
        keypoints_data = result.keypoints

        if boxes is None or len(boxes) == 0:
            return detections

        for i in range(len(boxes)):
            confidence = float(boxes.conf[i])
            if confidence < config.CONFIDENCE_THRESHOLD:
                continue

            x1, y1, x2, y2 = boxes.xyxy[i].tolist()

            keypoints: list[dict] = []
            if keypoints_data is not None and i < len(keypoints_data):
                kp_xy = keypoints_data.xy[i]
                kp_conf = keypoints_data.conf[i] if keypoints_data.conf is not None else None

                for j in range(kp_xy.shape[0]):
                    x, y = kp_xy[j].tolist()
                    score = float(kp_conf[j]) if kp_conf is not None else 0.0
                    keypoints.append({"x": float(x), "y": float(y), "score": score})

            detections.append(
                {
                    "bbox": [float(x1), float(y1), float(x2), float(y2)],
                    "confidence": confidence,
                    "keypoints": keypoints,
                }
            )

        return detections
