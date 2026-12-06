"""Synchronous client for the mirai-gbot chat API."""

from __future__ import annotations

import codecs
import http.client
import json
import time
import urllib.error
import urllib.request
from typing import Iterable, Iterator, List, Optional, Union

from ._core import (
    CHAT_PATH,
    DEFAULT_BASE_URL,
    FURIGANA_PATH,
    MessageLike,
    RETRY_STATUSES,
    build_chat_payload,
    build_furigana_payload,
    build_messages_payload,
    estimate_retry_delay,
    parse_furigana_body,
    status_error,
)
from ._version import __version__
from .exceptions import APIConnectionError, ResponseParseError
from .models import ChatResult, FuriganaToken

DEFAULT_USER_AGENT = "mirai-gbot-py/%s" % __version__
_CHUNK_SIZE = 1024

TextInput = Union[str, Iterable[str]]


class MiraiClient:
    """A small synchronous client for mirai-gbot.

    Args:
        base_url: Base URL of the web app. Change this if you point the
            client at a mirror or a local deployment.
        timeout: Timeout in seconds for opening a connection and for each
            read. ``None`` disables the timeout.
        max_retries: Number of retries for connection errors and retryable
            HTTP statuses (429, 5xx). ``0`` disables retries.
        retry_backoff: Base delay in seconds for exponential backoff.
        user_agent: Value of the ``User-Agent`` header.

    The client is safe to reuse across requests, but it is not guaranteed to
    be thread-safe.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        timeout: Optional[float] = 60.0,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        if max_retries < 0:
            raise ValueError("max_retries must be 0 or greater")
        if retry_backoff < 0:
            raise ValueError("retry_backoff must be 0 or greater")

        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = int(max_retries)
        self.retry_backoff = float(retry_backoff)
        self.user_agent = user_agent

    def __enter__(self) -> "MiraiClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def chat(
        self,
        message: str,
        *,
        history: Iterable[MessageLike] = (),
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> ChatResult:
        """Send one message and wait for the complete reply.

        Args:
            message: Text to send. Leading and trailing whitespace is removed.
            history: Earlier messages. Accepts :class:`Message`, mappings with
                ``role`` and ``content``, or ``(role, content)`` pairs. Only
                the last 20 messages are sent.
            mode: ``"chat"`` for normal consultation or ``"support"`` for the
                guided benefit search.
            easy_japanese: Ask for simpler Japanese.

        Returns:
            A :class:`ChatResult` with the full text, the answer without the
            trailing source line, and parsed sources.
        """

        payload = build_chat_payload(message, history, mode, easy_japanese)
        raw = self._request_bytes(CHAT_PATH, payload)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResponseParseError("reply is not valid UTF-8") from exc
        return ChatResult.from_text(text)

    def stream(
        self,
        message: str,
        *,
        history: Iterable[MessageLike] = (),
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> Iterator[str]:
        """Send one message and yield the reply as text chunks.

        The chunks are decoded incrementally, so a multi-byte character is
        never split. Joining every chunk gives the same text as
        :meth:`chat`'s ``ChatResult.text``.
        """

        payload = build_chat_payload(message, history, mode, easy_japanese)
        response = self._send(CHAT_PATH, payload)
        try:
            for chunk in _iter_text(response):
                yield chunk
        finally:
            _close_quietly(response)

    def chat_messages(
        self,
        messages: Iterable[MessageLike],
        *,
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> ChatResult:
        """Low-level variant of :meth:`chat` that sends a full message list."""

        payload = build_messages_payload(messages, mode, easy_japanese)
        raw = self._request_bytes(CHAT_PATH, payload)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResponseParseError("reply is not valid UTF-8") from exc
        return ChatResult.from_text(text)

    def furigana(self, texts: TextInput) -> List[List[FuriganaToken]]:
        """Fetch readings for the given texts.

        Returns one token list per input text. Tokens without a reading have
        ``reading=None``.
        """

        payload = build_furigana_payload(texts)
        raw = self._request_bytes(FURIGANA_PATH, payload)
        return parse_furigana_body(raw)

    def conversation(
        self,
        *,
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> "Conversation":
        """Create a conversation that keeps its own history."""

        from .conversation import Conversation

        return Conversation(self, mode=mode, easy_japanese=easy_japanese)

    # -- transport -------------------------------------------------------

    def _send(self, path: str, payload: dict):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        url = self.base_url + path
        attempt = 0

        while True:
            request = urllib.request.Request(
                url,
                data=data,
                method="POST",
                headers={
                    "Content-Type": "application/json; charset=utf-8",
                    "Accept": "text/plain, application/json",
                    "User-Agent": self.user_agent,
                },
            )
            try:
                return urllib.request.urlopen(request, timeout=self.timeout)
            except urllib.error.HTTPError as exc:
                body = _read_http_error(exc)
                if exc.code in RETRY_STATUSES and attempt < self.max_retries:
                    time.sleep(
                        estimate_retry_delay(
                            attempt,
                            self.retry_backoff,
                            _retry_after(exc),
                        )
                    )
                    attempt += 1
                    continue
                raise status_error(exc.code, body) from exc
            except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
                if attempt < self.max_retries:
                    time.sleep(estimate_retry_delay(attempt, self.retry_backoff))
                    attempt += 1
                    continue
                raise APIConnectionError(
                    "could not reach %s: %s" % (url, exc)
                ) from exc

    def _request_bytes(self, path: str, payload: dict) -> bytes:
        response = self._send(path, payload)
        try:
            return response.read()
        except (OSError, http.client.HTTPException) as exc:
            raise APIConnectionError(
                "connection dropped while reading the response"
            ) from exc
        finally:
            _close_quietly(response)


def _iter_text(response) -> Iterator[str]:
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        while True:
            chunk = response.read(_CHUNK_SIZE)
            if not chunk:
                break
            text = decoder.decode(chunk)
            if text:
                yield text
        tail = decoder.decode(b"", final=True)
        if tail:
            yield tail
    except (OSError, http.client.HTTPException) as exc:
        raise APIConnectionError(
            "connection dropped while streaming the response"
        ) from exc


def _read_http_error(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", "replace")
    except Exception:
        return ""
    finally:
        try:
            exc.close()
        except Exception:
            pass


def _retry_after(exc: urllib.error.HTTPError) -> str:
    headers = getattr(exc, "headers", None)
    if not headers:
        return ""
    return headers.get("Retry-After", "") or ""


def _close_quietly(response) -> None:
    try:
        response.close()
    except Exception:
        pass
