"""tomllib: documents, errors and dates."""
import io
import tomllib

DOC = '''
title = "TOML \\"x\\" \\u00e9"   # comment
'quoted key' = 'C:\\path'
a.b.c = 1
numbers = [1, -2, 0xFF, 0o17, 0b101, 1_000_000, 3.5, -1e3, 6.02_2e23, inf, -inf, nan]
mixed = [ [1, 2], ["a", { x = 1, y.z = [true, false] }], # inside
  ]
[owner]
born = 1979-05-27T07:32:00-08:00
utc = 1979-05-27T07:32:00.123456789Z
local = 1979-05-27 07:32:00
day = 1979-05-27
at = 07:32:00.5
[owner.more]
text = """
one\\
    two "quoted" ""\\t"""
raw = \'\'\'
line\\n'
\'\'\'
[[row]]
n = 1
[[row]]
n = 2
[row.sub]
k = "v"
[[row.part]]
'''


def show(value, depth=0):
    pad = "  " * depth
    if isinstance(value, dict):
        for k, v in value.items():
            print(f"{pad}{k!r}:")
            show(v, depth + 1)
    else:
        print(f"{pad}{type(value).__name__} {value!r}")


data = tomllib.loads(DOC)
show(data)
print(data["a"]["b"]["c"] + 1, data["owner"]["born"] < data["owner"]["utc"], len(data["row"]))
print(tomllib.load(io.BytesIO(b"x = 1\r\ny = '\xc3\xa9'\r\n")))
print(tomllib.loads("x = 1.50", parse_float=lambda s: "f" + s))

for bad in ["x", "x =", "x = 1 y = 2", "= 1", "x = [1, 2", "x = {a = 1", "x = 'a", 'x = "a\\q"', "[a]\n[a]", "x = 1\nx = 2",
            "x = 1\n[x]", "x = {}\n[x.y]", "x = [1]\n[[x]]", "[a.b]\n[a]\nb.c = 1", "x = 2024-02-30", "x = 1979-05-27T25:00:00",
            "x = \"\\ud800\"", "x = 'a\x01'", "\n\n  ?", "[a", "[[a]", "x = {a = 1, a = 2}", "x = {a.b = 1, a = 2}", "x = 01",
            '"""k""" = 1', "x = tru", "x = \"\"\"a", "# a\x7f"]:
    try:
        print(tomllib.loads(bad))
    except tomllib.TOMLDecodeError as e:
        print(f"{bad!r}: {e}")
try:
    tomllib.load(io.StringIO("x = 1"))
except TypeError as e:
    print(e)
