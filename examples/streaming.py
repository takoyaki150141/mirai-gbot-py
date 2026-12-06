from mirai_gbot import MiraiClient

client = MiraiClient()

for chunk in client.stream("児童手当はどうやって申請する？"):
    print(chunk, end="", flush=True)
print()
