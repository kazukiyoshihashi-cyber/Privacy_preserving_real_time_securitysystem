# デプロイ手順（クライアント向けUIデモ公開）

このドキュメントは、`privacy-mask` を**クライアント向けUIデモ**として
インターネット上に公開するための手順です。

---

## 1. なぜ Vercel ではなく Render / AWS なのか

このアプリは Vercel の Python サーバーレス関数（サイズ上限 ~250MB、
リクエスト単位の短時間実行）には乗りません。

- 依存パッケージ（`torch` + `ultralytics` + `opencv-python-headless` 等）だけで
  数百MB〜2GB超になり、サーバーレス関数のサイズ上限を超える
- `/raw_feed` `/processed_feed` は **常時接続のMJPEGストリーム**であり、
  バックグラウンドスレッドで推論を継続する常駐プロセスが必要
  （サーバーレスのリクエスト/レスポンス単位の実行モデルと相性が悪い）

そのため、**Dockerコンテナを常駐起動できるサービス**（Render / Railway / Fly.io /
AWS App Runner・ECS・EC2 など）が適しています。本リポジトリには
[`Dockerfile`](Dockerfile) と [`docker-compose.yml`](docker-compose.yml) が
既に用意されています。

---

## 2. デモ環境での注意点（カメラが無い場合）

クラウド上にはWebカメラが存在しないため、`/health` の `camera` は `false` に
なりますが、アプリは正常に動作します。

- `/raw_feed` `/processed_feed` は「CAMERA NOT CONNECTED / カメラ未接続」と
  表示するプレースホルダー映像を配信します（[app/camera.py](app/camera.py)）
- UI（NVR風ダッシュボード・モード切替・検知ログ・ステータスバー等）は
  通常通り確認できます

### より説得力のあるデモにする場合（任意）

サンプル動画ファイル（人物が映っている`.mp4`など）を用意できる場合、
[`app/config.py`](app/config.py) の `CAMERA_SOURCE` をそのファイルパスに
変更すると、動画をループ再生しながらAI匿名化処理のデモができます。

```python
# app/config.py
CAMERA_SOURCE = "assets/demo.mp4"  # 動画ファイルパスを指定するとループ再生される
```

動画ファイルは著作権・肖像権に問題のない素材を使用してください。

---

## 3. Render へのデプロイ（推奨・最も簡単）

1. このリポジトリをGitHub等にpushする
2. [Render](https://render.com) にログイン → **New +** → **Web Service**
3. リポジトリを選択し、以下を設定
   - **Environment**: `Docker`
   - **Dockerfile Path**: `privacy-mask/Dockerfile`（モノレポの場合）
   - **Plan**: Starter以上を推奨
     （`torch`+`ultralytics`はメモリを多く使うため、Freeプラン(512MB)では
     起動に失敗する場合があります。最低 1GB以上のプランを推奨）
4. **Create Web Service** を押すとビルド・デプロイが始まります
5. 完了後に発行されるURL（`https://xxxx.onrender.com`）にアクセス

環境変数の追加は不要です（`Dockerfile`がデフォルトで`$PORT`に対応済み）。

---

## 4. AWS へのデプロイ（App Runner + ECR）

### 4-1. ECRにイメージをpush

```bash
cd privacy-mask

# ECRリポジトリ作成（初回のみ）
aws ecr create-repository --repository-name privacy-mask

# ログイン
aws ecr get-login-password --region <REGION> \
  | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com

# ビルド & push
docker build -t privacy-mask .
docker tag privacy-mask:latest <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/privacy-mask:latest
docker push <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/privacy-mask:latest
```

### 4-2. App Runner サービス作成

1. AWSコンソール → **App Runner** → **Create service**
2. ソース: **Container registry** → 上記でpushしたECRイメージを選択
3. ポート: `8000`
4. インスタンス: **2 vCPU / 4 GB メモリ**以上を推奨
   （`torch`+`ultralytics`のロードに最低限必要）
5. デプロイ完了後、発行されるURL（`https://xxxx.awsapprunner.com`）にアクセス

### 4-3. EC2 + docker-compose で動かす場合

実カメラ（USBカメラ/RTSP）に接続する**現地サーバー的な構成**にしたい場合は、
EC2（またはオンプレ機）に本リポジトリをcloneし、

```bash
cd privacy-mask
docker-compose up -d
```

で起動できます。この場合は `docker-compose.yml` の `devices` セクションで
カメラデバイス、またはRTSP接続を設定してください（[README.md](README.md) の
「4. RTSP接続への切り替え方」を参照）。

---

## 5. デプロイ後の確認チェックリスト

- [ ] `https://<デプロイ先URL>/` でNVR風ダッシュボードが表示される
- [ ] `https://<デプロイ先URL>/health` が `{"status": "ok", ...}` を返す
- [ ] モード切替ボタン（モザイク/シルエット/スケルトン）が反応する
- [ ] サイドバーの検知ログに起動イベントが表示される
- [ ] `/raw_feed` `/processed_feed` が「CAMERA NOT CONNECTED」プレースホルダー
      （またはデモ動画）を表示する

---

## 6. セキュリティ上の注意

クライアント向けに公開URLを共有する場合:

- このPoCには認証機能がありません。デモ目的の一時公開に限定し、
  終了後はサービスを停止してください
- 実カメラを接続したまま外部公開すると、映像が誰でも閲覧可能になります。
  実カメラ運用は社内ネットワーク限定（VPN等）にするか、認証を追加してください
