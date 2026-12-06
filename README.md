# mirai-gbot-py

[mirai-gbot](https://mirai-gbot.vercel.app/) は、行政の手続きや制度について相談できる日本語のチャットボットです。このリポジトリには、その Web アプリを Python から呼び出すための非公式クライアントがあります。

> **注意**
>
> このライブラリは非公式です。mirai-gbot の運営者とは関係ありません。
> mirai-gbot は YouTube 配信で作られたプロトタイプで、今後公開を終了する予定です。終了後はこのライブラリも動かなくなります。
> 回答には誤りが含まれる場合があります。正式な手続きは、各行政機関の窓口や公式サイトで確認してください。
> 個人情報は入力しないでください。
> 短時間に大量のリクエストを送らないでください。

## 特徴

- 行政相談のチャット（通常の相談と、支援制度の探索）
- 返答のストリーミング受信
- 会話履歴の管理
- やさしい日本語モード
- 振り仮名の取得
- 同期クライアントと非同期クライアント
- コマンドラインインターフェース
- 同期クライアントは追加の依存なしで動作

## 動作環境

Python 3.9 以上で動作します。非同期クライアントを使う場合だけ httpx が必要です。

## インストール

GitHub から取得して、このディレクトリでインストールします。

```bash
git clone https://github.com/takoyaki150141/mirai-gbot-py.git
cd mirai-gbot-py
pip install -e .
```

非同期クライアントも使う場合:

```bash
pip install -e ".[async]"
```

## 使い方

### 質問する

```python
from mirai_gbot import MiraiClient

client = MiraiClient()
result = client.chat("引っ越しのときに必要な手続きは？")

print(result.answer)
for source in result.sources:
    print(source.title, source.url)
```

`ChatResult` には次の属性があります。

| 属性 | 内容 |
| --- | --- |
| `text` | サーバーが返した文字列全体 |
| `answer` | 末尾の出典行を除いた本文 |
| `sources` | 出典行から取り出した `Source` のタプル |

### ストリーミングで受け取る

```python
from mirai_gbot import MiraiClient

client = MiraiClient()

for chunk in client.stream("児童手当はどうやって申請する？"):
    print(chunk, end="", flush=True)
print()
```

`chunk` は UTF-8 の文字の途中で切れないように分割されます。すべて連結すると、`chat()` が返す `text` と同じ文字列になります。

### 会話を続ける

```python
from mirai_gbot import MiraiClient

client = MiraiClient()
conversation = client.conversation()

conversation.send("引っ越しのときに必要な手続きは？")
result = conversation.send("引っ越したあとに必要なものは？")

print(result.answer)
print(len(conversation.history))  # 4
```

`Conversation` はすべてのやり取りを保持します。サーバーに送るのは、そのうち最後の 20 件だけです。`reset()` を呼ぶと履歴を消せます。

`conversation.stream()` も使えます。最後まで読み切るとやり取りが履歴に追加され、`conversation.last_result` に `ChatResult` が入ります。途中で `break` すると履歴には追加されません。

### 支援制度の探索とやさしい日本語

```python
result = client.chat(
    "使える支援制度を探したいです。",
    mode="support",
    easy_japanese=True,
)
print(result.answer)
```

`mode` は `"chat"`（通常の相談）か `"support"`（支援制度の探索）です。`support` では、いくつかの質問に答えると、利用できそうな給付・手当・減免・相談窓口を案内します。会話を続ける場合は `conversation(mode="support")` を使います。

### 振り仮名を取得する

```python
texts = ["引っ越しの手続き", "児童手当"]

for tokens in client.furigana(texts):
    print([(token.text, token.reading) for token in tokens])
```

戻り値は、入力した文字列 1 件につき 1 つの `FuriganaToken` のリストです。読みがない部分は `reading=None` になります。

### 非同期クライアント

```python
import asyncio

from mirai_gbot import AsyncMiraiClient


async def main() -> None:
    async with AsyncMiraiClient() as client:
        async for chunk in client.stream("確定申告が必要なのはどんな人？"):
            print(chunk, end="", flush=True)
        print()


asyncio.run(main())
```

`AsyncMiraiClient` は httpx を使います。`httpx.AsyncClient` を `http_client` に渡した場合は、そのクライアントを閉じません。

### エラー処理

```python
from mirai_gbot import APIConnectionError, APIStatusError, RateLimitError

try:
    result = client.chat("質問")
except RateLimitError as exc:
    print("リクエストが多すぎます:", exc.status_code)
except APIStatusError as exc:
    print("サーバーがエラーを返しました:", exc.status_code, exc.body)
except APIConnectionError as exc:
    print("接続できませんでした:", exc)
```

接続エラーと HTTP 429・5xx は、既定で 2 回まで再試行します。`MiraiClient(max_retries=0)` のように指定すると、再試行の回数を変更できます。

### コマンドライン

```bash
mirai-gbot "引っ越しのときに必要な手続きは？"
mirai-gbot --mode support --easy-japanese
Get-Content question.txt | mirai-gbot
python -m mirai_gbot "児童手当はどうやって申請する？"
```

引数を省略すると対話モードになります。`/reset`、`/mode`、`/easy`、`/quit` が使えます。

## API について

このライブラリは、公開されている Web アプリが使っている通信を元にしています。次の 2 つのエンドポイントを使います。

- `POST /api/chat`
  - リクエスト: `{"messages": [{"role": "user", "content": "..."}], "mode": "chat", "easyJapanese": false}`
  - レスポンス: `text/plain` のストリーム
- `POST /api/furigana`
  - リクエスト: `{"texts": ["..."]}`
  - レスポンス: `{"results": [[["引", "ひ"], ["っ"], ...]]}`

非公式の API なので、予告なく変更される可能性があります。接続先を変える場合は `MiraiClient(base_url="...")` を指定してください。

## 開発

テストは標準ライブラリの `unittest` で書いています。

```bash
python -m unittest discover -s tests -v
```

`examples/` に実行できるサンプルがあります。

## ライセンス

MIT
