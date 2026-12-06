"""Asynchronous client for the mirai-gbot chat API."""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Iterable, List, Optional, Union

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

try:  # pragma: no cover - exercised only when httpx is missing
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

DEFAULT_USER_AGENT = "mirai-gbot-py/%s" % __version__
TextInput = Union[str, Iterable[str]]


class AsyncMiraiClient:
    """Asynchronous client built on httpx.

    Install the optional dependency with ``pip install "mirai-gbot[async]"``.

    The arguments mirror :class:`mirai_gbot.MiraiClient`. When you pass an
    existing ``httpx.AsyncClient`` through ``http_client``, this object does
    not close it, and the ``timeout`` argument is ignored because the supplied
    client owns its timeout settings.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        timeout: Optional[float] = 60.0,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        user_agent: str = DEFAULT_USER_AGENT,
        http_client: Optional[Any] = None,
    ) -> None:
        if httpx is None:
            raise ImportError(
                "AsyncMiraiClient requires httpx. "
                'Install it with: pip install "mirai-gbot[async]"'
            )
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        if max_retries < 0:
            raise ValueError("max_retries must be 0 or greater")
        if retry_backoff < 0:
            raise ValueError("retry_backoff must be 0 or greater")

        self.base_url = base_url.rstrip("/")
        self.max_retries = int(max_retries)
        self.retry_backoff = float(retry_backoff)
        self.user_agent = user_agent

        if http_client is None:
            self._http = httpx.AsyncClient(timeout=timeout)
            self._owns_http = True
        else:
            self._http = http_client
            self._owns_http = False

    async def __aenter__(self) -> "AsyncMiraiClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the underlying HTTP client if this object created it."""

        if self._owns_http:
            await self._http.aclose()

    async def chat(
        self,
        message: str,
        *,
        history: Iterable[MessageLike] = (),
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> ChatResult:
        """Send one message and wait for the complete reply."""

        payload = build_chat_payload(message, history, mode, easy_japanese)
        raw = await self._request_bytes(CHAT_PATH, payload)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResponseParseError("reply is not valid UTF-8") from exc
        return ChatResult.from_text(text)

    async def stream(
        self,
        message: str,
        *,
        history: Iterable[MessageLike] = (),
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> AsyncIterator[str]:
        """Send one message and yield the reply as text chunks."""

        payload = build_chat_payload(message, history, mode, easy_japanese)
        response = await self._open_stream(CHAT_PATH, payload)
        try:
            async for chunk in response.aiter_text():
                yield chunk
        finally:
            await response.aclose()

    async def chat_messages(
        self,
        messages: Iterable[MessageLike],
        *,
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> ChatResult:
        """Low-level variant of :meth:`chat` that sends a full message list."""

        payload = build_messages_payload(messages, mode, easy_japanese)
        raw = await self._request_bytes(CHAT_PATH, payload)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ResponseParseError("reply is not valid UTF-8") from exc
        return ChatResult.from_text(text)

    async def furigana(self, texts: TextInput) -> List[List[FuriganaToken]]:
        """Fetch readings for the given texts."""

        payload = build_furigana_payload(texts)
        raw = await self._request_bytes(FURIGANA_PATH, payload)
        return parse_furigana_body(raw)

    def conversation(
        self,
        *,
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> "AsyncConversation":
        """Create a conversation that keeps its own history."""

        from .conversation import AsyncConversation

        return AsyncConversation(self, mode=mode, easy_japanese=easy_japanese)

    # -- transport -------------------------------------------------------

    def _headers(self) -> dict:
        return {
            "Accept": "text/plain, application/json",
            "User-Agent": self.user_agent,
        }

    async def _request_bytes(self, path: str, payload: dict) -> bytes:
        url = self.base_url + path
        attempt = 0

        while True:
            try:
                response = await self._http.post(
                    url,
                    json=payload,
                    headers=self._headers(),
                )
            except httpx.RequestError as exc:
                if attempt < self.max_retries:
                    await asyncio.sleep(
                        estimate_retry_delay(attempt, self.retry_backoff)
                    )
                    attempt += 1
                    continue
                raise APIConnectionError(
                    "could not reach %s: %s" % (url, exc)
                ) from exc

            if response.status_code < 400:
                return response.content

            body = response.text
            if response.status_code in RETRY_STATUSES and attempt < self.max_retries:
                await asyncio.sleep(
                    estimate_retry_delay(
                        attempt,
                        self.retry_backoff,
                        response.headers.get("Retry-After", ""),
                    )
                )
                attempt += 1
                continue
            raise status_error(response.status_code, body)

    async def _open_stream(self, path: str, payload: dict):
        url = self.base_url + path
        attempt = 0

        while True:
            request = self._http.build_request(
                "POST",
                url,
                json=payload,
                headers=self._headers(),
            )
            try:
                response = await self._http.send(request, stream=True)
            except httpx.RequestError as exc:
                if attempt < self.max_retries:
                    await asyncio.sleep(
                        estimate_retry_delay(attempt, self.retry_backoff)
                    )
                    attempt += 1
                    continue
                raise APIConnectionError(
                    "could not reach %s: %s" % (url, exc)
                ) from exc

            if response.status_code < 400:
                return response

            raw = await response.aread()
            await response.aclose()
            body = raw.decode("utf-8", "replace")
            if response.status_code in RETRY_STATUSES and attempt < self.max_retries:
                await asyncio.sleep(
                    estimate_retry_delay(
                        attempt,
                        self.retry_backoff,
                        response.headers.get("Retry-After", ""),
                    )
                )
                attempt += 1
                continue
            raise status_error(response.status_code, body)


from .conversation import AsyncConversation  # noqa: E402  (public re-export)

__all__ = ["AsyncMiraiClient", "AsyncConversation"]
