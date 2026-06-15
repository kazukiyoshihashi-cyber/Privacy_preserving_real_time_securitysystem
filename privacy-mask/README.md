# Privacy Mask - プライバシー保護型リアルタイム防犯システム (PoC)

カメラ映像（ウェブカメラ / RTSP）から YOLOv8-pose で人物を検知し、
**モザイク / シルエット / スケルトン** の3モードでリアルタイムに匿名化して
ブラウザ上で生映像と加工映像を並べてモニタリングする PoC システムです。

**クラウドへの送信は一切ありません。すべての処理はローカル（エッジ端末）内で完結します。**

---

## 構成

```
privacy-mask/
├── app/
│   ├── main.py          # FastAPIエントリーポイント・ルーティング
│   ├── camera.py         # カメラ入力・RTSPリトライ管理
│   ├── detector.py        # YOLOv8推論・キーポイント取得
│   ├── masker.py          # 匿名化処理（3モード）
│   ├── streamer.py        # MJPEGフレーム生成・配信
│   └── config.py          # 設定値（解像度・信頼度・モード等）
├── static/
│   └── index.html         # ダッシュボードUI
├── models/                 # YOLOv8モデルファイル置き場（.gitignore）
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

---

## 1. セットアップ手順

### 1-1. pip を使う場合 (ローカル開発)

Python 3.11 系を推奨します。

```bash
cd privacy-mask

# 仮想環境の作成（任意だが推奨）
python3.11 -m venv venv
source venv/bin/activate   # Windowsの場合: venv\Scripts\activate

# 依存パッケージのインストール
pip install -r requirements.txt
```

初回起動時に `ultralytics` が `yolov8n-pose.pt` モデルを自動でダウンロードします
（`privacy-mask/models/` ディレクトリに保存されます）。インターネット接続が必要です。

### 1-2. Docker を使う場合

```bash
cd privacy-mask
docker-compose build
```

---

## 2. 起動コマンド

### 2-1. pip / ローカル環境

```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- `--reload` は開発時のみ推奨（コード変更を自動反映）。本番運用では外してください。

### 2-2. Docker

```bash
docker-compose up
```

バックグラウンド起動する場合:

```bash
docker-compose up -d
```

停止:

```bash
docker-compose down
```

---

## 3. ブラウザでの確認方法

起動後、ブラウザで以下にアクセスしてください。

```
http://localhost:8000
```

NVR（録画機）風のダッシュボードが表示されます。

- **左サイドバー**：導入先企業のブランディング枠、システム状態（カメラ接続 / AIモデル / クラウド送信:なし）、
  監視カメラ一覧、検知ログ（リアルタイム更新・映像は含まずメタデータのみ）
- **トップバー**：タイトル + パルスアニメーション付き "LIVE" バッジ、モード切り替えボタン
  （モザイク / シルエット / スケルトン）、ライブ時計
- **メイン映像エリア**：左に RAW VIDEO（生映像）、右に AI-PROCESSED VIDEO（加工映像）を並べて表示。
  各映像にCCTV風の日時オーバーレイ、加工映像側に検知人数バッジを表示
- **ステータスバー**：検知人数 / FPS / 遅延(ms) / クラウド送信:なし

### 動作確認チェック

- [ ] `pip install -r requirements.txt` が通る
- [ ] `python -m uvicorn app.main:app --reload` で起動できる
- [ ] `http://localhost:8000` でダッシュボードが表示される
- [ ] 生映像と加工映像が並んで表示される
- [ ] 3つのモード（モザイク / シルエット / スケルトン）が切り替わる
- [ ] サイドバーの検知ログにイベント（起動・モード変更・人物検知）が表示される
- [ ] `GET /health` が `{"status": "ok", "camera": true, "model": true}` を返す
- [ ] `GET /stats` が `{"fps": ..., "persons": ..., "mode": ..., "latency_ms": ...}` を返す
- [ ] `GET /events` が検知・モード変更・システムイベントのログを返す
- [ ] `docker-compose up` でコンテナ起動できる

---

## 4. RTSP接続への切り替え方

デフォルトはウェブカメラ（デバイス番号 `0`）です。RTSPカメラに接続する場合は
[`app/config.py`](app/config.py) の `CAMERA_SOURCE` を変更してください。

```python
# app/config.py

# ウェブカメラの場合（デバイス番号）
CAMERA_SOURCE = 0

# RTSPカメラの場合（文字列のURLを指定）
CAMERA_SOURCE = "rtsp://username:password@192.168.1.50:554/stream1"
```

- 接続が切れた場合、`RETRY_INTERVAL`（デフォルト5秒）間隔で自動的に再接続を試みます。
- Docker環境でウェブカメラを使う場合は `docker-compose.yml` の
  `devices` セクションでホストのカメラデバイス（`/dev/video0` など）をマウントしてください。
  RTSPカメラの場合、ネットワーク経由でアクセスするため `devices` の指定は不要です
  （該当行を削除またはコメントアウトしてください）。

---

## 5. Jetson環境への展開メモ (Phase 1)

NVIDIA Jetson (Jetson Orin Nano / Xavier NX 等) へ展開する際のポイントです。

1. **ベースイメージ**
   - `python:3.11-slim` の代わりに NVIDIA 提供の `l4t-base` / `l4t-pytorch` 系イメージ、
     または JetPack に同梱の Python 環境を利用してください。
   - `opencv-python-headless` は Jetson 用にソースビルドが必要になる場合があります
     （JetPackにはOpenCVがプリインストールされていることが多いため、システムのOpenCVを利用する構成も検討してください）。

2. **GPU推論の有効化**
   - `ultralytics` の YOLO は CUDA が利用可能な場合自動でGPUを使用します。
   - `app/detector.py` の `self.model.predict(...)` に `device=0`（GPU）を明示することで
     確実にGPU推論へ切り替えられます。
   - TensorRT化（`model.export(format="engine")`）でさらなる高速化が可能です（Phase2想定）。

3. **カメラ入力**
   - CSIカメラ（IMX219等）を使う場合は `CAMERA_SOURCE` に GStreamerパイプライン文字列を
     指定し、`cv2.VideoCapture(source, cv2.CAP_GSTREAMER)` で開く構成に拡張してください。
   - RTSPカメラの場合は本PoCのコードのまま動作します。

4. **リソース制約**
   - `config.WIDTH` / `config.HEIGHT` / `config.FPS_TARGET` を Jetson のスペックに応じて
     下げることで、遅延（目標: 500ms以内）を抑制してください。
   - `MODEL_NAME` を `yolov8n-pose.pt`（最軽量）のまま使う、または量子化モデルの利用を検討してください。

5. **自動起動・死活監視**
   - `docker-compose.yml` の `restart: unless-stopped` により、プロセスクラッシュ時は
     自動的に再起動されます。Jetson起動時にコンテナを自動起動する場合は
     `systemd` ユニットや `docker` の起動時自動実行設定を併用してください。

6. **モデルキャッシュ**
   - `./models:/app/models` のボリュームマウントにより、初回ダウンロードした
     `yolov8n-pose.pt` がホスト側に保持され、コンテナ再作成時の再ダウンロードを防ぎます。

---

## 6. 主な設定値 (`app/config.py`)

| 設定項目 | 説明 | デフォルト |
|---|---|---|
| `CAMERA_SOURCE` | カメラソース（デバイス番号 or RTSP URL） | `0` |
| `WIDTH` / `HEIGHT` | 映像解像度 | `1280` / `720` |
| `FPS_TARGET` | 目標フレームレート | `30` |
| `CONFIDENCE_THRESHOLD` | 検知信頼度のしきい値 | `0.4` |
| `MAX_PERSONS` | 同時検知人数の上限 | `10` |
| `DEFAULT_MODE` | 起動時の匿名化モード | `"mosaic"` |
| `MOSAIC_BLOCK_SIZE` | モザイクのブロックサイズ(px) | `20` |
| `MODEL_NAME` | YOLOv8-poseモデル名 | `"yolov8n-pose.pt"` |
| `RETRY_INTERVAL` | カメラ再接続間隔(秒) | `5.0` |
| `JPEG_QUALITY` | MJPEGストリームのJPEG品質 | `80` |
| `EVENT_LOG_SIZE` | 検知イベントログの保持件数 | `50` |

---

## 7. APIエンドポイント

| Method | Path | 説明 |
|---|---|---|
| GET | `/` | ダッシュボードHTML |
| GET | `/raw_feed` | 生映像 MJPEGストリーム |
| GET | `/processed_feed` | 加工（匿名化）映像 MJPEGストリーム |
| POST | `/config` | モード変更 `{"mode": "mosaic"|"silhouette"|"skeleton"}` |
| GET | `/health` | 死活確認 `{"status": "ok", "camera": bool, "model": bool}` |
| GET | `/stats` | 統計情報 `{"fps": float, "persons": int, "mode": str, "latency_ms": float}` |
| GET | `/events` | 検知ログ（新しい順） `{"events": [{"time": str, "type": str, "message": str}, ...]}` |

---

## 8. 注意事項

- 生映像はメモリ上でのみ処理され、ディスクやクラウドへの保存・送信は一切行いません。
- 検知ログ（`/events`、サイドバーの「検知ログ」）も同様に、時刻・種別・メッセージのみを
  メモリ上に保持するもので、映像・画像データは一切含みません（最大 `EVENT_LOG_SIZE` 件、超過分は自動的に破棄）。
- モデルファイル（`yolov8n-pose.pt`）は初回起動時に `ultralytics` 経由で自動ダウンロードされます。
- **ライセンスについて（要確認）**：`ultralytics`（YOLOv8）は **AGPL-3.0** で提供されています。
  AGPL-3.0はOSSとして無償利用できますが、改変したソースコードをネットワーク経由で
  提供する場合に**ソースコード開示義務**が発生する copyleft ライセンスです。
  本システムをクローズドソースの商用製品として販売する場合は、
  (1) Ultralytics社の商用ライセンスを取得する、または
  (2) AGPL非互換の別モデル（例: 商用利用可能なライセンスの姿勢推定モデル）に置き換える、
  のいずれかの対応を検討してください。販売前に必ず法務確認をお願いします。
