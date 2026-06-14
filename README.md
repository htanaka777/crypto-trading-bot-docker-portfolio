# Crypto Trading Bot Docker Portfolio

FastAPI、SQLite、CCXTで構成した暗号資産自動売買ボットのポートフォリオです。
Docker Compose V2で起動でき、公開用の安全な取引デモ画面を備えています。

初期設定は`DEMO_MODE=true`です。この状態ではPhemexを含む外部取引所APIへ
注文を送信しません。画面上の利益確定・損切りシナリオで、シグナル受信から
決済までの状態遷移、価格チャート、損益、取引履歴を確認できます。

## 技術構成

- Python 3.12
- FastAPI / Uvicorn
- SQLite WAL
- CCXT / Phemex Testnet
- Docker / Docker Compose V2
- Pytest

## Docker Composeで起動

必要なものはDocker Desktopです。

```bash
docker compose up --build -d
```

起動後:

- 公開デモ画面: http://127.0.0.1:8000/
- Swagger UI: http://127.0.0.1:8000/docs
- ヘルスチェック: http://127.0.0.1:8000/health

ログ確認:

```bash
docker compose logs -f trading-bot
```

停止:

```bash
docker compose down
```

DBボリュームも削除して初期化:

```bash
docker compose down -v
```

## 公開デモの安全設計

- 公開画面のシナリオは`DemoExchange`だけを使用
- `DEMO_MODE=true`では外部取引所APIを呼び出さない
- APIキーとシークレットはサーバー側の環境変数だけで管理
- 通常の公開デモでは管理キーの設定は不要
- Phemex接続時だけ、操作APIを管理キーで保護
- 書き込みAPIにIP単位の簡易レート制限を適用
- CORSは許可したHTTPSオリジンだけを明示設定
- ブラウザ向けのCSPなど主要なセキュリティヘッダーを付与
- 公開レスポンスには取引所の注文IDや認証情報を含めない

ポートフォリオとして公開する場合は、`DEMO_MODE=true`のデモ画面を一般公開し、
実際のPhemex Testnet操作APIは管理者だけが利用する構成を推奨します。

## 公開デモの設定

通常の公開デモは、`.env`やAPIキーを用意せずに起動できます。
必要に応じて、ポート番号などを環境変数で変更できます。

| 変数 | 初期値 | 説明 |
|---|---:|---|
| `DEMO_MODE` | `true` | 外部APIを呼ばない安全な公開デモ |
| `API_PORT` | `8000` | ホスト側の公開ポート |
| `MONITOR_INTERVAL_SEC` | `5` | 監視処理の実行間隔 |
| `ORDER_QUANTITY_USDT` | `200` | 1トレードの注文金額 |

## Phemex Testnet接続

> この設定は通常の公開デモには必要ありません。

ポートフォリオの公開デモとは分離し、管理者用の環境だけで使用してください。

- [Phemex Testnet](https://testnet.phemex.com/)
- [Testnetアカウント登録](https://testnet.phemex.com/register)
- [Testnetログイン](https://testnet.phemex.com/login)
- [Phemex API Reference](https://phemex-docs.github.io/#overview)

### 管理者向け追加設定

Phemex Testnetへ接続すると、APIから注文やシステム停止などの操作が可能になります。
そのため、第三者が操作できないように`ADMIN_API_KEY`を管理者用の合言葉として使用します。
公開デモを見る人が入力するものではありません。

起動後はトップ画面で`ADMIN_API_KEY`を入力し、**接続を確認**を押します。
認証成功とTestnet残高が表示されたら、**API操作画面**から`POST /signal`を使用できます。
Testnetモードでは外部APIへ実際に注文を送るため、デモ用の利益確定・損切りボタンは
表示されません。

| 変数 | 説明 |
|---|---|
| `PHEMEX_TESTNET` | Phemex Testnetを使用 |
| `PHEMEX_API_KEY` | Phemex TestnetのAPIキー |
| `PHEMEX_API_SECRET` | Phemex TestnetのAPIシークレット |
| `ADMIN_API_KEY` | 管理者だけが操作APIを使うための保護キー |
| `ALLOWED_ORIGINS` | CORSを許可するHTTPSオリジン |
| `WRITE_RATE_LIMIT_REQUESTS` | 制限時間内の書き込み上限 |
| `WRITE_RATE_LIMIT_WINDOW_SEC` | レート制限の時間幅（秒） |

設定例:

```env
DEMO_MODE=false
PHEMEX_TESTNET=true
PHEMEX_API_KEY=your_testnet_api_key
PHEMEX_API_SECRET=your_testnet_api_secret
ADMIN_API_KEY=use_a_long_random_value_here
ALLOWED_ORIGINS=https://portfolio.example.com
```

`DEMO_MODE=false`では、安全のため`ADMIN_API_KEY`、`PHEMEX_API_KEY`、
`PHEMEX_API_SECRET`が空の場合は起動しません。

管理者が操作APIを呼び出す例:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri https://portfolio.example.com/stop `
  -Headers @{"X-Admin-Key"="your_admin_key"}
```

APIキーには取引に必要な最小権限だけを付与し、出金権限は付与しないでください。
`.env`はGit管理対象外です。APIキーや管理キーをGitHubへ登録しないでください。

## 状態機械

```text
0  received
5  entry placed
10 open (TP/SL placed)
12 DCA triggered
15 closed by TP
16 closed by SL
17 cancelled
22 error
```

## テスト

```bash
docker compose --profile test run --rm --build test
```

ローカルPython環境の場合:

```bash
pip install -r requirements-dev.txt
pytest
```

## 注意事項

本リポジトリは設計・実装力を示すポートフォリオです。投資判断、利益、無停止運用を
保証するものではありません。Phemexの提供地域、利用条件、API仕様は実行前に公式情報を
確認してください。
