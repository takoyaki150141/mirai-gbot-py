from mirai_gbot import MiraiClient

client = MiraiClient()
texts = ["引っ越しの手続き", "児童手当"]

for original, tokens in zip(texts, client.furigana(texts)):
    print("原文:", original)
    print("分割:", [(token.text, token.reading) for token in tokens])
    print()
