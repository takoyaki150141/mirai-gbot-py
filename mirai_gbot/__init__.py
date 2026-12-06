"""Unofficial Python client for mirai-gbot.

mirai-gbot is a prototype Japanese administrative consultation chatbot. This
library is not affiliated with its operators.
"""

from ._core import DEFAULT_BASE_URL
from ._version import __version__
from .async_client import AsyncMiraiClient
from .client import MiraiClient
from .conversation import AsyncConversation, Conversation
from .exceptions import (
    APIConnectionError,
    APIStatusError,
    MiraiError,
    RateLimitError,
    ResponseParseError,
)
from .models import (
    ChatResult,
    FuriganaToken,
    Message,
    Source,
    split_sources,
)

__all__ = [
    "APIConnectionError",
    "APIStatusError",
    "AsyncConversation",
    "AsyncMiraiClient",
    "ChatResult",
    "Conversation",
    "DEFAULT_BASE_URL",
    "FuriganaToken",
    "Message",
    "MiraiClient",
    "MiraiError",
    "RateLimitError",
    "ResponseParseError",
    "Source",
    "__version__",
    "split_sources",
]
