"""Command-line interface for mirai-gbot."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from ._core import DEFAULT_BASE_URL, MODES
from ._version import __version__
from .client import MiraiClient
from .conversation import Conversation
from .exceptions import MiraiError
from .models import ChatResult


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mirai-gbot",
        description="Ask mirai-gbot, a Japanese administrative consultation chatbot.",
    )
    parser.add_argument(
        "question",
        nargs="*",
        help="question to ask. If omitted, an interactive session starts.",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="chat",
        help="chat for normal consultation, support for the benefit search (default: chat)",
    )
    parser.add_argument(
        "--easy-japanese",
        "--easy",
        action="store_true",
        help="ask for simpler Japanese",
    )
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="wait for the whole reply instead of streaming it",
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help="base URL of the mirai-gbot deployment",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="request timeout in seconds (default: 60)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=2,
        help="retries for connection errors and 429/5xx responses (default: 2)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="mirai-gbot-py %s" % __version__,
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    client = MiraiClient(
        base_url=args.base_url,
        timeout=args.timeout,
        max_retries=args.max_retries,
    )

    try:
        if args.question:
            return _ask_once(client, " ".join(args.question), args)
        if not sys.stdin.isatty():
            question = sys.stdin.read().strip()
            if not question:
                print("error: no question was given", file=sys.stderr)
                return 2
            return _ask_once(client, question, args)
        return _repl(client, args)
    except MiraiError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130


def _ask_once(client: MiraiClient, question: str, args: argparse.Namespace) -> int:
    if args.no_stream:
        result = client.chat(
            question,
            mode=args.mode,
            easy_japanese=args.easy_japanese,
        )
        _print_answer(result)
        return 0

    conversation = client.conversation(
        mode=args.mode,
        easy_japanese=args.easy_japanese,
    )
    for chunk in conversation.stream(question):
        print(chunk, end="", flush=True)
    print()
    result = conversation.last_result
    if result is not None:
        _print_sources(result)
    return 0


def _repl(client: MiraiClient, args: argparse.Namespace) -> int:
    conversation = Conversation(
        client,
        mode=args.mode,
        easy_japanese=args.easy_japanese,
    )
    print("mirai-gbot との対話を始めます。/help でコマンドを表示します。")

    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            print()
            return 0

        if not line:
            continue
        if line in ("/quit", "/exit"):
            return 0
        if line == "/help":
            print(
                "/reset  会話履歴を消す\n"
                "/mode chat|support  モードを変える\n"
                "/easy on|off  やさしい日本語を切り替える\n"
                "/quit  終了する"
            )
            continue
        if line == "/reset":
            conversation.reset()
            print("会話履歴を消しました。")
            continue
        if line.startswith("/mode"):
            parts = line.split()
            if len(parts) == 2 and parts[1] in MODES:
                conversation.mode = parts[1]
                print("モードを %s にしました。" % parts[1])
            else:
                print("使い方: /mode chat|support")
            continue
        if line.startswith("/easy"):
            parts = line.split()
            if len(parts) == 2 and parts[1] in ("on", "off"):
                conversation.easy_japanese = parts[1] == "on"
                print("やさしい日本語を %s にしました。" % parts[1])
            else:
                print("使い方: /easy on|off")
            continue
        if line.startswith("/"):
            print("不明なコマンドです。/help を確認してください。")
            continue

        try:
            if args.no_stream:
                result = conversation.send(line)
                _print_answer(result)
            else:
                for chunk in conversation.stream(line):
                    print(chunk, end="", flush=True)
                print()
                if conversation.last_result is not None:
                    _print_sources(conversation.last_result)
        except MiraiError as exc:
            print("error: %s" % exc, file=sys.stderr)


def _print_answer(result: ChatResult) -> None:
    print(result.answer)
    _print_sources(result)


def _print_sources(result: ChatResult) -> None:
    if not result.sources:
        return
    print()
    print("出典:")
    for source in result.sources:
        print("  - %s" % source.title)
        print("    %s" % source.url)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
