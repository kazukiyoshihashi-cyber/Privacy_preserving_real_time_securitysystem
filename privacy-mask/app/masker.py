"""匿名化処理 (mosaic / silhouette / skeleton)"""

import logging

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app import config

logger = logging.getLogger(__name__)

# --- カラー定義 (OpenCVは BGR順) ---------------------------------------

# cyan #00D4FF
CYAN = (255, 212, 0)

# シルエット塗りつぶし色: 濃い青灰色 RGB(30, 20, 40) -> BGR
SILHOUETTE_FILL = (40, 20, 30)

# シルエットの枠線カラー (人物ごとに6色サイクル)
SILHOUETTE_BORDER_COLORS = [
    (255, 212, 0),    # #00D4FF cyan
    (251, 64, 224),   # #E040FB magenta
    (59, 235, 255),   # #FFEB3B yellow
    (255, 77, 124),   # #7C4DFF purple
    (118, 230, 0),    # #00E676 green
    (64, 110, 255),   # #FF6E40 orange
]

# スケルトン: カテゴリ別カラー
SKELETON_COLORS = {
    "head": (59, 235, 255),   # #FFEB3B
    "arm": (255, 212, 0),     # #00D4FF
    "torso": (255, 77, 124),  # #7C4DFF
    "leg": (251, 64, 224),    # #E040FB
}

# COCO 17キーポイント インデックス
# 0: nose, 1: left_eye, 2: right_eye, 3: left_ear, 4: right_ear,
# 5: left_shoulder, 6: right_shoulder, 7: left_elbow, 8: right_elbow,
# 9: left_wrist, 10: right_wrist, 11: left_hip, 12: right_hip,
# 13: left_knee, 14: right_knee, 15: left_ankle, 16: right_ankle
SKELETON_CONNECTIONS = [
    (0, 1, "head"),
    (0, 2, "head"),
    (1, 3, "head"),
    (2, 4, "head"),
    (0, 5, "head"),
    (0, 6, "head"),
    (5, 6, "torso"),
    (5, 11, "torso"),
    (6, 12, "torso"),
    (11, 12, "torso"),
    (5, 7, "arm"),
    (7, 9, "arm"),
    (6, 8, "arm"),
    (8, 10, "arm"),
    (11, 13, "leg"),
    (13, 15, "leg"),
    (12, 14, "leg"),
    (14, 16, "leg"),
]

# 鼻の位置に描画する絵文字
FACE_EMOJI = "\U0001F60A"  # 😊

# 絵文字フォントの候補パス (OS依存)
EMOJI_FONT_CANDIDATES = [
    "/System/Library/Fonts/Apple Color Emoji.ttc",   # macOS
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",  # Linux (Noto)
    "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "C:\\Windows\\Fonts\\seguiemj.ttf",              # Windows
]


class Masker:
    def __init__(self):
        self._emoji_font_cache: dict[int, ImageFont.ImageFont] = {}

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def process(self, frame: np.ndarray, detections: list[dict], mode: str) -> np.ndarray:
        if frame is None:
            return frame

        output = frame.copy()

        if mode == "mosaic":
            return self._apply_mosaic(output, detections)
        if mode == "silhouette":
            return self._apply_silhouette(output, detections)
        if mode == "skeleton":
            return self._apply_skeleton(output, detections)

        return output

    # ------------------------------------------------------------------
    # mosaic mode
    # ------------------------------------------------------------------
    def _apply_mosaic(self, frame: np.ndarray, detections: list[dict]) -> np.ndarray:
        h, w = frame.shape[:2]
        block = config.MOSAIC_BLOCK_SIZE

        for det in detections:
            x1, y1, x2, y2 = self._clip_bbox(det["bbox"], w, h)
            roi = frame[y1:y2, x1:x2]
            if roi.size == 0:
                continue

            mosaic = roi.copy()
            rh, rw = roi.shape[:2]

            for by in range(0, rh, block):
                bey = min(by + block, rh)
                for bx in range(0, rw, block):
                    bex = min(bx + block, rw)
                    top_left_color = roi[by, bx].tolist()
                    mosaic[by:bey, bx:bex] = top_left_color

            frame[y1:y2, x1:x2] = mosaic

            cv2.rectangle(frame, (x1, y1), (x2, y2), CYAN, 1)

        return frame

    # ------------------------------------------------------------------
    # silhouette mode
    # ------------------------------------------------------------------
    def _apply_silhouette(self, frame: np.ndarray, detections: list[dict]) -> np.ndarray:
        h, w = frame.shape[:2]

        for idx, det in enumerate(detections):
            x1, y1, x2, y2 = self._clip_bbox(det["bbox"], w, h)

            cv2.rectangle(frame, (x1, y1), (x2, y2), SILHOUETTE_FILL, -1)

            border_color = SILHOUETTE_BORDER_COLORS[idx % len(SILHOUETTE_BORDER_COLORS)]
            cv2.rectangle(frame, (x1, y1), (x2, y2), border_color, 2)

        return frame

    # ------------------------------------------------------------------
    # skeleton mode
    # ------------------------------------------------------------------
    def _apply_skeleton(self, frame: np.ndarray, detections: list[dict]) -> np.ndarray:
        h, w = frame.shape[:2]

        # bbox領域に半透明の暗いオーバーレイを重ねる
        if detections:
            overlay = frame.copy()
            for det in detections:
                x1, y1, x2, y2 = self._clip_bbox(det["bbox"], w, h)
                cv2.rectangle(overlay, (x1, y1), (x2, y2), (10, 5, 15), -1)
            cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

        nose_points: list[tuple[int, int]] = []

        for det in detections:
            keypoints = det["keypoints"]
            if not keypoints:
                continue

            # 接続線の描画
            for a, b, category in SKELETON_CONNECTIONS:
                if a >= len(keypoints) or b >= len(keypoints):
                    continue
                kp_a, kp_b = keypoints[a], keypoints[b]
                if (
                    kp_a["score"] < config.KEYPOINT_CONFIDENCE_THRESHOLD
                    or kp_b["score"] < config.KEYPOINT_CONFIDENCE_THRESHOLD
                ):
                    continue

                pt_a = (int(kp_a["x"]), int(kp_a["y"]))
                pt_b = (int(kp_b["x"]), int(kp_b["y"]))
                color = SKELETON_COLORS[category]
                cv2.line(frame, pt_a, pt_b, color, 2, cv2.LINE_AA)

            # キーポイント円の描画
            for kp in keypoints:
                if kp["score"] < config.KEYPOINT_CONFIDENCE_THRESHOLD:
                    continue
                pt = (int(kp["x"]), int(kp["y"]))
                cv2.circle(frame, pt, 3, (255, 255, 255), -1, cv2.LINE_AA)

            # 鼻の位置を記録 (絵文字描画用)
            nose = keypoints[0] if len(keypoints) > 0 else None
            if nose is not None and nose["score"] >= config.KEYPOINT_CONFIDENCE_THRESHOLD:
                nose_points.append((int(nose["x"]), int(nose["y"])))

        if nose_points:
            frame = self._draw_face_emojis(frame, nose_points)

        return frame

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _clip_bbox(bbox: list[float], w: int, h: int) -> tuple[int, int, int, int]:
        x1, y1, x2, y2 = bbox
        x1 = max(0, min(int(x1), w - 1))
        y1 = max(0, min(int(y1), h - 1))
        x2 = max(0, min(int(x2), w))
        y2 = max(0, min(int(y2), h))

        if x2 <= x1:
            x2 = min(x1 + 1, w)
        if y2 <= y1:
            y2 = min(y1 + 1, h)

        return x1, y1, x2, y2

    def _get_emoji_font(self, size: int) -> ImageFont.ImageFont:
        if size in self._emoji_font_cache:
            return self._emoji_font_cache[size]

        font: ImageFont.ImageFont | None = None
        for path in EMOJI_FONT_CANDIDATES:
            try:
                font = ImageFont.truetype(path, size)
                break
            except OSError:
                continue

        if font is None:
            font = ImageFont.load_default()

        self._emoji_font_cache[size] = font
        return font

    def _draw_face_emojis(
        self, frame: np.ndarray, points: list[tuple[int, int]], size: int = 32
    ) -> np.ndarray:
        """鼻の位置に😊絵文字をPillowで描画する (OpenCVは絵文字非対応)。"""
        try:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb_frame)
            draw = ImageDraw.Draw(pil_img)
            font = self._get_emoji_font(size)

            for x, y in points:
                position = (x - size // 2, y - size // 2)
                try:
                    draw.text(position, FACE_EMOJI, font=font, embedded_color=True)
                except TypeError:
                    # 古いPillowはembedded_color未対応
                    draw.text(position, FACE_EMOJI, font=font, fill=(255, 235, 59))

            return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        except Exception:
            logger.exception("Failed to draw face emoji")
            return frame
