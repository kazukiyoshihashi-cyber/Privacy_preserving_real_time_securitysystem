"""Privacy Mask - 設定値"""

# カメラソース: 0 = デフォルトWebカメラ(デバイス番号)
# RTSPを使う場合は文字列で "rtsp://user:pass@host:port/stream" のように指定する
CAMERA_SOURCE = 0

# 映像解像度
WIDTH = 1280
HEIGHT = 720

# 目標フレームレート
FPS_TARGET = 30

# 人物検知の信頼度しきい値 (0.0 - 1.0)
CONFIDENCE_THRESHOLD = 0.4

# 同時検知する人数の上限
MAX_PERSONS = 10

# キーポイント(骨格)の信頼度しきい値
KEYPOINT_CONFIDENCE_THRESHOLD = 0.3

# 匿名化モード: "mosaic" / "silhouette" / "skeleton"
DEFAULT_MODE = "mosaic"

# モザイクのブロックサイズ (px)
MOSAIC_BLOCK_SIZE = 20

# YOLOv8-poseモデル名 (初回起動時に自動ダウンロードされる)
MODEL_NAME = "yolov8n-pose.pt"

# カメラ再接続のリトライ間隔 (秒)
RETRY_INTERVAL = 5.0

# MJPEGストリームのJPEG品質 (0-100)
JPEG_QUALITY = 80

# 検知イベントログの保持件数
EVENT_LOG_SIZE = 50
