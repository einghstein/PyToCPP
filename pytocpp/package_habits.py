"""Things packages do with the running interpreter that have one known answer in a translated program.

Each form is rewritten only when the answer is exact.  Everything else stays as it is, and is refused
later with its own line.
"""
from __future__ import annotations

import ast
from typing import Iterator, Optional

CALLER = "<the file that calls this package>"


def _place(new: ast.AST, at: ast.AST) -> None:
    for part in ast.walk(new):
        if isinstance(part, (ast.expr, ast.stmt)):
            ast.copy_location(part, at)


def _bodies(tree: ast.AST) -> Iterator[list[ast.stmt]]:
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            body = getattr(node, field, None)
            if isinstance(body, list):
                yield body


# -- the program itself ------------------------------------------------------
def main_module(tree: ast.Module) -> None:
    """`main = __import__("__main__", ...)`, only to ask `hasattr(main, "__file__")`: a program has one."""
    for func in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for stmt in ast.walk(func):
            if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                    and isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Name)
                    and stmt.value.func.id == "__import__" and stmt.value.args
                    and isinstance(stmt.value.args[0], ast.Constant) and stmt.value.args[0].value == "__main__"):
                continue
            name = stmt.targets[0].id
            asked = [n for n in ast.walk(func) if isinstance(n, ast.Call)
                     and ast.unparse(n) == f"hasattr({name}, '__file__')"]
            if sum(isinstance(n, ast.Name) and n.id == name for n in ast.walk(func)) != len(asked) + 1:
                continue
            stmt.value = ast.copy_location(ast.Constant(True), stmt.value)
            for call in asked:
                call.func = ast.copy_location(ast.Name("bool", ast.Load()), call)
                del call.args[1:]


_WALK = """while {f}.f_code.co_filename == {own} or not os.path.exists({f}.f_code.co_filename):
    assert {f}.f_back is not None
    {f} = {f}.f_back"""


def calling_file(tree: ast.Module) -> None:
    """The loop over sys._getframe() that looks for the first file outside the package."""
    for body in _bodies(tree):
        for i in range(len(body) - 3):
            start, own, walk, end = body[i:i + 4]
            if not (isinstance(start, ast.Assign) and ast.unparse(start.value) == "sys._getframe()"
                    and isinstance(own, ast.Assign) and ast.unparse(own.value) == "__file__"
                    and isinstance(end, ast.Assign)):
                continue
            f = ast.unparse(start.targets[0])
            if ast.unparse(walk) != _WALK.format(f=f, own=ast.unparse(own.targets[0])) \
                    or ast.unparse(end.value) != f"{f}.f_code.co_filename" \
                    or any(isinstance(n, ast.Name) and n.id == f for s in body[i + 4:] for n in ast.walk(s)):
                continue
            end.value = ast.copy_location(ast.Constant(CALLER), end.value)
            body[i:i + 4] = [own, end]
            break


def callers(tree: ast.AST) -> list[ast.Constant]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == CALLER]


def imports_package(tree: ast.AST, package: str) -> bool:
    return any(isinstance(n, ast.Import) and any(a.name.split(".")[0] == package for a in n.names)
               or isinstance(n, ast.ImportFrom) and not n.level and (n.module or "").split(".")[0] == package
               for n in ast.walk(tree))


# -- the module's variables --------------------------------------------------
def listed_variables(tree: ast.Module) -> None:
    """`for name, value in list(vars().items()): if name[:3] == "VT_": ...` at the top of a module."""
    for i, loop in enumerate(tree.body):
        if not (isinstance(loop, ast.For) and not loop.orelse and isinstance(loop.target, ast.Tuple)
                and len(loop.target.elts) == 2 and all(isinstance(e, ast.Name) for e in loop.target.elts)
                and ast.unparse(loop.iter) in ("list(vars().items())", "list(globals().items())")
                and len(loop.body) == 1 and isinstance(loop.body[0], ast.If) and not loop.body[0].orelse):
            continue
        name, value = (e.id for e in loop.target.elts)       # type: ignore[attr-defined]
        start = _prefix(loop.body[0].test, name)
        inside = {id(n) for n in ast.walk(loop)}
        if not start or start.startswith("_") or any(
                isinstance(n, ast.Name) and n.id in (name, value) and id(n) not in inside for n in ast.walk(tree)):
            continue                                         # afterwards they would hold the last variable of all
        found = _simple_names(tree.body[:i], start)
        if found is None:
            continue
        loop.iter = ast.List([ast.Tuple([ast.Constant(n), ast.Name(n, ast.Load())], ast.Load())
                              for n in found], ast.Load())
        _place(loop.iter, loop)


def _prefix(test: ast.expr, name: str) -> str:
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq) \
            and isinstance(test.comparators[0], ast.Constant) and isinstance(test.comparators[0].value, str):
        text = test.comparators[0].value
        return text if ast.unparse(test.left) == f"{name}[:{len(text)}]" else ""
    if isinstance(test, ast.Call) and len(test.args) == 1 and isinstance(test.args[0], ast.Constant) \
            and isinstance(test.args[0].value, str) and ast.unparse(test.func) == f"{name}.startswith":
        return test.args[0].value
    return ""


def _simple_names(body: list[ast.stmt], start: str) -> Optional[list[str]]:
    """Names with that start in the order they were made, or None if that is not certain."""
    found: dict[str, None] = {}
    for stmt in body:
        plain: set[int] = set()
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    plain.add(id(target))
                    if target.id.startswith(start):
                        found[target.id] = None
        for n in ast.walk(stmt):
            if isinstance(n, ast.alias) and (n.name == "*" or (n.asname or n.name).startswith(start)):
                return None
            if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load) and id(n) not in plain \
                    and n.id.startswith(start):
                return None
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name.startswith(start) \
                    or isinstance(n, ast.Global) and any(x.startswith(start) for x in n.names):
                return None
    return list(found)


# -- classes based on io.BytesIO ---------------------------------------------
_FILE = '''
class _:
    @property
    def closed(self): return self._bytes_io.closed
    def getvalue(self): return self._bytes_io.getvalue()
    def read(self, size=-1): return self._bytes_io.read(size)
    def read1(self, size=-1): return self._bytes_io.read1(size)
    def readline(self, size=-1): return self._bytes_io.readline(size)
    def readlines(self, hint=None): return self._bytes_io.readlines(hint)
    def readinto(self, buffer): return self._bytes_io.readinto(buffer)
    def __iter__(self): return self
    def __next__(self): return next(self._bytes_io)
    def write(self, data): return self._bytes_io.write(data)
    def writelines(self, lines): self._bytes_io.writelines(lines)
    def flush(self): self._bytes_io.flush()
    def truncate(self, size=None): return self._bytes_io.truncate(size)
    def tell(self): return self._bytes_io.tell()
    def seek(self, pos, whence=0): return self._bytes_io.seek(pos, whence)
    def close(self): self._bytes_io.close()
    def readable(self): return self._bytes_io.readable()
    def writable(self): return self._bytes_io.writable()
    def seekable(self): return self._bytes_io.seekable()
    def isatty(self): return self._bytes_io.isatty()
    def __enter__(self):
        self._bytes_io.tell()
        return self
    def __exit__(self, kind=None, value=None, trace=None): self.close()
'''


def bytes_io_classes(tree: ast.Module) -> Optional[ast.ClassDef]:
    """`class Stream(io.BytesIO)` holds a BytesIO instead.  Returns such a class, if there is one."""
    seen = None
    for node in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        if len(node.bases) != 1 or node.keywords or ast.unparse(node.bases[0]) not in ("io.BytesIO", "BytesIO"):
            continue
        base = node.bases[0]
        text = ast.unparse(base)
        inits = [s for s in node.body if isinstance(s, ast.FunctionDef) and s.name == "__init__"]
        if len(inits) != 1 or inits[0].decorator_list:
            continue
        starts = [s for s in ast.walk(inits[0]) if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
                  and ast.unparse(s.value.func) in (f"{text}.__init__", "super().__init__")]
        inside = [n for s in node.body for n in ast.walk(s)]
        parents = sum(isinstance(n, ast.Call) and ast.unparse(n.func) == "super" for n in inside) \
            + sum(isinstance(n, ast.Attribute) and ast.unparse(n.value) == text for n in inside)
        if parents != len(starts) or any(s.value.keywords for s in starts):          # type: ignore[attr-defined]
            continue
        me = inits[0].args.args[0].arg
        for s in starts:
            args = s.value.args                              # type: ignore[attr-defined]
            if not ast.unparse(s.value.func).startswith("super"):                    # type: ignore[attr-defined]
                args = args[1:]
            _become(inits[0], s, _new_file(me, base, args, s))
        at = 1 if ast.get_docstring(inits[0]) is not None else 0
        inits[0].body.insert(at, _new_file(me, base, [], inits[0]))
        names = {s.name for s in node.body if isinstance(s, ast.FunctionDef)}
        for method in ast.parse(_FILE).body[0].body:         # type: ignore[attr-defined]
            if method.name not in names:
                _place(method, node)
                node.body.append(method)
        node.bases = []
        seen = node
    return seen


def _new_file(me: str, base: ast.expr, args: list[ast.expr], at: ast.AST) -> ast.stmt:
    new = ast.parse(f"{me}._bytes_io = {ast.unparse(base)}()").body[0]
    _place(new, at)
    new.value.args = args                                    # type: ignore[attr-defined]
    return new


def _become(root: ast.AST, old: ast.stmt, new: ast.stmt) -> None:
    for body in _bodies(root):
        for i, stmt in enumerate(body):
            if stmt is old:
                body[i] = new


def bytes_io_check(tree: ast.AST) -> Optional[ast.AST]:
    """isinstance(x, io.BytesIO): it would not see the classes above."""
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("isinstance", "issubclass") \
                and len(n.args) == 2 and any(getattr(x, "id", getattr(x, "attr", "")) == "BytesIO"
                                             for x in ast.walk(n.args[1])):
            return n
    return None


# -- the method of a pattern as a value --------------------------------------
_MATCH = """
_compiled_pattern = 0
def {name}(string, pos=0, endpos=9223372036854775807):
    return _compiled_pattern.{name}(string, pos, endpos)
"""


def pattern_methods(tree: ast.Module) -> None:
    """`return re.compile(...).match` keeps the optional `pos` and `endpos` of the method."""
    if not any(isinstance(s, ast.Import) and any(a.name == "re" and not a.asname for a in s.names) for s in tree.body):
        return
    for func in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        last = func.body[-1]
        if not (isinstance(last, ast.Return) and isinstance(last.value, ast.Attribute)
                and last.value.attr in ("match", "fullmatch", "search") and isinstance(last.value.value, ast.Call)
                and ast.unparse(last.value.value.func) == "re.compile"):
            continue
        name = last.value.attr
        if any(getattr(n, "id", getattr(n, "arg", getattr(n, "name", ""))) in (name, "_compiled_pattern", "re")
               and not (isinstance(n, ast.Name) and n.id == "re" and isinstance(n.ctx, ast.Load))
               for n in ast.walk(func)):
            continue
        made, inner = ast.parse(_MATCH.format(name=name)).body
        _place(made, last)
        _place(inner, last)
        made.value = last.value.value                        # type: ignore[attr-defined]
        last.value = ast.copy_location(ast.Name(name, ast.Load()), last)
        func.body[-1:] = [made, inner, last]


def not_frozen(tree: ast.Module) -> None:
    """`getattr(sys, "frozen", False)`: only PyInstaller and the like set it."""
    class Frozen(ast.NodeTransformer):
        def visit_Call(self, node: ast.Call) -> ast.AST:
            self.generic_visit(node)
            if ast.unparse(node.func) == "getattr" and len(node.args) == 3 \
                    and ast.unparse(node.args[0]) == "sys" and ast.unparse(node.args[1]) == "'frozen'":
                return node.args[2]
            if ast.unparse(node) == "hasattr(sys, 'frozen')":
                return ast.copy_location(ast.Constant(False), node)
            return node
    Frozen().visit(tree)


# -- class bodies ------------------------------------------------------------
_NOT_EQUAL = """{r} = {me}.__eq__({other})
if {r} is NotImplemented:
    return NotImplemented
return not {r}"""


def usual_not_equal(tree: ast.Module) -> None:
    """A `__ne__` that says what Python does without it."""
    for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and not n.bases]:
        for func in [s for s in cls.body if isinstance(s, ast.FunctionDef) and s.name == "__ne__"]:
            first = func.body[0]
            if func.decorator_list or len(func.args.args) != 2 or len(cls.body) == 1 \
                    or not (isinstance(first, ast.Assign) and isinstance(first.targets[0], ast.Name)):
                continue
            text = _NOT_EQUAL.format(r=first.targets[0].id, me=func.args.args[0].arg, other=func.args.args[1].arg)
            if "\n".join(ast.unparse(s) for s in func.body) == text:
                cls.body.remove(func)


def class_asserts(tree: ast.Module) -> None:
    """`assert` in a class body, about constants of the class, runs right after the class."""
    for i in range(len(tree.body) - 1, -1, -1):
        cls = tree.body[i]
        if not isinstance(cls, ast.ClassDef) or cls.decorator_list or cls.bases or cls.keywords:
            continue
        made = [t.id for s in cls.body if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)]
        other = {n.id for s in cls.body if not isinstance(s, (ast.Assign, ast.FunctionDef)) for n in ast.walk(s)
                 if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)} \
            | {s.name for s in cls.body if isinstance(s, (ast.FunctionDef, ast.ClassDef))}
        moved: list[ast.stmt] = []
        for stmt in [s for s in cls.body if isinstance(s, ast.Assert)]:
            names = [n for n in ast.walk(stmt) if isinstance(n, ast.Name)]
            if any(n.id in other or made.count(n.id) > 1 or not isinstance(n.ctx, ast.Load) for n in names) \
                    or any(isinstance(n, (ast.Lambda, ast.comprehension)) for n in ast.walk(stmt)):
                continue
            cls.body.remove(stmt)
            moved.append(_ClassNames(cls.name, set(made)).visit(stmt))
        tree.body[i + 1:i + 1] = moved
        if not cls.body:
            cls.body.append(ast.copy_location(ast.Pass(), cls))


class _ClassNames(ast.NodeTransformer):
    def __init__(self, cls: str, names: set[str]) -> None:
        self.cls, self.names = cls, names

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id not in self.names:
            return node
        return ast.copy_location(ast.Attribute(ast.copy_location(ast.Name(self.cls, ast.Load()), node),
                                               node.id, ast.Load()), node)


def hashed_class(tree: ast.Module) -> None:
    """`hash((self.__class__, ...))`: the class's hash differs in every run, so its name does as well."""
    for func in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "__hash__" and n.args.args]:
        me = func.args.args[0].arg
        for call in ast.walk(func):
            if isinstance(call, ast.Call) and ast.unparse(call.func) == "hash" and len(call.args) == 1 \
                    and isinstance(call.args[0], ast.Tuple):
                items = call.args[0].elts
                for i, item in enumerate(items):
                    if ast.unparse(item) in (f"{me}.__class__", f"type({me})"):
                        new = ast.parse(f"type({me}).__name__", mode="eval").body
                        _place(new, item)
                        items[i] = new


# -- finalizers --------------------------------------------------------------
def closing_finalizers(tree: ast.Module) -> list[tuple[str, ast.AST]]:
    """Drops a `__del__` that only closes the file the object opened: that file closes with the object.

    It may warn too, behind an attribute that is False.  Returns those attributes: nothing may set them.
    """
    switches: list[tuple[str, ast.AST]] = []
    for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        methods = {s.name: s for s in cls.body if isinstance(s, ast.FunctionDef)}
        func = methods.get("__del__")
        if func is None or len(func.args.args) != 1:
            continue
        me = func.args.args[0].arg
        opened = {t.attr for n in ast.walk(cls) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                  and ast.unparse(n.value.func) == "open" for t in n.targets if isinstance(t, ast.Attribute)}
        found = _only_closes(func, me, methods, opened, {"__del__"})
        if found is not None:
            cls.body.remove(func)
            switches += [(name, func) for name in found]
            _drop_warnings(cls, me, set(found))
    return switches


def _drop_warnings(cls: ast.ClassDef, me: str, off: set[str]) -> None:
    """The warnings behind an attribute that is always False, and the stack kept for them."""
    for body in _bodies(cls):
        for i, stmt in enumerate(body):
            if isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1 \
                    and ast.unparse(stmt.body[0]).startswith("warnings.warn(") \
                    and any(ast.unparse(p) == f"{me}.{name}" for name in off
                            for p in (stmt.test.values if isinstance(stmt.test, ast.BoolOp) else [stmt.test])):
                body[i] = ast.copy_location(ast.Pass(), stmt)
    read = {n.attr for n in ast.walk(cls) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)}
    for n in ast.walk(cls):
        if isinstance(n, ast.Assign) and ast.unparse(n.value) == "traceback.extract_stack()" and all(
                isinstance(t, ast.Attribute) and t.attr.startswith("_") and t.attr not in read for t in n.targets):
            n.value = ast.copy_location(ast.Constant(None), n.value)


def _only_closes(func: ast.FunctionDef, me: str, methods: dict[str, ast.FunctionDef], opened: set[str],
                 seen: set[str]) -> Optional[list[str]]:
    switches: list[str] = []
    if func.args.args[0].arg != me or func.decorator_list:
        return None

    def body(stmts: list[ast.stmt]) -> bool:
        return all([one(s) for s in stmts])

    def one(stmt: ast.stmt) -> bool:
        if isinstance(stmt, ast.Pass) or isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            return True
        if isinstance(stmt, ast.Assign):                     # self._opened = False
            return isinstance(stmt.value, ast.Constant) and all(
                isinstance(t, ast.Attribute) and ast.unparse(t.value) == me for t in stmt.targets)
        if isinstance(stmt, ast.If) and not stmt.orelse and not any(isinstance(n, ast.Call) for n in ast.walk(stmt.test)):
            if len(stmt.body) == 1 and ast.unparse(stmt.body[0]).startswith("warnings.warn("):
                parts = stmt.test.values if isinstance(stmt.test, ast.BoolOp) \
                    and isinstance(stmt.test.op, ast.And) else [stmt.test]
                own = [p.attr for p in parts if isinstance(p, ast.Attribute) and ast.unparse(p.value) == me]
                switches.extend(own[:1])
                return bool(own)
            return body(stmt.body)
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) \
                and isinstance(stmt.value.func, ast.Attribute):
            target = stmt.value.func
            if target.attr == "close" and any(ast.unparse(target.value) == f"{me}.{f}" for f in opened):
                return True
            if ast.unparse(target.value) == me and target.attr in methods and target.attr not in seen:
                inner = _only_closes(methods[target.attr], me, methods, opened, seen | {target.attr})
                switches.extend(inner or [])
                return inner is not None
        return False

    return switches if body(func.body) else None


def turned_on(tree: ast.AST, name: str) -> bool:
    """Whether something may give the attribute another value than False."""
    fine = {id(t) for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
            and n.value.value is False for t in n.targets}
    return any(isinstance(n, ast.Attribute) and n.attr == name and not isinstance(n.ctx, ast.Load)
               and id(n) not in fine or isinstance(n, ast.Constant) and n.value == name for n in ast.walk(tree))


# -- Python 2 ----------------------------------------------------------------
_PYTHON_2 = frozenset("xrange unicode basestring long unichr raw_input buffer".split())


def python_2_names(tree: ast.Module) -> None:
    """`try: text = unicode` / `except NameError: text = str`: Python 3 always does the second."""
    bound = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} \
        | {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
           for a in n.names} \
        | {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    if "*" in bound:
        return
    for i in range(len(tree.body) - 1, -1, -1):
        node = tree.body[i]
        if not isinstance(node, ast.Try) or len(node.handlers) != 1 or node.orelse or node.finalbody:
            continue
        first, handler = node.body[0], node.handlers[0]
        if isinstance(first, (ast.Assign, ast.Expr)) and isinstance(first.value, ast.Name) \
                and first.value.id in _PYTHON_2 - bound and handler.name is None \
                and (handler.type is None or ast.unparse(handler.type) in ("NameError", "Exception")):
            tree.body[i:i + 1] = handler.body


def deleted_imports(tree: ast.Module) -> None:
    """`del re` at the end of the part of a module that uses it."""
    imported = {(a.asname or a.name) for s in tree.body if isinstance(s, ast.Import) for a in s.names}
    for i, stmt in enumerate(tree.body):
        if not isinstance(stmt, ast.Delete):
            continue
        later = {n.id for s in tree.body[i + 1:] for n in ast.walk(s) if isinstance(n, ast.Name)} \
            | {n.id for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.Lambda)) for n in ast.walk(f)
               if isinstance(n, ast.Name)}
        stmt.targets = [t for t in stmt.targets
                        if not (isinstance(t, ast.Name) and t.id in imported and t.id not in later)]
    tree.body[:] = [s for s in tree.body if not isinstance(s, ast.Delete) or s.targets]


def method_aliases(tree: ast.Module) -> None:
    """`starts = text.startswith` / `starts("<", i)`: the call goes to the method, with its optional arguments."""
    for func in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        inside = [n for s in func.body for n in ast.walk(s)]
        if any(isinstance(n, (ast.FunctionDef, ast.Lambda, ast.Global, ast.Nonlocal, ast.ClassDef)) for n in inside):
            continue
        params = {a.arg for a in ast.walk(func.args) if isinstance(a, ast.arg)}
        stores = [n.id for n in inside if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)] \
            + [n.name for n in inside if isinstance(n, ast.ExceptHandler) and n.name]
        outer = {n.id for s in func.body if isinstance(s, ast.Assign) for t in s.targets for n in ast.walk(t)
                 if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        for body in _bodies(func):
            for i in range(len(body) - 1, -1, -1):
                stmt = body[i]
                if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                        and isinstance(stmt.targets[0], ast.Name) and isinstance(stmt.value, ast.Attribute)
                        and isinstance(stmt.value.value, ast.Name)):
                    continue
                name, owner, attr = stmt.targets[0].id, stmt.value.value.id, stmt.value.attr
                calls = [n for n in inside if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                         and n.func.id == name]
                loads = sum(isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load) for n in inside)
                if stores.count(name) != 1 or name in params or stores.count(owner) + (owner in params) != 1 \
                        or len(calls) != loads or not calls or attr not in ("startswith", "endswith") \
                        or not (owner in params or owner in outer) \
                        or not {id(n) for n in calls} <= {id(n) for s in body[i + 1:] for n in ast.walk(s)}:
                    continue
                for call in calls:
                    new = ast.Attribute(ast.Name(owner, ast.Load()), attr, ast.Load())
                    _place(new, call.func)
                    call.func = new
                body[i] = ast.copy_location(ast.Pass(), stmt)
