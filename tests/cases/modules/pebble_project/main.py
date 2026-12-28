# stdin: let x = 5\nx * 2\nfn f(a) {\n return a + x\n}\nf(1)\ny\n[x, "q"]\n\n
# The example language: its parts used alone, and its command line.
import contextlib
import io
import os
import tempfile
from pathlib import Path

from pebble import nodes as n
from pebble.cli import main as pebble
from pebble.code import disassemble
from pebble.formatter import format_source
from pebble.lexer import Lexer
from pebble.optimizer import fold
from pebble.parser import parse
from pebble.program import Session, compile_source
from pebble.source import Problem, Source, Span
from pebble.values import show

QUEUE = r'''# A priority queue and a search with it.
record Queue(items = nil) {
    fn push(rank, value) {
        if self.items == nil { self.items = [] }
        let at = 0
        while at < len(self.items) and self.items[at][0] <= rank { at += 1 }
        self.items.insert(at, [rank, value])
        return self
    }
    fn pop() => self.items.pop(0)
    fn empty() => not self.items
}
const ROADS = {"a": {"b": 7, "c": 3}, "b": {"d": 2}, "c": {"b": 1, "d": 8}, "d": {}}
fn way(start, goal) {
    let queue, done = [Queue().push(0, [start]), {}]
    while len(queue.items) > 0 {
        let cost, path = queue.pop()
        let here = path[-1]
        if here == goal { return [cost, path] }
        if here in done { continue }
        done[here] = cost
        for next, length in ROADS[here] { queue.push(cost + length, path + [next]) }
    }
    throw error("search", "no way from {start} to {goal}")
}
print(way("a", "d"))
try { way("d", "a") } catch problem { print(problem, "|", problem.kind) }
'''
TOOLS = '''let calls = 0
fn twice(f) => fn(x) { calls += 1; return f(f(x)) }
fn sieve(limit) {
  let marks=(0..=limit).map(fn(i)=>i>1)
  for i in 2..=limit { if marks[i] { let j = i*i
      while j<=limit { marks[j]=false; j+=i } } }
  return (0..=limit).filter(fn(i) => marks[i])   # what is left
}
'''
USER = r'''import "tools.pb" as tools
print(tools.sieve(60).map(text).join(" "))
let add = tools.twice(fn(x) => x + "!")
print(add("hey") |> repr, tools.calls, 7 // -2, -7 % 3, 2 ** 10, 1 / 4, "\u{E9}\{\}")
print({"b": [1, 2.50, nil], 3: "q\"{1 + 1}"}, 1..4, 0x1F, 1e20, 10.0)
let numbers = [5, 3, 8, 1]
numbers[0] += 10
print(numbers.sorted(), numbers.sorted(fn(x) => -x), numbers[1..3], max(numbers), sum([1, 0.5]))
fn deep(k) => k == 0 ? numbers[9] : deep(k - 1)
deep(3)
'''
BROKEN = ['let x = 1 +', "print('a')", 'fn f(a, a) { }', 'const c = 1; c = 2', 'print(prnt)', '"a {b"', 'break', 'return 1',
          'let big = 99999999999999999999', 'if true { 1', '[1, 2', 'fn f() { return 1\nlet unused = 2 }\nf()']


def parts() -> None:
    source = Source("one", 'let a = b ? -1.5e2 : "x {b + 1}"  # why\n')
    lexer = Lexer(source)
    print([(t.kind.name, str(t), t.value) for t in lexer], lexer.comments)
    print(parse(source).body[0])
    print(source.position(10), source.excerpt(Span(8, 11)))
    folded = fold(n.Binary(Span(0, 5), "*", n.Literal(Span(0, 1), 6), n.Unary(Span(4, 5), "-", n.Literal(Span(4, 5), 7))))
    print(folded, show([True, None, 1.0, {"k": "v\n"}]))
    code, warnings = compile_source(Source("two", "fn f(x, y = 2) { let z = 1; return fn() => x + y }\nprint(f(1)())"))
    for inner in code.inner():
        print("\n".join(disassemble(inner)))
    print(warnings)
    print(format_source(Source("tools.pb", TOOLS)))
    lines: list[str] = []
    session = Session(lines.append, ["x", "y"])
    Path("args.pb").write_text('print(args, len(args))\nlet gone = 1\n')
    module = session.run(Path("args.pb"))
    print(lines, module.values, session.machine.steps)


def commands() -> None:
    for name, text in {"queue": QUEUE, "tools": TOOLS, "user": USER}.items():
        Path(f"{name}.pb").write_text(text, encoding="utf-8")
    Path("broken").mkdir()
    for i, text in enumerate(BROKEN):
        Path(f"broken/{i:02}.pb").write_text(text + "\n")
    Path("good").mkdir()
    Path("good/one.pb").write_text("print(1 + 1)  # prints: 2\n")
    Path("good/two.pb").write_text("# prints: 3\nprint(2)\nthrow \"oh\"  # fails: oh\n")
    broken = [str(p) for p in sorted(Path("broken").iterdir())]
    for args in (["run", "queue.pb"], ["run", "user.pb", "--steps"], ["run", "queue.pb", "--budget", "100"], ["check", "queue.pb", *broken],
                 ["fmt", "--diff", "tools.pb", "queue.pb"], ["fmt", "--write", "tools.pb"], ["fmt", "--check", "tools.pb", "user.pb"],
                 ["test", "good", "--show"], ["tokens", "tools.pb"], ["profile", "queue.pb", "--top", "3"], ["dis", "args.pb"],
                 ["tree", "--indent", "1", "args.pb"], ["run", "missing.pb"]):
        print("$ pebble", *args[:6])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = pebble(args)
        print(f"{err.getvalue()}-> {code}")
    print(pebble(["repl"]))


if __name__ == "__main__":
    before = os.getcwd()
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        try:
            parts()
            commands()
        except Problem as problem:
            print(problem.report())
        finally:
            os.chdir(before)
