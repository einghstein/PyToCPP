"""Whole-program type inference: Python source to an annotated ``Program``.

    declare.py   scopes, functions, classes, variables          (phase 1)
    classes.py   bases, MRO, dataclasses, enums, fields
    imports.py   from-imports that must copy a variable
    resolve.py   what every name means; closures                (phase 2)
    engine.py    the fixpoint: passes, implicit flows, finalisation
    exprs.py operators.py calls.py stubcalls.py stmts.py        types of everything
    purity.py    side effects
    check.py     invariants; dump.py  readable listing

Node annotations beyond docs/DESIGN.md section 4 (all plain attributes):

  any statement     .skip = True: exists for the type checker only, emit nothing
  BinOp UnaryOp AugAssign Subscript
                    .op_call: OpCall or None (``.op`` is Python's own field)
  Compare           .op_calls: one OpCall or None per operator
  BinOp UnaryOp AugAssign Compare Subscript
                    .dynamic = True: no C++ operator fits the static types; box the
                    operands into py::Any, which behaves like Python (incl. TypeError)
  AugAssign         .result_ty: type of `target op value`; a Subscript target also has
                    .load_call (OpCall of __getitem__) next to .op_call (__setitem__)
  Subscript         .tuple_index: int, or list of ints for a slice, on fixed tuples
  BoolOp            .ty is BOOL in boolean context, else the join of the operands
  GeneratorExp      .escapes (may outlive its expression), .captures: [VarInfo]
  Starred           .elem_ty: Var of its items; also on Tuple/List targets that unpack
                    something other than a fixed tuple
  Call              isinstance: .classes: [ClassInfo | StubClass | Special | None]
  Match* patterns   .ty: what the pattern is matched against; .info: VarInfo of the
                    captured name; .matched: type after the test
  MatchClass        .cls_info; .fields: [(ast.Attribute on `_`, sub-pattern)]
  With              .managers: [WithManager]; withitem .enter_ty: Type
  Attribute         .super_targets (multiple inheritance)
  functions passed to the runtime: .ty is the FuncT they are called with,
                    .value_stub the StubFunc chosen when it is a runtime function

A static method of a runtime class (`dict.fromkeys`) is a 'stub_method' call whose
target has is_static. A class attribute that is also assigned on instances exists twice:
the class attribute (cpp_name `x_default`) and the field `x`, whose init_from_classattr is
the class attribute (see also VarInfo.inherits). Inside `try`, a call or attribute that can
only fail becomes a dynamic one, so that it raises at run time as in Python.
"""
from __future__ import annotations

import ast
from typing import Optional

from ..errors import TranslateError
from ..loader import Loader
from ..container_classes import add_containers
from ..function_attributes import rewrite_function_attributes
from ..model import ClassInfo, FuncInfo, ModuleInfo, OpCall, Options, Program
from ..stubs import StubRegistry
from ..subclass_hooks import call_subclass_hooks, check_subclass_hooks
from .check import check_program
from .classes import ClassBuilder, classify_function, clone_ast
from .declare import Declarer, settle_aliases
from .decorators import rewrite_decorated_classes, rewrite_decorated_methods
from .dispatch import rewrite_dispatch_methods, rewrite_dispatchers
from .instance_dict import rewrite_instance_dicts
from .private_names import rewrite_private_names
from .dump import dump_types
from .imports import settle_imports
from .patterns import PatternSource
from .purity import mark_pure
from .resolve import Resolver, settle_closures, settle_value_arities
from .stmts import StatementMixin
from .symbols import Lookup

THREAD_MODULES = {"threading", "concurrent.futures"}


class Engine(StatementMixin):
    """The complete inference engine."""


class Cloner:
    """Copies classmethods that use ``cls`` into the subclasses they are called on."""

    def __init__(self, declarer: Declarer, resolver: Resolver, program: Program):
        self.declarer = declarer
        self.resolver = resolver
        self.program = program
        self.extra_trees: list = []
        self.busy = False

    def for_class(self, engine: Engine, func: FuncInfo, cls: ClassInfo,
                  name: Optional[str] = None) -> FuncInfo:
        if not func.uses_cls or func.cls is cls:
            return func
        source = func.cloned_from or func
        key = func.name if name is None else f"{func.name}__{name}"
        found = cls.methods.get(key)
        if found is not None:
            return found
        node = clone_ast(source.node)
        scope = source.scope.parent                           # type: ignore[attr-defined]
        original = scope.names.get(source.name)
        before = len(self.declarer.functions)
        clone = self.declarer.function(node, scope, "method", source.name)
        scope.names[source.name] = original
        clone.kind, clone.cls, clone.cloned_from = "classmethod", cls, source
        clone.qualname = f"{cls.qualname}.{key}"
        if name is not None:
            clone.cpp_name = f"{source.cpp_name}_{name}"
        self.declarer.take_self(clone)
        clone.is_abstract, clone.cache = source.is_abstract, source.cache
        clone.user_decorators = []                            # type: ignore[attr-defined]
        self.resolver.scope = scope
        self.resolver.visit_FunctionDef(node)
        new = self.declarer.functions[before:]
        settle_closures(new, self.resolver.lazy)
        cls.methods[key] = clone
        self.program.functions.extend(new)
        self.extra_trees.append(node)
        for f in new:
            engine.prepare_function(f)
        for mine, theirs in zip(clone.params, source.params):
            mine.default = theirs.default                     # one value, made where `def` stands
            engine.solver.unify(theirs.info.var, mine.info.var)
        engine.solver.changed = True
        return clone


def _split_return(stmt: ast.Return) -> ast.stmt:
    """`return x if test else NotImplemented` as an `if` statement with two returns."""
    value = stmt.value
    if not isinstance(value, ast.IfExp) or not any(
            isinstance(n, ast.Name) and n.id == "NotImplemented" for n in ast.walk(value)):
        return stmt
    yes, no = (_split_return(ast.copy_location(ast.Return(v), stmt)) for v in (value.body, value.orelse))
    made = ast.copy_location(ast.If(value.test, [yes], [no]), stmt)
    made.const = value.const                                  # type: ignore[attr-defined]
    return made


def rewrite_statements(tree: ast.Module) -> None:
    """Statements that stand for others.  `object.__setattr__(self, "x", value)` is
    `self.x = value`, also in a frozen dataclass; for returns see _split_return()."""
    for owner in ast.walk(tree):
        for name in ("body", "orelse", "finalbody"):
            block = getattr(owner, name, None)
            for i, stmt in enumerate(block if isinstance(block, list) else []):
                if isinstance(stmt, ast.Return):
                    block[i] = _split_return(stmt)
                    continue
                call = stmt.value if isinstance(stmt, ast.Expr) else None
                if isinstance(call, ast.Call) and len(call.args) == 3 and not call.keywords \
                        and ast.unparse(call.func) == "object.__setattr__" \
                        and isinstance(call.args[1], ast.Constant) \
                        and str(call.args[1].value).isidentifier() \
                        and not any(isinstance(a, ast.Starred) for a in call.args):
                    target = ast.copy_location(
                        ast.Attribute(call.args[0], call.args[1].value, ast.Store()), call)
                    target.forced = True                      # type: ignore[attr-defined]
                    block[i] = ast.copy_location(ast.Assign([target], call.args[2]), stmt)


def infer_program(path: str, options: Optional[Options] = None) -> Program:
    """Load the program starting at ``path`` and annotate it with types."""
    options = options or Options()
    registry = StubRegistry()
    loader = Loader(path, registry)
    main = loader.load()
    program = Program(main, loader.order, options, stub_modules=loader.stub_modules)
    program.uses_threads = bool(program.stub_modules & THREAD_MODULES)
    if any(m.split(".")[0] == "pygame" for m in program.stub_modules):
        program.runtime_names.add("rect")
        program.dynamic_attrs.add("rect")                     # an object with a rect can stand for it

    for module in program.modules:
        rewrite_function_attributes(module.tree)
    add_containers(program.modules)
    call_subclass_hooks(program.modules)
    for module in program.modules:
        rewrite_private_names(module.tree)
    rewrite_dispatch_methods(program.modules)
    rewrite_decorated_classes(program.modules)
    rewrite_decorated_methods(program.modules)
    rewrite_dispatchers(program.modules)
    for module in program.modules:
        rewrite_instance_dicts(module.tree)
        rewrite_statements(module.tree)
    lookup = Lookup(registry)
    declarer = Declarer(lookup)
    builder = ClassBuilder(lookup, declarer)
    resolver = Resolver(lookup, declarer)
    for module in program.modules:
        _located(module, lambda: declarer.module(module))
    settle_imports(program.modules, declarer, lookup)
    for scope in declarer.scopes:
        _located(scope.module, lambda: settle_aliases(scope, lookup))
    for func in list(declarer.functions):
        if func.kind in ("function", "nested"):
            _located(func.module, lambda: classify_function(
                func, func.scope.parent, lookup, declarer))   # type: ignore[attr-defined]
    for cls in list(declarer.classes):
        _located(cls.module, lambda: builder.build(cls))
    builder.finish()
    check_subclass_hooks(builder.ordered)
    for module in program.modules:
        _located(module, lambda: resolver.module(module))
    for module in program.modules:
        _located(module, lambda: builder.collect_fields(module.tree))
    builder.check_field_clashes()
    settle_closures(declarer.functions, resolver.lazy)
    settle_value_arities(builder.ordered, resolver.value_calls)

    program.classes = builder.ordered
    program.functions = list(declarer.functions)
    engine = Engine(program, registry, lookup, PatternSource(registry, lookup), builder,
                    Cloner(declarer, resolver, program))
    engine.run()
    builder.settle_inherited()
    mark_pure(program, bool(engine.solver.boxed))
    for cls in program.classes:
        if getattr(cls.node, "shown_name", None):             # P = namedtuple("Point", ...)
            cls.name = cls.qualname = cls.node.shown_name     # cpp_name stays P
    program.registry = registry                               # type: ignore[attr-defined]
    return program


def _located(module: ModuleInfo, action) -> None:
    """Errors raised by a phase name the file they are about."""
    try:
        action()
    except TranslateError as exc:
        if exc.path is None:
            exc.path = module.path
        raise


__all__ = ["infer_program", "dump_types", "check_program", "OpCall", "Engine"]
