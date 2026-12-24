"""Text tools: a templating engine, a table formatter, a diff and a markdown converter."""
from html import escape as html_escape
import string
import textwrap
import re
from collections import Counter, defaultdict, deque
from itertools import groupby, zip_longest, accumulate, pairwise
from contextlib import contextmanager


class Template:
    PATTERN = re.compile(r"{{\s*(.*?)\s*}}|{%\s*(.*?)\s*%}", re.S)

    def __init__(self, text):
        self.root = ("block", [])
        stack = [self.root]
        end = 0
        for m in self.PATTERN.finditer(text):
            if m.start() > end:
                stack[-1][1].append(("text", text[end:m.start()]))
            end = m.end()
            if m.group(1) is not None:
                stack[-1][1].append(("value", m.group(1).split("|")))
                continue
            word, _, rest = m.group(2).partition(" ")
            if word == "for":
                name, _, source = rest.partition(" in ")
                node = ("for", [], name.strip(), source.strip())
                stack[-1][1].append(node)
                stack.append(node)
            elif word == "if":
                node = ("if", [], rest.strip())
                stack[-1][1].append(node)
                stack.append(node)
            elif word.startswith("end"):
                stack.pop()
            else:
                raise SyntaxError(f"unknown tag {word}")
        stack[-1][1].append(("text", text[end:]))

    def render(self, **context):
        out = []
        self._render(self.root[1], context, out)
        return "".join(out)

    def _lookup(self, path, context):
        value = context
        for part in path.split("."):
            value = value[int(part)] if part.isdigit() else value[part]
        return value

    def _render(self, nodes, context, out):
        for node in nodes:
            kind = node[0]
            if kind == "text":
                out.append(node[1])
            elif kind == "value":
                path, *filters = node[1]
                value = self._lookup(path, context)
                for f in filters:
                    value = FILTERS[f](value)
                out.append(str(value))
            elif kind == "for":
                for i, item in enumerate(self._lookup(node[3], context)):
                    self._render(node[1], {**context, node[2]: item, "index": i}, out)
            elif kind == "if" and self._lookup(node[2], context):
                self._render(node[1], context, out)


FILTERS = {"upper": str.upper, "title": str.title, "len": len, "e": html_escape, "money": lambda v: f"{v:,.2f}"}


def table(rows, align="<"):
    widths = [max(map(len, column)) for column in zip_longest(*rows, fillvalue="")]
    rule = "+".join("-" * (w + 2) for w in widths)
    lines = [rule.join("++")]
    for i, row in enumerate(rows):
        cells = [f" {cell:{align}{width}} " for cell, width in zip_longest(row, widths, fillvalue="")]
        lines.append("|".join(cells).join("||"))
        if i == 0:
            lines.append(rule.join("++"))
    lines.append(rule.join("++"))
    return "\n".join(lines)


def diff(a, b):
    lengths = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in reversed(range(len(a))):
        for j in reversed(range(len(b))):
            lengths[i][j] = lengths[i + 1][j + 1] + 1 if a[i] == b[j] else max(lengths[i + 1][j], lengths[i][j + 1])
    i = j = 0
    while i < len(a) or j < len(b):
        if i < len(a) and j < len(b) and a[i] == b[j]:
            yield " ", a[i]
            i, j = i + 1, j + 1
        elif j == len(b) or i < len(a) and lengths[i + 1][j] >= lengths[i][j + 1]:
            yield "-", a[i]
            i += 1
        else:
            yield "+", b[j]
            j += 1


def markdown(source):
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
            items.clear()

    def inline(text):
        text = html_escape(text, quote=False)
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        text = re.sub(r"`(.+?)`", lambda m: f"<code>{m[1]}</code>", text)
        return re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', text)

    for block in source.strip().split("\n"):
        if m := re.fullmatch(r"(#{1,3}) (.*)", block):
            flush()
            level = len(m[1])
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
        elif block.startswith("- "):
            items.append(inline(block[2:]))
        elif block.strip():
            flush()
            out.append(f"<p>{inline(block)}</p>")
    flush()
    return "\n".join(out)


depth = 0


@contextmanager
def section(name):
    global depth
    print("  " * depth + f"[{name}]")
    depth += 1
    try:
        yield depth
    finally:
        depth -= 1
        print("  " * depth + f"[/{name}]")


def main():
    t = Template("Dear {{ user.name|title }},\n{% for item in cart %}{{ index }}. {{ item.what|upper|e }}: {{ item.price|money }}\n"
                 "{% endfor %}{% if vip %}Thanks! {{ cart|len }} items{% endif %}{% if nothing %}no{% endif %}.")
    print(t.render(user={"name": "ada lovelace"}, cart=[{"what": "tea & <milk>", "price": 1234.5}, {"what": "x", "price": 2}], vip=True, nothing=[]))
    print(table([["name", "qty"], ["apple", "3"], ["kiwi"], ["fig", "12", "extra"]]))
    print(table([["n"], ["100"]], align=">"))
    old, new = "one two three four five".split(), "one three 3.5 four six five".split()
    print([f"{sign}{word}" for sign, word in diff(old, new)])
    print(markdown("# Title & more\n- **bold** item\n- `code<1>`\n\nSee [docs](http://x.y/?a=1) now\n### End"))
    with section("outer") as d:
        with section("inner") as e:
            print("    depth", d, e)
    text = "the quick brown fox jumps over the lazy dog and the quick cat " * 3
    print(textwrap.fill(text.strip(), 40, initial_indent="* ", subsequent_indent="  "))
    print(textwrap.dedent("""\
        def f():
            return 1
        """), end="")
    words = Counter(text.split())
    print(words.most_common(3), sum(words.values()), words["nothing"])
    by_length = defaultdict(list)
    for w in sorted(set(words)):
        by_length[len(w)].append(w)
    print(dict(by_length))
    print({k: len(list(g)) for k, g in groupby(sorted("mississippi"))}, list(accumulate(range(1, 6), lambda a, b: a * b)))
    print([b - a for a, b in pairwise([1, 4, 9, 16])], string.ascii_lowercase[:5], string.punctuation[:4])
    last = deque(maxlen=3)
    last.extend(range(10)); last.rotate(1); print(last, last[0])
    print("%-10s|%5.1f|%03d|%x" % ("left", 3.14159, 7, 255), "{0:>8} {name!r:^9} {1:+d}".format("r", 5, name="n"))
    print(f"{'nested ' + f'{1 + 1}':*^20}", f"{1234567.891:,.1f}", f"{0.000123:e}", f"{255:#b}", f"{3.0:g}", f"{True:d}", f"{'x':>{3 + 2}}")


main()
