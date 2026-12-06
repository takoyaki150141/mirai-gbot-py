from mirai_gbot import MiraiClient

client = MiraiClient()

result = client.chat(
    "使える支援制度を探したいです。",
    mode="support",
    easy_japanese=True,
)
print(result.answer)
