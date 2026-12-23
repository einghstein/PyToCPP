samples = [
    "plain",
    "it's",
    'say "hi"',
    "both ' and \"",
    "tab\there",
    "new\nline",
    "back\\slash",
    "null\0byte",
    "bell\x07",
    "del\x7f",
    "café",
    "日本語",
    "emoji 🎉",
    "\u200b zero width",
    "\r\n",
    "",
]
for s in samples:
    print(repr(s), len(s))
print(samples[:4])
print({"it's": 'a"b'})
print(ascii("café 🎉"))
raw = r"C:\new\table"
print(raw, len(raw))
multi = """first
  second
third"""
print(multi)
joined = ("implicit "
          "concatenation "
          'works')
print(joined)
print("a\
b")
print("\x41\u0042\N{LATIN SMALL LETTER C}\101")
