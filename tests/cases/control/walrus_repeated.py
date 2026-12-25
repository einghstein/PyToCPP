import re


def kind(text):
    if m := re.match(r"\d+", text):
        return "number " + m[0]
    if m := re.match(r"\w+", text):
        return "word " + m[0]
    for c in text:
        if m := re.match(r"\s", c):
            return "space"
    while m := re.match(r"-", text):
        text = text[1:]
    if text and (m := text[0]) == "!":
        return m + m
    return "other"


def twice(items):
    out = []
    if (n := len(items)) > 2:
        out.append(n)
    if (n := sum(items)) > 5:
        out.append(-n)
    return out


print([kind(t) for t in ("12", "ab", " ", "--!", "?", "")], twice([1, 2, 3]), twice([9]), twice([]))
