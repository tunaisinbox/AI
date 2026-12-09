# AIチャットアプリ 一式スターターキット

zeta風のキャラクターチャットUI（ブラウザ＋JSON管理）と、Google Colab（T4 GPU）上のAI推論サーバー、そして固定URL化するためのCloudflare Workers中継コードをまとめたセットです。

---

## 1. フォルダとファイル一覧

```text
zeta_ai_chat_bundle/
├── README.md                         # この説明書
├── frontend/
│   └── index.html                    # チャット画面（Cloudflare Pages / Vercel で公開）
├── colab/
│   └── colab_server.py               # Google Colab用 AI推論＋FastAPI＋ngrok公開コード
├── worker/
│   ├── worker.js                     # Cloudflare Workers 中継コード（固定URL・認証付与）
│   └── wrangler.toml                 # Wrangler デプロイ設定例
└── samples/
    ├── world_pack_aoi.json           # キャラ設定・ロアブックのサンプルJSON
    └── memory_state_sample.json      # 会話履歴・記憶メモのサンプルJSON
```

---

## 2. 全体のつながり方

1. **フロントエンド (`frontend/index.html`)**
   - 画面表示、キャラ作成、会話履歴・記憶・ロアブックJSONの読み書きを担当（ブラウザの `localStorage` に自動保存）。
2. **中継プロキシ (`worker/worker.js`)** ※最初は省略して直接Colabへ繋いでもOK
   - 固定URL（`https://xxxx.workers.dev`）を提供し、ColabのURLが変わっても画面側の設定を変えずに済むようにします。
   - 秘密の合言葉ヘッダー（`X-AI-Key`）を自動付与してColabへ転送します。
3. **AIバックエンド (`colab/colab_server.py`)**
   - T4 GPU上で `Qwen2.5-7B-Instruct`（4bit量子化）を動かし、JSONを受け取って返答を生成します。

---

## 3. セットアップ手順

### ステップ1：Google Colab で AI サーバーを起動する
1. Google Colab で新しいノートブックを開き、「ランタイム」→「ランタイムのタイプを変更」で **T4 GPU** を選択します。
2. `colab/colab_server.py` の中身をセルに貼り付けて実行します。
   - 必要に応じて `NGROK_AUTH_TOKEN` や `EXPECTED_API_KEY` を設定してください。
3. 完了すると表示される **`公開API URL`（`https://xxxx.ngrok-free.app` など）** をコピーします。

### ステップ2：フロントエンド（チャット画面）を公開する
1. `frontend/index.html` を **Cloudflare Pages**（または Vercel）にアップロードして公開します。
2. 公開URLを開き、右下「プロフィール」タブの **「AI API の URL」** にステップ1のURL（またはステップ3のWorkers URL）を入れて「保存」を押します。
   - ※ URLが空のままでもデモ返信モードでUIテストができます。

### ステップ3：（推奨）Cloudflare Workers で固定URL化する
Colabを再起動するたびにURLが変わる手間を省くための手順です。
1. Cloudflare ダッシュボードの「Workers & Pages」から新しい Worker を作成し、`worker/worker.js` の内容を貼り付けてデプロイします。
2. Worker の「設定」→「変数とシークレット」に以下を追加します。
   - `COLAB_API_URL`: Colabで発行された `https://xxxx.ngrok-free.app`
   - `AI_SHARED_KEY`: Colab側の `EXPECTED_API_KEY` と同じ文字列（設定した場合）
3. フロントエンドの「プロフィール」画面には、この **Worker の URL（`https://xxxx.workers.dev`）** を1回だけ登録します。次回からはColabのURLが変わるたびにWorkerの変数だけ書き換えればOKです。

---

## 4. JSONの入出力方法

- **キャラ＋ロアブック (`world_pack`)**
  - インポート：右下「プロフィール」→「world_packをインポート」から `.json` を選択。
  - エクスポート：トーク画面右上の「…」→「world_packを書き出し」。
- **会話履歴＋記憶 (`memory_state`)**
  - エクスポート／インポート：トーク画面右上の「…」から書き出し・読み込みが可能。
