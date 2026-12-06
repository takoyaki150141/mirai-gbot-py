import asyncio

from mirai_gbot import AsyncMiraiClient


async def main() -> None:
    async with AsyncMiraiClient() as client:
        print("ストリーミング:")
        async for chunk in client.stream("確定申告が必要なのはどんな人？"):
            print(chunk, end="", flush=True)
        print()

        result = await client.chat("マイナンバーカードの更新方法")
        print("完了後にまとめて受け取る:")
        print(result.answer)


if __name__ == "__main__":
    asyncio.run(main())
