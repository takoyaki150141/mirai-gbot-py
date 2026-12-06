"""Tests for the synchronous client, using a local mock server."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import List, Optional

from mirai_gbot import (
    APIStatusError,
    ChatResult,
    Message,
    MiraiClient,
    RateLimitError,
    split_sources,
)

CHAT_TEXT = "こんにちは。\n\n出典: [A](https://example.com/a) · [B](https://example.com/b)"
FURIGANA_TEXT = "引っ越しの手続き"


class _State:
    def __init__(self) -> None:
        self.requests: List[dict] = []
        self.chat_text = CHAT_TEXT
        self.chunks: Optional[List[bytes]] = None
        self.fail_remaining = 0
        self.fail_status = 503
        self.fail_body = "unavailable"
        self.furigana = {
            "results": [[["引", "ひ"], ["っ"], ["越", "こ"], ["しの"], ["手続", "てつづ"], ["き"]]]
        }

    def reset(self) -> None:
        self.requests.clear()
        self.chat_text = CHAT_TEXT
        self.chunks = None
        self.fail_remaining = 0
        self.fail_status = 503
        self.fail_body = "unavailable"


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    state: _State

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = None

        self.state.requests.append({"path": self.path, "payload": payload})

        if self.path == "/api/chat":
            if self.state.fail_remaining > 0:
                self.state.fail_remaining -= 1
                self._respond(self.state.fail_status, self.state.fail_body.encode("utf-8"))
                return
            if self.state.chunks is not None:
                self._respond_chunked(self.state.chunks)
            else:
                self._respond(200, self.state.chat_text.encode("utf-8"))
            return

        if self.path == "/api/furigana":
            body = json.dumps(self.state.furigana).encode("utf-8")
            self._respond(200, body, "application/json")
            return

        self._respond(404, b"not found")

    def _respond(self, status: int, body: bytes, content_type: str = "text/plain; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _respond_chunked(self, chunks: List[bytes]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        for chunk in chunks:
            self.wfile.write(chunk)
            self.wfile.flush()
        self.close_connection = True

    def log_message(self, format: str, *args) -> None:
        return


class ServerTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.state = _State()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.server.state = cls.state  # type: ignore[attr-defined]
        _Handler.state = cls.state
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = "http://127.0.0.1:%d" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self) -> None:
        self.state.reset()

    def client(self, **kwargs) -> MiraiClient:
        kwargs.setdefault("max_retries", 0)
        kwargs.setdefault("timeout", 10.0)
        return MiraiClient(self.base_url, **kwargs)


class ChatTests(ServerTestCase):
    def test_chat_builds_payload_and_parses_sources(self) -> None:
        result = self.client().chat("質問です")

        self.assertIsInstance(result, ChatResult)
        self.assertEqual(result.answer, "こんにちは。")
        self.assertEqual(len(result.sources), 2)
        self.assertEqual(result.sources[0].title, "A")
        self.assertEqual(result.sources[0].url, "https://example.com/a")
        self.assertEqual(str(result), "こんにちは。")
        self.assertTrue(result.text.endswith(")"))

        request = self.state.requests[-1]
        self.assertEqual(request["path"], "/api/chat")
        self.assertEqual(
            request["payload"],
            {
                "messages": [{"role": "user", "content": "質問です"}],
                "mode": "chat",
                "easyJapanese": False,
            },
        )

    def test_history_is_forwarded_and_trimmed(self) -> None:
        history = [Message("user", "u%d" % i) for i in range(25)]
        self.client().chat("new", history=history)

        payload = self.state.requests[-1]["payload"]
        self.assertEqual(len(payload["messages"]), 20)
        self.assertEqual(payload["messages"][-1], {"role": "user", "content": "new"})

    def test_support_mode_and_easy_japanese(self) -> None:
        self.client().chat("支援制度を探したい", mode="support", easy_japanese=True)

        payload = self.state.requests[-1]["payload"]
        self.assertEqual(payload["mode"], "support")
        self.assertTrue(payload["easyJapanese"])

    def test_stream_joins_to_full_text(self) -> None:
        text = "ストリームの回答です。\n\n出典: [A](https://example.com/a)"
        raw = text.encode("utf-8")
        self.state.chunks = [raw[i : i + 3] for i in range(0, len(raw), 3)]

        chunks = list(self.client().stream("質問"))
        self.assertEqual("".join(chunks), text)

    def test_chat_messages(self) -> None:
        messages = [Message("user", "a"), Message("assistant", "b"), Message("user", "c")]
        self.client().chat_messages(messages)

        payload = self.state.requests[-1]["payload"]
        self.assertEqual([m["content"] for m in payload["messages"]], ["a", "b", "c"])

    def test_furigana(self) -> None:
        tokens = self.client().furigana(FURIGANA_TEXT)

        self.assertEqual(len(tokens), 1)
        self.assertEqual("".join(t.text for t in tokens[0]), FURIGANA_TEXT)
        self.assertEqual(tokens[0][0].reading, "ひ")
        self.assertIsNone(tokens[0][1].reading)
        self.assertEqual(self.state.requests[-1]["payload"], {"texts": [FURIGANA_TEXT]})

    def test_conversation_keeps_history(self) -> None:
        conversation = self.client().conversation()
        conversation.send("1")
        conversation.send("2")

        second = self.state.requests[-1]["payload"]["messages"]
        self.assertEqual([m["content"] for m in second], ["1", CHAT_TEXT, "2"])
        self.assertEqual(len(conversation.history), 4)

        conversation.reset()
        self.assertEqual(len(conversation), 0)

    def test_conversation_stream_records_last_result(self) -> None:
        conversation = self.client().conversation()
        list(conversation.stream("1"))

        self.assertEqual(len(conversation), 2)
        self.assertIsNotNone(conversation.last_result)
        self.assertEqual(conversation.last_result.answer, "こんにちは。")  # type: ignore[union-attr]

    def test_http_error(self) -> None:
        self.state.fail_remaining = 1
        self.state.fail_status = 500
        with self.assertRaises(APIStatusError) as ctx:
            self.client().chat("質問")
        self.assertEqual(ctx.exception.status_code, 500)
        self.assertIn("unavailable", ctx.exception.body)

    def test_rate_limit_is_reported(self) -> None:
        self.state.fail_remaining = 1
        self.state.fail_status = 429
        with self.assertRaises(RateLimitError) as ctx:
            self.client().chat("質問")
        self.assertEqual(ctx.exception.status_code, 429)

    def test_retry_then_success(self) -> None:
        self.state.fail_remaining = 1
        self.state.fail_status = 503
        result = self.client(max_retries=2, retry_backoff=0).chat("質問")

        self.assertEqual(result.answer, "こんにちは。")
        self.assertEqual(len(self.state.requests), 2)

    def test_empty_message_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.client().chat("   ")

    def test_invalid_mode_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.client().chat("質問", mode="other")


class ModelTests(unittest.TestCase):
    def test_split_sources_without_sources(self) -> None:
        body, sources = split_sources("本文だけです。\n")
        self.assertEqual(body, "本文だけです。")
        self.assertEqual(sources, ())

    def test_split_sources_keeps_links_in_body(self) -> None:
        text = "本文 [リンク](https://example.com/x) です。"
        body, sources = split_sources(text)
        self.assertEqual(body, text)
        self.assertEqual(sources, ())

    def test_source_line_without_links_is_kept(self) -> None:
        text = "本文\n\n出典: なし"
        body, sources = split_sources(text)
        self.assertEqual(body, text)
        self.assertEqual(sources, ())


if __name__ == "__main__":
    unittest.main()
