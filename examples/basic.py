from mirai_gbot import MiraiClient

client = MiraiClient()
result = client.chat("引っ越しのときに必要な手続きは？")

print(result.answer)
print()
for source in result.sources:
    print("- %s" % source.title)
    print("  %s" % source.url)
