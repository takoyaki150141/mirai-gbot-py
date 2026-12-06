"""Tests for the asynchronous client, using httpx.MockTransport."""

from __future__ import annotations

import json
import unittest
from typing import List

try:
    import httpx
except ImportError:  # pragma: no cover
    raise unittest.SkipTest("httpx is not installed")

from mirai_gbot import APIStatusError, AsyncMiraiClient

CHAT_TEXT = "非同期の回答です。\n\n出典: [A](https://example.com/a)"


class AsyncClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.requests: List[dict] = []

    def make_client(self, handler, **kwargs) -> AsyncMiraiClient:
        transport = httpx.MockTransport(handler)
        http = httpx.AsyncClient(transport=transport)
        self.addAsyncCleanup(http.aclose)
        kwargs.setdefault("max_retries", 0)
        return AsyncMiraiClient(http_client=http, **kwargs)

    async def test_chat(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(json.loads(request.content))
            return httpx.Response(200, text=CHAT_TEXT)

        client = self.make_client(handler)
        result = await client.chat("質問", easy_japanese=True)

        self.assertEqual(result.answer, "非同期の回答です。")
        self.assertEqual(result.sources[0].url, "https://example.com/a")
        self.assertEqual(
            self.requests[0],
            {
                "messages": [{"role": "user", "content": "質問"}],
                "mode": "chat",
                "easyJapanese": True,
            },
        )

    async def test_stream(self) -> None:
        text = "非同期ストリーム\n\n出典: [A](https://example.com/a)"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=text.encode("utf-8"))

        client = self.make_client(handler)
        chunks = [chunk async for chunk in client.stream("質問")]
        self.assertEqual("".join(chunks), text)

    async def test_furigana(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={"results": [[["引", "ひ"], ["っ"], ["越", "こ"]]]},
            )

        client = self.make_client(handler)
        tokens = await client.furigana("引っ越")

        self.assertEqual([t.text for t in tokens[0]], ["引", "っ", "越"])
        self.assertEqual(tokens[0][0].reading, "ひ")
        self.assertEqual(self.requests[0], {"texts": ["引っ越"]})

    async def test_conversation_keeps_history(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(json.loads(request.content))
            return httpx.Response(200, text="回答")

        client = self.make_client(handler)
        conversation = client.conversation()
        await conversation.send("1")
        await conversation.send("2")

        second = self.requests[1]["messages"]
        self.assertEqual([m["content"] for m in second], ["1", "回答", "2"])
        self.assertEqual(len(conversation.history), 4)

    async def test_conversation_stream(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text="回答")

        client = self.make_client(handler)
        conversation = client.conversation()
        chunks = [chunk async for chunk in conversation.stream("1")]

        self.assertEqual("".join(chunks), "回答")
        self.assertEqual(len(conversation), 2)
        self.assertEqual(conversation.last_result.answer, "回答")  # type: ignore[union-attr]

    async def test_http_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(500, text="boom")

        client = self.make_client(handler)
        with self.assertRaises(APIStatusError) as ctx:
            await client.chat("質問")
        self.assertEqual(ctx.exception.status_code, 500)


if __name__ == "__main__":
    unittest.main()
