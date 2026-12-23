import re


def shout(m: re.Match) -> str:
    return m.group(0).upper()


text = "the quick brown fox jumps over the lazy dog"
print(re.sub(r"\b\w{5}\b", shout, text))
print(re.sub(r"(\w+) (\w+)", r"\2 \1", text))
print(re.sub(r"(?P<v>[aeiou])", r"<\g<v>>", text, count=4))
print(re.subn(r"o", "0", text))
print(re.subn(r"z{3}", "0", text))
table = {"cat": "dog", "dog": "cat"}
print(re.sub("|".join(table), lambda m: table[m.group()], "cat chases dog"))
pat = re.compile(r"\d+")
print(pat.sub(lambda m: str(int(m.group()) * 2), "a1 b22 c333"))
print(pat.subn("#", "a1 b22 c333", 2))
print(re.sub(r"x*", "-", "abxd"), re.sub(r"", ".", "abc"))
print(re.sub(r"(a)?b", r"[\1]", "abb"), re.sub(r"\s+", r"\n\t\\", "a  b"))
print(re.escape("a.b*c?d (e) [f] {g} h|i^j$k\\l-m#n o&p~q"))
print(re.fullmatch(re.escape("1+1=2?"), "1+1=2?") is not None)
