"""Conversation helpers that keep message history."""

from __future__ import annotations

from typing import TYPE_CHECKING, AsyncIterator, Iterator, List, Optional, Tuple

from ._core import ensure_mode
from .models import ChatResult, Message

if TYPE_CHECKING:  # pragma: no cover
    from .async_client import AsyncMiraiClient
    from .client import MiraiClient


class _ConversationBase:
    def __init__(self, mode: str = "chat", easy_japanese: bool = False) -> None:
        ensure_mode(mode)
        self.mode = mode
        self.easy_japanese = bool(easy_japanese)
        self.messages: List[Message] = []
        self.last_result: Optional[ChatResult] = None

    @property
    def history(self) -> Tuple[Message, ...]:
        """A read-only snapshot of the messages sent so far."""

        return tuple(self.messages)

    def reset(self) -> None:
        """Forget the conversation history."""

        self.messages.clear()
        self.last_result = None

    def _flag(self, easy_japanese: Optional[bool]) -> bool:
        return self.easy_japanese if easy_japanese is None else bool(easy_japanese)

    def _append(self, message: str, assistant_text: str) -> None:
        self.messages.append(Message.user(message.strip()))
        self.messages.append(Message.assistant(assistant_text))

    def __len__(self) -> int:
        return len(self.messages)


class Conversation(_ConversationBase):
    """A conversation with its own history, backed by :class:`MiraiClient`."""

    def __init__(
        self,
        client: "MiraiClient",
        *,
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> None:
        super().__init__(mode=mode, easy_japanese=easy_japanese)
        self._client = client

    def send(
        self,
        message: str,
        *,
        easy_japanese: Optional[bool] = None,
    ) -> ChatResult:
        """Send a message and record the exchange."""

        result = self._client.chat(
            message,
            history=self.messages,
            mode=self.mode,
            easy_japanese=self._flag(easy_japanese),
        )
        self._append(message, result.text)
        self.last_result = result
        return result

    def stream(
        self,
        message: str,
        *,
        easy_japanese: Optional[bool] = None,
    ) -> Iterator[str]:
        """Stream a reply and record the exchange once it completes.

        The exchange is recorded only when the iterator is consumed to the
        end. Breaking out of the loop leaves the history unchanged.
        """

        parts: List[str] = []
        for chunk in self._client.stream(
            message,
            history=self.messages,
            mode=self.mode,
            easy_japanese=self._flag(easy_japanese),
        ):
            parts.append(chunk)
            yield chunk

        full = "".join(parts)
        self._append(message, full)
        self.last_result = ChatResult.from_text(full)


class AsyncConversation(_ConversationBase):
    """A conversation backed by :class:`AsyncMiraiClient`."""

    def __init__(
        self,
        client: "AsyncMiraiClient",
        *,
        mode: str = "chat",
        easy_japanese: bool = False,
    ) -> None:
        super().__init__(mode=mode, easy_japanese=easy_japanese)
        self._client = client

    async def send(
        self,
        message: str,
        *,
        easy_japanese: Optional[bool] = None,
    ) -> ChatResult:
        """Send a message and record the exchange."""

        result = await self._client.chat(
            message,
            history=self.messages,
            mode=self.mode,
            easy_japanese=self._flag(easy_japanese),
        )
        self._append(message, result.text)
        self.last_result = result
        return result

    async def stream(
        self,
        message: str,
        *,
        easy_japanese: Optional[bool] = None,
    ) -> AsyncIterator[str]:
        """Stream a reply and record the exchange once it completes."""

        parts: List[str] = []
        async for chunk in self._client.stream(
            message,
            history=self.messages,
            mode=self.mode,
            easy_japanese=self._flag(easy_japanese),
        ):
            parts.append(chunk)
            yield chunk

        full = "".join(parts)
        self._append(message, full)
        self.last_result = ChatResult.from_text(full)


__all__ = ["Conversation", "AsyncConversation"]
