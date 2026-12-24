"""functools.singledispatch, rewritten before anything else looks at the program.

    @singledispatch                      def show_default(x, depth=0): ...
    def show(x, depth=0): ...            def show_Circle(x, depth=0): ...
                                         def show_int(x, depth=0): ...
    @show.register
    def _(x: Circle, depth=0): ...       def show(x, depth=0):
                                             if isinstance(x, Circle):
    @show.register(int)                          return show_Circle(x, depth)
    def _(x, depth=0): ...                   if isinstance(x, int):
                                                 return show_int(x, depth)
                                             return show_default(x, depth)

Python takes the function of the class nearest to the object's own, so subclasses are tested
before their bases.  Everything has to be known here: functions are registered at the top level
of the module of the generic function, before anything there runs.
"""
from __future__ import annotations

import ast

from ..errors import TranslateError
from ..model import ModuleInfo

# Built-in classes that are subclasses of others (numbers.Number and ABCs are refused).
_BASES = {"bool": ["int"], "OrderedDict": ["dict"], "Counter": ["dict"], "defaultdict": ["dict"]}


def rewrite_dispatchers(module: ModuleInfo) -> None:
    body = module.tree.body
    names = _names_of("singledispatch", module.tree)
    if not names:
        return
    for node in ast.walk(module.tree):
        if isinstance(node, ast.FunctionDef) and node not in body \
                and any(_is(d, names) for d in node.decorator_list):
            raise _fail(module, "singledispatch is supported only for functions of a module", node)
    for generic in [n for n in body if isinstance(n, ast.FunctionDef)
                    and any(_is(d, names) for d in n.decorator_list)]:
        _Dispatcher(module, generic, names).run()


def _names_of(member: str, tree: ast.Module) -> set[str]:
    """How the program spells functools.<member>."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "functools" and not node.level:
            found |= {a.asname or a.name for a in node.names if a.name == member}
        elif isinstance(node, ast.Import):
            found |= {f"{a.asname or a.name}.{member}" for a in node.names if a.name == "functools"}
    return found


def _is(node: ast.expr, names: set[str]) -> bool:
    return isinstance(node, (ast.Name, ast.Attribute)) and ast.unparse(node) in names


def _fail(module: ModuleInfo, text: str, node: ast.AST, hint: str = "") -> TranslateError:
    return TranslateError(text, node, module.path, hint or "test the type with isinstance() instead")


class _Dispatcher:
    def __init__(self, module: ModuleInfo, generic: ast.FunctionDef, names: set[str]) -> None:
        self.module = module
        self.generic = generic
        self.names = names
        self.name = generic.name
        self.chosen: list[tuple[ast.expr, str, ast.FunctionDef]] = []   # class, function
        self.taken = {n.name for n in ast.walk(module.tree)
                      if isinstance(n, (ast.FunctionDef, ast.ClassDef))}

    def run(self) -> None:
        body = self.module.tree.body
        if len(self.generic.decorator_list) != 1:
            raise _fail(self.module, "other decorators next to singledispatch are not supported",
                        self.generic)
        start = body.index(self.generic)
        last = start
        for i, node in enumerate(body[start + 1:], start + 1):
            if isinstance(node, ast.FunctionDef) and self._register(node):
                last = i
        for node in body[start:last]:
            if not isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)) \
                    and any(isinstance(n, ast.Call) for n in ast.walk(node)):
                raise _fail(self.module, f"code that runs before all functions of {self.name}() "
                            "are registered is not supported", node,
                            "move it below the last register")
        for node in ast.walk(self.module.tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                    and node.value.id == self.name \
                    and node.attr in ("register", "dispatch", "registry"):
                raise _fail(self.module, f"{self.name}.{node.attr} is supported only as a decorator "
                            "at the top level", node)
        default = self._fresh("default")
        body.insert(last + 1, self._dispatch(default))
        self.generic.decorator_list = []
        self.generic.name = default

    def _register(self, node: ast.FunctionDef) -> bool:
        """Takes `@show.register` and `@show.register(int)` off a function."""
        classes: list[ast.expr] = []
        ours = [d for d in node.decorator_list if ast.unparse(d).split("(")[0] == f"{self.name}.register"]
        if not ours:
            return False
        for d in ours:
            if isinstance(d, ast.Call):
                if len(d.args) != 1 or d.keywords:
                    raise _fail(self.module, "register() takes one class here", d)
                classes.append(d.args[0])
            else:
                first = (node.args.posonlyargs + node.args.args)[:1]
                if not first or first[0].annotation is None:
                    raise _fail(self.module, f"@{self.name}.register needs a class, or a function "
                                "whose first parameter has an annotation", node,
                                f"write @{self.name}.register(TheClass)")
                annotation = first[0].annotation
                if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
                    annotation = ast.parse(annotation.value, mode="eval").body
                classes += _members(annotation)
        node.decorator_list = [d for d in node.decorator_list if d not in ours]
        if node.name == "_" or sum(isinstance(n, ast.FunctionDef) and n.name == node.name
                                   for n in self.module.tree.body) > 1:
            node.name = self._fresh(ast.unparse(classes[0]).replace(".", "_"))
        self._same_defaults(node)
        for c in classes:
            text = ast.unparse(c)
            self.chosen = [e for e in self.chosen if ast.unparse(e[0]) != text]    # the later one wins
            self.chosen.append((c, node.name, node))
        return True

    def _fresh(self, tail: str) -> str:
        tail = "".join(c if c.isalnum() else "_" for c in tail)
        name = f"{self.name}_{tail}"
        while name in self.taken:
            name += "_"
        self.taken.add(name)
        return name

    def _same_defaults(self, node: ast.FunctionDef) -> None:
        def shape(a: ast.arguments) -> tuple:
            return (len(a.posonlyargs + a.args), [x.arg for x in a.kwonlyargs], bool(a.vararg), bool(a.kwarg),
                    [ast.dump(d) for d in a.defaults], [d and ast.dump(d) for d in a.kw_defaults])

        if shape(node.args) != shape(self.generic.args):
            raise _fail(self.module, f"the functions of {self.name}() must take the same parameters, "
                        "with the same defaults", node)

    # -- the dispatching function ------------------------------------------------
    def _bases(self, name: str) -> list[str]:
        for node in ast.walk(self.module.tree):
            if isinstance(node, ast.ClassDef) and node.name == name:
                return [ast.unparse(b) for b in node.bases]
        return _BASES.get(name.rpartition(".")[2], [])

    def _above(self, name: str) -> set[str]:
        found: set[str] = set()
        todo = self._bases(name)
        while todo:
            base = todo.pop()
            if base not in found:
                found.add(base)
                todo += self._bases(base)
        return found

    def _ordered(self) -> list[tuple[ast.expr, str]]:
        """Subclasses first.  Two classes with a common subclass have no fixed order."""
        texts = [ast.unparse(c) for c, _, _ in self.chosen]
        above = {t: self._above(t) for t in texts}
        for node in ast.walk(self.module.tree):
            if isinstance(node, ast.ClassDef) and node.name not in texts:
                over = [t for t in texts if t in self._above(node.name)]
                nearest = [t for t in over if not any(t in above[o] for o in over if o != t)]
                if len(nearest) > 1:
                    raise _fail(self.module, f"{self.name}() has a function for each of {nearest[0]} and "
                                f"{nearest[1]}, and class {node.name} is both", node,
                                f"register a function for {node.name}")
        out: list[tuple[ast.expr, str]] = []
        rest = list(self.chosen)
        while rest:
            for entry in rest:
                text = ast.unparse(entry[0])
                if not any(text in above[ast.unparse(o[0])] for o in rest if o is not entry):
                    break
            out.append(entry[:2])
            rest.remove(entry)
        return out

    def _dispatch(self, default: str) -> ast.FunctionDef:
        args = self.generic.args
        plain = args.posonlyargs + args.args
        if not plain:
            raise _fail(self.module, f"{self.name}() needs a positional parameter", self.generic)
        given = [a.arg for a in plain] + ([f"*{args.vararg.arg}"] if args.vararg else [])
        given += [f"{a.arg}={a.arg}" for a in args.kwonlyargs] + ([f"**{args.kwarg.arg}"] if args.kwarg else [])
        call = f"({', '.join(given)})"
        lines = [f"def {self.name}({ast.unparse(_without_annotations(args))}):"]
        for cls, name in self._ordered():
            text = ast.unparse(cls)
            test = f"{given[0]} is None" if text in ("None", "type(None)", "NoneType") else \
                f"isinstance({given[0]}, {text})"
            lines += [f"    if {test}:", f"        return {name}{call}"]
        lines.append(f"    return {default}{call}")
        made = ast.parse("\n".join(lines)).body[0]
        for node in ast.walk(made):
            if hasattr(node, "lineno"):
                ast.copy_location(node, self.generic)
            if isinstance(node, ast.If):
                node.const = None                             # type: ignore[attr-defined]
        return made                                           # type: ignore[return-value]


def _members(annotation: ast.expr) -> list[ast.expr]:
    """The classes of `int | str` and Union[int, str]."""
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return _members(annotation.left) + _members(annotation.right)
    if isinstance(annotation, ast.Subscript) and ast.unparse(annotation.value).endswith("Union"):
        inner = annotation.slice
        return [m for e in (inner.elts if isinstance(inner, ast.Tuple) else [inner]) for m in _members(e)]
    return [annotation]


def _without_annotations(args: ast.arguments) -> ast.arguments:
    copied = ast.parse(f"def f({ast.unparse(args)}): pass").body[0].args    # type: ignore[attr-defined]
    for a in ast.walk(copied):
        if isinstance(a, ast.arg):
            a.annotation = None
    return copied
