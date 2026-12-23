def describe(text: str) -> str:
    return f"{text} len={len(text)} rev={text[::-1]} up={text.upper()}"


words: list[str] = ["naïve", "Straße", "ñandú", "Ωmega", "Привет", "日本", "a🎉b"]
for w in words:
    print(describe(w))
    print([c for c in w], w[0], w[-1], w[1:3])

text = "héllo wörld"
print(text.find("w"), text.index("ö"), text.count("l"), text.replace("ö", "oe"))
print(text.title(), text.center(15, "·"), text.split("ö"))
print(sorted("zéaè"), max("aé"), "é" > "z")
total = 0
for ch in text:
    total += ord(ch)
print(total)
print("ABC".lower() == "abc", "É".lower(), "ß".upper())
print(text.encode("utf-8"), len(text.encode("utf-8")))
print(b"caf\xc3\xa9".decode("utf-8"))
