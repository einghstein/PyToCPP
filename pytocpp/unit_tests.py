"""Lists the tests of a program: C++ cannot look for methods called test... when it runs.

`unittest.main()` becomes `unittest.run_listed([(name, make, tests, set up, tear down, why skipped), ...])`.  The skip
decorators and @expectedFailure are taken off the methods and told to the list instead.
"""
from __future__ import annotations

import ast
from typing import Optional

from .errors import TranslateError

_SKIPS = ("skip", "skipIf", "skipUnless")


def list_tests(tree: ast.Module) -> None:
    names = {a.asname or a.name: a.name for s in tree.body if isinstance(s, ast.ImportFrom) and s.module == "unittest" for a in s.names}
    modules = {a.asname or a.name for s in tree.body if isinstance(s, ast.Import) for a in s.names if a.name == "unittest"}
    if not names and not modules:
        return

    def member(node: ast.AST) -> Optional[str]:
        """'main' for `unittest.main`"""
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in modules:
            return node.attr
        return names.get(node.id) if isinstance(node, ast.Name) else None

    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and member(n.func) == "main"]
    for node in ast.walk(tree):
        if member(node) in ("TestSuite", "TestLoader", "TextTestRunner", "defaultTestLoader", "IsolatedAsyncioTestCase", "mock"):
            raise TranslateError(f"unittest.{member(node)} is not supported: use unittest.main()", node)
    classes = [s for s in tree.body if isinstance(s, ast.ClassDef)]
    cases: dict[str, list[ast.ClassDef]] = {}                 # a test class and what it inherits from in this file
    for c in classes:
        known = [cases[b.id] for b in c.bases if isinstance(b, ast.Name) and b.id in cases]
        if known or any(member(b) == "TestCase" for b in c.bases):
            plain = [x for b in c.bases if isinstance(b, ast.Name) for x in classes if x.name == b.id and b.id not in cases]
            cases[c.name] = [c, *plain, *(x for k in known for x in k)]

    def marks(node: ast.ClassDef | ast.FunctionDef) -> tuple[ast.expr, bool]:
        """Takes the decorators off: why it is skipped (an expression), and whether it should fail."""
        why: ast.expr = ast.Constant(None)
        fails = False
        for d in reversed(list(node.decorator_list)):
            kind = member(d.func if isinstance(d, ast.Call) else d)
            if kind == "expectedFailure":
                fails = True
            elif kind in _SKIPS and isinstance(d, ast.Call):
                args = [*d.args, *(k.value for k in d.keywords)]
                if kind == "skip":
                    why = args[0] if args else ast.Constant("")
                else:
                    yes, no = (args[1], why) if kind == "skipIf" else (why, args[1])
                    why = ast.IfExp(args[0], yes, no)
            elif kind == "skip":
                why = ast.Constant("")
            else:
                continue
            node.decorator_list.remove(d)
        return why, fails

    found = {id(f): marks(f) for c in cases for f in cases[c][0].body if isinstance(f, ast.FunctionDef)}
    skipped = {c: marks(chain[0])[0] for c, chain in cases.items()}
    for s in tree.body:
        if isinstance(s, ast.ImportFrom) and s.module == "unittest":
            s.names = [a for a in s.names if a.name not in (*_SKIPS, "expectedFailure", "main")]
    tree.body[:] = [s for s in tree.body if not isinstance(s, ast.ImportFrom) or s.names]
    if not calls:
        return
    home = calls[0].func
    for call in calls:
        rows = []
        for name in sorted(cases):
            tests: dict[str, ast.FunctionDef] = {}
            for c in reversed(cases[name]):
                for f in c.body:
                    if isinstance(f, ast.AsyncFunctionDef) and f.name.startswith("test"):
                        raise TranslateError("asynchronous tests are not supported", f)
                    if isinstance(f, ast.FunctionDef) and f.name.startswith("test"):
                        tests[f.name] = f
            listed = []
            for t in sorted(tests):
                why, fails = found.get(id(tests[t]), (ast.Constant(None), False))
                doc = (ast.get_docstring(tests[t]) or "").strip().split("\n")[0].strip()
                run = ast.parse(f"lambda case: case.{t}()", mode="eval").body
                listed.append(ast.Call(ast.Name("_UnitTest", ast.Load()), [ast.Constant(t), run, why, ast.Constant(fails), ast.Constant(doc)], []))
            make, up, down = (ast.parse(f"lambda: {name}{x}()", mode="eval").body for x in ("", ".setUpClass", ".tearDownClass"))
            rows.append(ast.Tuple([ast.Constant(name), make, ast.List(listed, ast.Load()), up, down, skipped[name]], ast.Load()))
        call.func = ast.Name("_run_unit_tests", ast.Load())
        unknown = [k.arg for k in call.keywords if k.arg not in ("verbosity", "exit", "failfast", "argv")]
        if unknown or call.args:
            raise TranslateError(f"unittest.main() is not supported with {unknown[0] or '**'}=" if unknown
                                 else "unittest.main() is not supported with a module", call)
        call.args = [ast.List(rows, ast.Load())]
        ast.copy_location(call.func, home)
        for n in ast.walk(call):
            if isinstance(n, (ast.expr, ast.arg)) and not hasattr(n, "lineno"):
                ast.copy_location(n, home)
        ast.fix_missing_locations(call)
    at = next((i + 1 for i, s in enumerate(tree.body) if isinstance(s, ast.ImportFrom) and s.module == "__future__"), 0)
    new = ast.ImportFrom("unittest", [ast.alias("run_listed", "_run_unit_tests"), ast.alias("Test", "_UnitTest")], 0)
    tree.body.insert(at, ast.fix_missing_locations(new))
