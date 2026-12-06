"""Internal helpers shared by the sync and async clients."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Iterable, List, Sequence, Union

from .exceptions import APIStatusError, RateLimitError, ResponseParseError
from .models import FuriganaToken, Message, parse_furigana

DEFAULT_BASE_URL = "https://mirai-gbot.vercel.app"
CHAT_PATH = "/api/chat"
FURIGANA_PATH = "/api/furigana"

MODES = ("chat", "support")

# The web client sends at most the last 20 messages.
MAX_HISTORY = 20

# Statuses worth retrying. 429 is included because the prototype may throttle
# bursts of requests.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})

MessageLike = Union[Message, Mapping[str, str], Sequence[str]]


def normalize_messages(messages: Iterable[MessageLike]) -> List[Message]:
    """Accept Message objects, mappings, or (role, content) pairs."""

    normalized: List[Message] = []
    for item in messages:
        if isinstance(item, Message):
            normalized.append(item)
        elif isinstance(item, Mapping):
            try:
                role = item["role"]
                content = item["content"]
            except KeyError as exc:
                raise TypeError("message mapping needs 'role' and 'content'") from exc
            normalized.append(Message(role=role, content=content))
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            normalized.append(Message(role=item[0], content=item[1]))
        else:
            raise TypeError(
                "history items must be Message, mapping, or (role, content), got %r"
                % (type(item).__name__,)
            )
    return normalized


def ensure_mode(mode: str) -> str:
    if mode not in MODES:
        raise ValueError("mode must be 'chat' or 'support', got %r" % (mode,))
    return mode


def build_chat_payload(
    message: str,
    history: Iterable[MessageLike] = (),
    mode: str = "chat",
    easy_japanese: bool = False,
) -> dict:
    if not isinstance(message, str):
        raise TypeError("message must be a str")
    text = message.strip()
    if not text:
        raise ValueError("message must not be empty")

    messages = normalize_messages(history)
    messages.append(Message.user(text))
    return build_messages_payload(messages, mode, easy_japanese)


def build_messages_payload(
    messages: Iterable[MessageLike],
    mode: str = "chat",
    easy_japanese: bool = False,
) -> dict:
    """Build a payload from a complete message list."""

    ensure_mode(mode)
    normalized = normalize_messages(messages)
    if not normalized:
        raise ValueError("messages must not be empty")
    normalized = normalized[-MAX_HISTORY:]

    return {
        "messages": [item.to_dict() for item in normalized],
        "mode": mode,
        "easyJapanese": bool(easy_japanese),
    }


def build_furigana_payload(texts: Union[str, Iterable[str]]) -> dict:
    if isinstance(texts, str):
        values = [texts]
    else:
        values = list(texts)

    if not values:
        raise ValueError("texts must not be empty")
    for value in values:
        if not isinstance(value, str):
            raise TypeError("every text must be a str, got %s" % type(value).__name__)
        if not value.strip():
            raise ValueError("texts must not contain empty strings")

    return {"texts": values}


def parse_json_body(raw: bytes) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResponseParseError("response is not valid JSON", raw.decode("utf-8", "replace")) from exc
    if not isinstance(data, dict):
        raise ResponseParseError("expected a JSON object", raw.decode("utf-8", "replace"))
    return data


def parse_furigana_body(raw: bytes) -> List[List[FuriganaToken]]:
    data = parse_json_body(raw)
    try:
        return parse_furigana(data)
    except ValueError as exc:
        raise ResponseParseError(str(exc), raw.decode("utf-8", "replace")) from exc


def status_error(status_code: int, body: str) -> APIStatusError:
    message = "mirai-gbot API returned HTTP %d" % status_code
    if status_code == 429:
        return RateLimitError(message, status_code, body)
    return APIStatusError(message, status_code, body)


def estimate_retry_delay(attempt: int, backoff: float, retry_after: str = "") -> float:
    """Return a delay in seconds for the given retry attempt."""

    try:
        if retry_after:
            return min(max(float(retry_after), 0.0), 10.0)
    except ValueError:
        pass
    return backoff * (2**attempt)
