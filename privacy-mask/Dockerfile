FROM python:3.11-slim

# OpenCV / ultralytics の実行に必要なシステム依存ライブラリ
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 依存パッケージのインストール (キャッシュ効率のため先にコピー)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリケーション本体
COPY app ./app
COPY static ./static

EXPOSE 8000

# Render/Railway/AWS App Runner等はPORT環境変数でリスンポートを指定するため、
# 未設定時は8000を使う（docker-compose / 単体docker runとの互換性を維持）
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
