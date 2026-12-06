from mirai_gbot import MiraiClient

client = MiraiClient()
conversation = client.conversation()

first = conversation.send("引っ越しのときに必要な手続きは？")
print("1回目:", first.answer)

second = conversation.send("その中で、引っ越したあとに必要なものは？")
print("2回目:", second.answer)

print("履歴の件数:", len(conversation.history))
