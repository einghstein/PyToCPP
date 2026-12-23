import json
import re

data = json.loads('{"id": "user-42", "tags": ["a1", "b22"], "n": 5}')
m = re.match(r"(\w+)-(\d+)", data["id"])
print(m.group(1), int(m.group(2)) + data["n"])
print([re.sub(r"\d", "#", t) for t in data["tags"]])
rules = [("num", r"\d+"), ("word", r"[a-z]+", re.I), ("space", r"\s+")]
for rule in rules:
    name, pat = rule[0], rule[1]
    print(name, re.findall(pat, "abc 12 De"))
def check(value, pattern):
    if value is None:
        return "none"
    return bool(re.search(pattern, str(value)))
print(check(None, "a"), check(12, "2"), check("xyz", "a"), check("xyz", re.compile("y")))
handlers = {r"^add (\d+) (\d+)$": lambda a, b: a + b, r"^neg (\d+)$": lambda a: -a}
for cmd in ["add 2 3", "neg 7", "what"]:
    for pat, fn in handlers.items():
        hit = re.match(pat, cmd)
        if hit:
            print(cmd, "=", fn(*map(int, hit.groups())))
            break
    else:
        print("unknown", cmd)
for bad in [5, None]:
    for call in (lambda: re.match(bad, "x"), lambda: re.findall("x", bad)):
        try:
            print(call())
        except TypeError as e:
            print("TypeError", e)
