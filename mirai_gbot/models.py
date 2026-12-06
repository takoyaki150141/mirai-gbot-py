"""Data models used by the mirai-gbot client."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

_ROLES = ("user", "assistant", "system")

# A source line starts with 出典 (or the full-width colon variant).
_SOURCE_LINE_RE = re.compile(r"^\s*出典\s*[:：]")

# Matches Markdown links whose URL is http(s). Parentheses inside the URL are
# allowed when they are balanced, which is what the web client does as well.
_LINK_RE = re.compile(
    r"\[([^\]\n]+)\]\(((?:https?://)[^\s()]+(?:\([^\s()]*\)[^\s()]*)*)\)"
)


@dataclass(frozen=True)
class Message:
    """A single message in a conversation.

    ``role`` is normally ``"user"`` or ``"assistant"``. ``"system"`` is
    accepted for completeness, but the public endpoint is not documented to
    handle it specially.
    """

    role: str
    content: str

    def __post_init__(self) -> None:
        if self.role not in _ROLES:
            raise ValueError(
                "role must be one of %s, got %r" % (", ".join(_ROLES), self.role)
            )
        if not isinstance(self.content, str):
            raise TypeError("content must be a str, got %s" % type(self.content).__name__)

    def to_dict(self) -> dict:
        return {"role": self.role, "content": self.content}

    @classmethod
    def user(cls, content: str) -> "Message":
        return cls("user", content)

    @classmethod
    def assistant(cls, content: str) -> "Message":
        return cls("assistant", content)


@dataclass(frozen=True)
class Source:
    """A reference listed in the trailing 出典 line of a reply."""

    title: str
    url: str


@dataclass(frozen=True)
class ChatResult:
    """The result of a non-streaming chat request.

    Attributes:
        text: The full reply exactly as returned by the server.
        answer: ``text`` without the trailing 出典 line.
        sources: Links parsed from the 出典 line, in the order they appear.
    """

    text: str
    answer: str
    sources: Tuple[Source, ...] = ()

    @classmethod
    def from_text(cls, text: str) -> "ChatResult":
        answer, sources = split_sources(text)
        return cls(text=text, answer=answer, sources=sources)

    def __str__(self) -> str:
        return self.answer


@dataclass(frozen=True)
class FuriganaToken:
    """One segment of text together with its reading, when known."""

    text: str
    reading: Optional[str] = None


def split_sources(text: str) -> Tuple[str, Tuple[Source, ...]]:
    """Split a reply into its body and the trailing 出典 links.

    If the reply has no parseable 出典 line, the whole text is returned as the
    body and the source tuple is empty.
    """

    lines = text.splitlines()
    end = len(lines)
    while end > 0 and not lines[end - 1].strip():
        end -= 1

    start = end
    while start > 0 and _SOURCE_LINE_RE.match(lines[start - 1]):
        start -= 1

    if start == end:
        return text.rstrip(), ()

    source_text = "\n".join(lines[start:end])
    sources = tuple(
        Source(title=match.group(1), url=match.group(2))
        for match in _LINK_RE.finditer(source_text)
    )
    if not sources:
        return text.rstrip(), ()

    body = "\n".join(lines[:start]).rstrip()
    return body, sources


def parse_furigana(data: dict) -> List[List[FuriganaToken]]:
    """Convert the ``/api/furigana`` response into typed token lists."""

    results = data.get("results")
    if not isinstance(results, list):
        raise ValueError("unexpected furigana response: missing 'results' list")

    parsed: List[List[FuriganaToken]] = []
    for entry in results:
        tokens: List[FuriganaToken] = []
        if isinstance(entry, list):
            for pair in entry:
                if not isinstance(pair, (list, tuple)) or not pair:
                    continue
                base = pair[0]
                reading = pair[1] if len(pair) > 1 else None
                if isinstance(base, str):
                    tokens.append(
                        FuriganaToken(text=base, reading=reading if isinstance(reading, str) else None)
                    )
        parsed.append(tokens)
    return parsed
