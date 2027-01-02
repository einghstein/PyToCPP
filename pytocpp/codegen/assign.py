"""Binding values to targets: names, attributes, items, unpacking, `+=`, `del`."""
from __future__ import annotations

import ast
from typing import Callable, Optional

from ..model import ClassInfo, FuncInfo, PropertyInfo, StubFunc, StubValue, VarInfo
from ..names import cpp_ident
from ..types import (ANY, BOOL, FLOAT, INT, NONE, STR, Con, InstT, TupleT, Type, TypeLike, Var,
                     type_of)
from ..stubs import find_stub_method
from .analysis import target_names
from .base import EmitterBase
from .cpptypes import needs_init, slot
from .effects import Effects
from .exprs import NATIVE, is_number
from .writer import P_PRIMARY, Ex

Fresh = Callable[[VarInfo], bool]
_IN_PLACE = {ast.Add: "+=", ast.Sub: "-=", ast.Mult: "*=", ast.BitOr: "|=", ast.BitAnd: "&=",
             ast.BitXor: "^=", ast.Mod: "%=", ast.Div: "/="}
# The methods of runtime classes, such as pygame's Vector2, that change the object itself.
_CHANGES = {ast.Add: "__iadd__", ast.Sub: "__isub__", ast.Mult: "__imul__", ast.Div: "__itruediv__",
            ast.FloorDiv: "__ifloordiv__"}
_BINOPS = {ast.Add: "Add", ast.Sub: "Sub", ast.Mult: "Mul", ast.Div: "TrueDiv", ast.FloorDiv: "FloorDiv"}
# C++ has no such operators, or they mean something else there.
_IN_PLACE_CALLS = {ast.Div: "TrueDiv", ast.FloorDiv: "FloorDiv", ast.Pow: "Pow", ast.LShift: "LShift",
                   ast.RShift: "RShift", ast.MatMult: "MatMul"}


class AssignMixin(EmitterBase):

    declarable: set[VarInfo]                # variables the current statement may declare

    def is_fresh(self, info: VarInfo) -> bool:
        return info in self.declarable and info not in self.vars.declared

    # -- declarations ------------------------------------------------------
    def declare(self, info: VarInfo, init: Optional[Ex] = None) -> None:
        """A local variable, with its first value when there is one."""
        self.vars.declared.add(info)
        ty = self.types.variable(info)
        name = info.cpp_name
        flag = self.vars.flags.get(info)
        if flag is not None:
            self.out.line(f"bool {flag} = false;")
        if info.needs_cell:
            start = "" if init is None else f"({self.types.convert(init, info.var).code})"
            self.out.line(f"py::Cell<{ty}> {name}{start};")
            return
        unused = slot(info.var) in (BOOL, FLOAT) and info not in self.gen.read
        mark = "[[maybe_unused]] " if unused else ""
        if init is None:
            self.out.line(f"{mark}{ty} {name}{' = 0' if ty == 'int' else needs_init(slot(info.var))};")
            return
        code = self._stored(init, self.place(info))
        if not init.raw and self._shows_type(code, ty):
            ty = "auto"
        self.out.line(f"{mark}{ty} {name} = {code};")

    def _stored(self, ex: Ex, place: Ex) -> str:
        """The code of a value for a variable."""
        code = self.types.convert(ex, place.ty).code
        return f"py::as_int({code})" if place.native and not ex.raw else code

    @staticmethod
    def _shows_type(code: str, ty: str) -> bool:
        """Does the initialiser already spell the type?"""
        starts = [f"{ty}{{", f"{ty}::make(", f"py::cast<{ty}>("]
        if ty.startswith("py::Ref<"):
            starts.append(f"py::make<{ty[8:-1]}>(")
        for start in starts:
            if code.startswith(start):
                opening, depth = start[-1], 0
                closing = {"{": "}", "(": ")"}[opening]
                for i, ch in enumerate(code[len(start) - 1:]):
                    depth += (ch == opening) - (ch == closing)
                    if depth == 0:
                        return len(start) - 1 + i == len(code) - 1
        return False

    def bind_name(self, info: VarInfo, ex: Ex, node: Optional[ast.AST] = None,
                  fresh: Optional[Fresh] = None) -> None:
        if (fresh or self.is_fresh)(info):
            self.declare(info, ex)
        else:
            place = self.place(info)
            self.out.line(f"{place.code} = {self._stored(ex, place)};")
        flag = self.vars.flags.get(info)
        if flag is not None:
            self.out.line(f"{flag} = true;")

    # -- storing -----------------------------------------------------------
    def assign_to(self, target: ast.expr, ex: Ex, fresh: Optional[Fresh] = None,
                  source: Optional[ast.AST] = None) -> None:
        """Store an evaluated value; ``source`` is the expression it came from."""
        if isinstance(target, ast.Name):
            if not isinstance(target.sym, VarInfo):
                raise self.error(f"cannot assign to '{target.id}'", target)
            self.bind_name(target.sym, ex, target, fresh)
        elif isinstance(target, ast.Attribute):
            self._store_attribute(target, ex, source)
        elif isinstance(target, ast.Subscript):
            self._store_item(target, ex, source)
        elif isinstance(target, (ast.Tuple, ast.List)):
            self._unpack(target, ex, fresh or self.is_fresh)
        else:
            raise self.error("unsupported assignment target", target)

    def _before_target(self, ex: Ex, source: Optional[ast.AST], *parts: ast.AST) -> Ex:
        """Python evaluates the value before the parts of the target."""
        if ex.code == "py::None" or (ex.raw and "(" not in ex.code):
            return ex
        effects = self.gen.effects.of(source) if source is not None else Effects(reads=True)
        if any(effects.conflicts(self.gen.effects.of(p)) for p in parts):
            return self.temp(ex, "value")
        return ex

    def _store_attribute(self, node: ast.Attribute, ex: Ex, source: Optional[ast.AST]) -> None:
        access = getattr(node, "access", None)
        sym = getattr(node, "sym", None)
        ex = self._before_target(ex, source, node.value)
        if access == "property":
            prop: PropertyInfo = sym
            if prop.setter is None and not prop.cached:
                self.out.line(f"py::throw_error<py::AttributeError>(\"property '{prop.name}' of "
                              f"'{prop.getter.cls.name}' object has no setter\");")
                return
            if prop.setter is None:
                raise self.error("assigning to a cached_property is not supported", node)
            value = self.types.convert(ex, prop.setter.params[0].info.var)
            self.out.line(f"{self.member(node.value, 'set_' + prop.name)}({value.code});")
        elif access == "dynamic":
            recv = self.types.convert(self.expr(node.value), ANY, explicit=True)
            self.out.line(f'{recv.paren(P_PRIMARY)}.setattr("{node.attr}", '
                          f"{self.types.convert(ex, ANY).code});")
        elif access in ("field", "classattr", "module") and isinstance(sym, VarInfo):
            cls = sym.owner
            if access == "field" and isinstance(cls, ClassInfo) and self._is_frozen(node):
                self.out.line("py::throw_error<py::FrozenInstanceError>"
                              f"(\"cannot assign to field '{node.attr}'\");")
                return
            if getattr(node, "of_class", False):
                self.out.line(f"{self.member(node.value, sym.cpp_name + '_set')}"
                              f"({self.types.convert(ex, sym.var).code});")
                return
            place = self.attribute_place(node)
            self.out.line(f"{place.code} = {self.types.convert(ex, sym.var).code};")
        elif access == "shared":
            self.out.line(f"{self._x_Attribute(node, None).code} = {self.types.convert(ex, sym.parts[0][1].var).code};")
        elif access == "stream":                              # sys.stdout = x
            self.out.line(f"py::sys::set_{node.attr}({self.types.convert(ex, ANY).code});")
        elif access == "stubset":
            ex = self.types.convert(ex, ex.ty, explicit=ex.raw)
            self.out.line(f"{self.receiver(node.value)}->set_{sym.cpp}({ex.code});")
        elif access == "stubattr" and not isinstance(sym, (list, StubFunc)):
            place = self._x_Attribute(node, None)
            self.out.line(f"{place.code} = {self.types.convert(ex, self.ty(node)).code};")
        else:
            raise self.error(f"cannot assign to attribute '{node.attr}'", node)

    def _is_frozen(self, node: ast.Attribute) -> bool:
        if getattr(node, "forced", False):
            return False
        cls = self.user_class(self.ty(node.value)) if not getattr(node.value, "is_self", False) \
            else self.cls_of_self()
        return cls is not None and any(
            not c.is_stub and c.is_dataclass and c.dataclass_opts.get("frozen") for c in cls.mro)

    def _store_item(self, node: ast.Subscript, ex: Ex, source: Optional[ast.AST]) -> None:
        ex = self._before_target(ex, source, node.value, node.slice)
        call = getattr(node, "op_call", None)
        base = self.ty(node.value)
        if call is not None:
            func: FuncInfo = call.func
            key_ty, value_ty = (p.info.var for p in func.params[:2])
            recv, key = self.operands([
                (node.value, lambda: self.method_receiver(node.value, func)),
                (node.slice, lambda: self.value(node.slice, key_ty))], receiver=True)
            self.out.line(f"{recv.code}{func.cpp_name}({key.code}, "
                          f"{self.types.convert(ex, value_ty).code});")
            return
        if isinstance(base, TupleT) or base is STR:
            raise self.error(f"'{'str' if base is STR else 'tuple'}' object does not support item "
                             "assignment", node)
        target = Ex(self._container(node), base)
        if isinstance(base, Con) and base.cls.elementwise:
            key = self.own(node.slice)
            key, ex = (self.types.convert(e, e.ty, explicit=True) if e.raw else e for e in (key, ex))
            self.out.line(f"{target.code}->set({key.code}, {ex.code});")
            return
        if isinstance(node.slice, ast.Slice):
            bounds = self.slice_args(node.slice)
            bounds += ["py::None"] * (3 - len(bounds))
            self.out.line(f"{target.code}.set_slice({', '.join(bounds)}, {ex.code});")
            return
        elem = self._element_type(base, ANY)
        if base is ANY:
            self.out.line(f"{target.code}.setitem({self.own(node.slice).code}, "
                          f"{self.types.convert(ex, ANY).code});")
        elif base.cls.is_ref:                                 # pygame's Vector2, Color, Rect
            ex = self.types.convert(ex, ex.ty, explicit=ex.raw)
            self.out.line(f"{target.code}->set({self._index(node.slice, base).code}, {ex.code});")
        elif base.cls.name in ("bytearray", "memoryview"):  # checks the value itself
            self.out.line(f"{target.code}.set({self._index(node.slice, base).code}, {ex.code});")
        elif self._is_dict(base) and isinstance(getattr(node.value, "sym", None), StubValue):    # os.environ
            texts = [x.code if x.ty is STR else f"py::os::env_text({self.types.convert(x, ANY, explicit=True).code})"
                     for x in (self.expr(node.slice), ex)]
            self.out.line(f"{target.code}.set({', '.join(texts)});")
        elif self._is_dict(base):
            key = self.value(node.slice, base.args[0])
            self.out.line(f"{target.code}.set({key.code}, {self.types.convert(ex, elem).code});")
        elif base.cls.name == "list" and not self._is_slice_object(node.slice):
            key = self._index(node.slice, base)
            self.out.line(f"{target.code}.set({key.code}, {self.types.convert(ex, elem).code});")
        else:
            key = self._index(node.slice, base)
            self.out.line(f"{target.code}[{key.code}] = {self.types.convert(ex, elem).code};")

    def _container(self, node: ast.Subscript) -> str:
        """``x`` of `x[key] = v` or `del x[key]`, saved first if the key could change it."""
        of = self.gen.effects.of
        if of(node.value).conflicts(of(node.slice)):
            return self.temp(self.own(node.value)).code
        return self.receiver(node.value)

    @staticmethod
    def _is_dict(t: Type) -> bool:
        return isinstance(t, Con) and any(c.name == "dict" for c in t.cls.mro)

    # -- unpacking ---------------------------------------------------------
    def element_of(self, ty: Type, node: ast.AST) -> Type:
        """What iterating a value of this type yields."""
        if ty is STR or ty is ANY:
            return ty
        if isinstance(ty, TupleT):
            first = slot(ty.elems[0]) if ty.elems else ANY
            return first if all(self.types.same(slot(e), first) for e in ty.elems) else ANY
        if isinstance(ty, Con):
            if ty.cls.name in ("range", "bytes", "bytearray", "memoryview"):
                return INT
            if ty.args:
                return slot(ty.args[0])
        found = getattr(node, "elem_ty", None)
        if found is not None:
            return slot(found)
        raise self.error(f"cannot unpack a value of type {ty!r}", node)

    def _unpack(self, target: ast.expr, ex: Ex, fresh: Fresh) -> None:
        elts = target.elts
        star = next((i for i, e in enumerate(elts) if isinstance(e, ast.Starred)), None)
        if isinstance(ex.ty, TupleT) and star is not None and len(ex.ty.elems) >= len(elts) - 1:
            self._unpack_rest(elts, star, ex, fresh)
            return
        cls = self.user_class(ex.ty)
        if cls is not None and cls.is_namedtuple and star is None \
                and len(cls.dataclass_fields) == len(elts):
            source = ex if ex.code.isidentifier() else self.temp(ex)
            for elt, param in zip(elts, cls.dataclass_fields):
                part = Ex(f"{source.code}->{param.info.cpp_name}", slot(param.info.var))
                self.assign_to(elt, part, fresh)
            return
        if not (isinstance(ex.ty, TupleT) and star is None):
            elem = self.element_of(ex.ty, target)
            ex = self.types.convert(ex, ex.ty, explicit=ex.raw)
            if star is None:
                ex = Ex(f"py::unpack<{len(elts)}>({ex.code})",
                        TupleT(tuple(Var(elem) for _ in elts)))
            else:
                after = len(elts) - star - 1
                rest = Var(Con(self._list_class(target), (Var(elem),)))
                elems = [Var(elem) for _ in range(len(elts) - 1)]
                elems.insert(star, rest)
                ex = Ex(f"{self.support('unpack_star')}<{star}, {after}>({ex.code})", TupleT(tuple(elems)))
                elts = [e.value if isinstance(e, ast.Starred) else e for e in elts]
                target = ast.copy_location(ast.Tuple(elts=elts, ctx=ast.Store()), target)
        elif len(ex.ty.elems) != len(elts):
            few = len(ex.ty.elems) < len(elts)
            text = (f"not enough values to unpack (expected {len(elts)}, got {len(ex.ty.elems)})"
                    if few else f"too many values to unpack (expected {len(elts)})")
            self.out.line(f'py::throw_error<py::ValueError>("{text}");')
            return
        names = self._binding_names(target, ex.ty, fresh)
        if names is not None:
            mark = "" if any(i in self.gen.read for i, _ in names) else "[[maybe_unused]] "
            self.vars.declared.update(i for i, _ in names)
            self.out.line(f"{mark}auto [{', '.join(n for _, n in names)}] = {ex.code};")
            return
        source = ex if ex.code.isidentifier() else self.temp(ex)
        for i, (elt, ty) in enumerate(zip(elts, ex.ty.elems)):
            self.assign_to(elt, Ex(f"py::get<{i}>({source.code})", slot(ty)), fresh)

    def _unpack_rest(self, elts: list[ast.expr], star: int, ex: Ex, fresh: Fresh) -> None:
        """first, *rest = (1, 2, 3): a tuple of known length."""
        source = ex if ex.code.isidentifier() else self.temp(ex)
        parts = [Ex(f"py::get<{i}>({source.code})", slot(e)) for i, e in enumerate(ex.ty.elems)]
        after = len(elts) - star - 1
        middle = parts[star:len(parts) - after]
        for elt, part in zip(elts[:star], parts):
            self.assign_to(elt, part, fresh)
        rest = self.ty(elts[star].value)
        if not isinstance(rest, Con):
            raise self.error("internal: the starred target is not a list", elts[star])
        items = ", ".join(self.types.convert(m, rest.args[0]).code for m in middle)
        name = self.types.cpp(rest)
        self.assign_to(elts[star].value, Ex(f"{name}{{{items}}}" if items else f"{name}::make()",
                                            rest), fresh)
        for elt, part in zip(elts[star + 1:], parts[len(parts) - after:]):
            self.assign_to(elt, part, fresh)

    # -- assignment statements ---------------------------------------------
    def _s_Assign(self, node: ast.Assign) -> None:
        value, targets = node.value, node.targets
        if len(targets) == 1:
            target = targets[0]
            if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) \
                    and len(target.elts) == len(value.elts) and not any(
                        isinstance(e, ast.Starred) for e in [*target.elts, *value.elts]):
                self._parallel(target.elts, value.elts)
                return
            if isinstance(value, (ast.ListComp, ast.SetComp, ast.DictComp)) \
                    and isinstance(target, ast.Name) and self.is_fresh(target.sym) \
                    and not target.sym.needs_cell and target.sym not in self.vars.flags \
                    and self.types.same(slot(target.sym.var), self.ty(value)):
                self.vars.declared.add(target.sym)
                self.fill(value, target.sym.cpp_name, self.ty(value))
                return
            self.assign_to(target, self._for_target(value, target), source=value)
            return
        self._chain(targets, value)

    def _for_target(self, value: ast.expr, target: ast.expr) -> Ex:
        if isinstance(target, ast.Name) and isinstance(target.sym, VarInfo):
            return self.expr(value, target.sym.var)
        if isinstance(target, (ast.Tuple, ast.List)):
            return self.expr(value)
        return self.expr(value, getattr(target, "ty", None))

    def _chain(self, targets: list[ast.expr], value: ast.expr) -> None:
        """a = b = value"""
        ex = self._for_target(value, targets[0])
        if not isinstance(value, ast.Constant):
            first = targets[0]
            simple = (isinstance(first, ast.Name) and not first.sym.needs_cell
                      and self.types.same(slot(first.sym.var), ex.ty) and not ex.void
                      and (first.sym in self.gen.native) is ex.native)
            if simple:
                self.assign_to(first, ex, source=value)
                ex, targets = Ex(first.sym.cpp_name if first.sym.kind != "global"
                                 else self.place(first.sym).code, ex.ty, raw=ex.native, native=ex.native), targets[1:]
            else:
                ex = self.temp(ex, "value")
        for target in targets:
            self.assign_to(target, ex)

    def _parallel(self, targets: list[ast.expr], values: list[ast.expr]) -> None:
        """a, b = x, y without building a tuple."""
        if self._swap(targets, values):
            return
        of = self.gen.effects.of
        late: set[int] = set()              # values that must be read before any store
        for j, value in enumerate(values):
            for target in targets[:j]:
                names = set(target_names(target))
                stores = not isinstance(target, ast.Name) or any(
                    n.kind == "global" or n.captured for n in names)
                if names & of(value).uses or (stores and of(value).reads) \
                        or any(n.kind == "global" and self._mentions(value, n) for n in names):
                    late.add(j)
        for i in range(len(values)):
            if i not in late and any(of(values[i]).conflicts(of(values[j]))
                                     for j in range(i + 1, len(values))
                                     if j in late or not isinstance(targets[i], ast.Name)):
                late.add(i)
        done: dict[int, Ex] = {}
        for i in sorted(late):
            ex = self._for_target(values[i], targets[i])
            done[i] = ex if ex.raw and not ex.native else self.temp(ex)
        for i, (target, value) in enumerate(zip(targets, values)):
            ex = done.get(i) or self._for_target(value, target)
            self.assign_to(target, ex, source=None if i in done else value)

    @staticmethod
    def _mentions(value: ast.expr, info: VarInfo) -> bool:
        return any(getattr(n, "sym", None) is info for n in ast.walk(value))

    def _swap(self, targets: list[ast.expr], values: list[ast.expr]) -> bool:
        """a, b = b, a for places C++ can take a reference to."""
        if len(targets) != 2 or ast.dump(targets[0]).replace("Store()", "Load()") != ast.dump(
                values[1]) or ast.dump(targets[1]).replace("Store()", "Load()") != ast.dump(values[0]):
            return False
        for target in targets:
            if isinstance(target, ast.Name):
                if self.is_fresh(target.sym) or target.sym in self.vars.flags:
                    return False
            elif isinstance(target, ast.Subscript):
                base = self.ty(target.value)
                if not isinstance(base, Con) or base.cls.name != "list" \
                        or isinstance(target.slice, ast.Slice) or self.gen.effects.of(target).writes:
                    return False
            else:
                return False

        def place(node: ast.expr) -> Ex:
            if isinstance(node, ast.Name):
                return self.place(node.sym)
            base = self.ty(node.value)
            return Ex(f"{self.receiver(node.value)}[{self._index(node.slice, base).code}]",
                      slot(base.args[0]))

        a, b = place(targets[0]), place(targets[1])
        if not self.types.same(a.ty, b.ty) or a.native is not b.native:
            return False
        self.out.line(f"std::swap({a.code}, {b.code});")
        return True

    def _s_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is None:
            return
        plain = ast.copy_location(ast.Assign(targets=[node.target], value=node.value), node)
        self._s_Assign(plain)

    # -- augmented assignment ----------------------------------------------
    def _s_AugAssign(self, node: ast.AugAssign) -> None:
        target = node.target
        call = getattr(node, "op_call", None)
        if isinstance(target, ast.Name):
            info = target.sym
            if info in self.vars.flags:
                self.read_var(info)
            self._augment(node, self.place(info), target, call)
        elif isinstance(target, ast.Attribute):
            self._augment_attribute(node, target, call)
        else:
            self._augment_item(node, target, call)

    def _is_plain(self, node: ast.expr) -> bool:
        """A constant, a variable or a field: free to read again."""
        return isinstance(node, (ast.Constant, ast.Name)) or getattr(node, "is_self", False) or \
            isinstance(node, ast.Attribute) and node.access == "field" and self._is_plain(node.value)

    def _stable(self, node: ast.expr, *between: ast.AST) -> ast.expr:
        """A version of ``node`` that can be evaluated twice, also after ``between``."""
        of = self.gen.effects.of
        if self._is_plain(node) and not any(of(node).disturbed_by(of(b)) for b in between):
            return node
        ex = self.temp(self.own(node))
        info = VarInfo(ex.code, ex.code, "local", Var(ex.ty), self.func or self.module,
                       assign_count=1)
        self.vars.declared.add(info)
        name = ast.copy_location(ast.Name(id=ex.code, ctx=ast.Load()), node)
        name.sym, name.ty, name.is_self = info, ex.ty, False
        return name

    def _updated(self, node: ast.AugAssign, old: Ex, target: ast.expr, call) -> Ex:
        """The value to store for ``old OP= value``; a list and the like is changed in place."""
        of = self.gen.effects.of
        sign = "" if call is not None else self._in_place_sign(node.op, old.ty, self.ty(node.value))
        if sign and (old.ty is ANY or isinstance(old.ty, Con)):
            old = self.temp(old)
            self._change(node, old, sign)
            return old
        if of(node.target).conflicts(of(node.value)):         # read before the right side
            old = self.temp(old)
        return self._combined(node, old, target, call)

    def _change(self, node: ast.AugAssign, place: Ex, sign: str) -> None:
        value = self._increment(node, place.ty).code
        if sign.startswith("py::"):
            self.out.line(f"{sign}{place.code}, {value});")
        else:
            self.out.line(f"{place.paren(P_PRIMARY)} {sign} {value};")

    def _increment(self, node: ast.AugAssign, place: Type) -> Ex:
        """The right side of a C++ ``place += value``."""
        value = self.own(node.value)
        if place in (FLOAT, INT, ANY):
            return self.types.convert(value, place)
        if self.ty(node.value) is STR and isinstance(node.value, ast.Constant):
            return Ex(f"py::Str({value.code})", STR)          # `items += "ab"`
        return value

    def _augment_attribute(self, node: ast.AugAssign, target: ast.Attribute, call) -> None:
        of = self.gen.effects.of
        if target.access == "field" and self._is_frozen(target) or target.access in (
                "property", "dynamic", "stubset") or call is not None or getattr(target, "of_class", False) \
                or of(target.value).writes or of(target).conflicts(of(node.value)):
            target = ast.copy_location(ast.Attribute(self._stable(target.value, node.value), target.attr,
                                                     target.ctx), target)
            for name in ("access", "sym", "ty", "of_class"):
                setattr(target, name, getattr(node.target, name, None))
            self.assign_to(target, self._updated(node, self.expr(target), target, call),
                           source=node.value)
            return
        self._augment(node, self.attribute_place(target, change=True), target, None)

    def _augment_item(self, node: ast.AugAssign, target: ast.Subscript, call) -> None:
        base = self.ty(target.value)
        user = getattr(target, "op_call", None) or getattr(target, "load_call", None)
        plain = isinstance(base, Con) and user is None and not isinstance(target.slice, ast.Slice) \
            and base.cls.name not in ("bytearray", "memoryview") \
            and not base.cls.is_ref                           # its items are no places in memory
        elem = self._element_type(base, ANY) if plain else ANY
        value_ty = self.ty(node.value)
        of = self.gen.effects.of
        early = of(target).conflicts(of(node.value)) \
            or of(target.slice).writes or of(target.value).disturbed_by(of(node.value))
        if plain and call is None and not early and self._in_place_sign(node.op, elem, value_ty):
            place = self._x_Subscript(target, None)
            if self._may_count(base) and place.code.endswith("]"):
                key = self.value(target.slice, base.args[0])
                place = Ex(f"{self.receiver(target.value)}.ref({key.code})", elem)
            self._augment(node, place, target, None)
            return
        base_node = self._stable(target.value, target.slice, node.value)
        stable = ast.copy_location(ast.Subscript(base_node, self._stable(target.slice, node.value),
                                                 target.ctx), target)
        stable.op_call = getattr(target, "load_call", None)
        stable.ty = getattr(target, "ty", elem)
        value = self._updated(node, self._x_Subscript(stable, None), target, call)
        stable.op_call = getattr(target, "op_call", None)
        self.assign_to(stable, value, source=node.value)

    def _may_count(self, base: Type) -> bool:
        """Can this dict be a Counter, whose missing keys count as 0?"""
        if not self._is_dict(base):
            return False
        return base.cls.name == "Counter" or base.cls.name == "dict" \
            and "Counter" in self.gen.identifiers and slot(base.args[1]) is INT

    def _in_place_sign(self, op: ast.operator, place: Type, value: Type) -> str:
        """The C++ compound operator that does the same (or the start of a call), or ''."""
        sign = _IN_PLACE.get(type(op), "")
        kind = type(op)
        if place is ANY and kind in _IN_PLACE_CALLS:
            return f"py::inplace_binop(py::BinOp::{_IN_PLACE_CALLS[kind]}, "
        if kind is ast.Div and not (isinstance(place, Con) and place.cls.is_ref):
            return ""                                         # 7 /= 2 makes an int a float
        if place is INT:
            return sign if kind in (ast.Add, ast.Sub, ast.Mult) and value in (INT, BOOL) else ""
        if place is FLOAT:
            return sign if kind in (ast.Add, ast.Sub, ast.Mult) and value in (INT, FLOAT, BOOL) \
                else ""
        if place is STR:
            return sign if kind is ast.Add and value is STR else ""
        if place is ANY:
            return sign
        if isinstance(place, Con):
            name = place.cls.name
            if name in ("list", "deque", "bytearray"):
                return sign if kind in (ast.Add, ast.Mult) else ""
            if name == "bytes":
                return sign if kind is ast.Add else ""
            if name in ("set", "dict", "defaultdict", "Counter", "OrderedDict"):
                return sign
            if find_stub_method(place.cls, _CHANGES.get(kind, "")) is not None:
                if value is ANY:
                    return f"py::inplace_object(py::BinOp::{_BINOPS[kind]}, "
                return "py::ifloordiv(" if kind is ast.FloorDiv else sign
        return ""

    def _augment(self, node: ast.AugAssign, place: Ex, target: ast.expr, call) -> None:
        if getattr(node, "native", False):
            sign = NATIVE[type(node.op)][0]
            self.out.line(f"{place.code} {sign}= {self.expr(node.value).code};")
            return
        value_ty = self.ty(node.value)
        sign = "" if call is not None else self._in_place_sign(node.op, place.ty, value_ty)
        of = self.gen.effects.of
        reads_early = of(target).conflicts(of(node.value))
        if sign and not reads_early and not place.native:
            self._change(node, place, sign)
            return
        combined = self._updated(node, place, target, call)
        self.out.line(f"{place.code} = {self._stored(combined, place)};")

    def _combined(self, node: ast.AugAssign, old: Ex, target: ast.expr, call) -> Ex:
        """The value of ``old OP value``."""
        if call is not None:
            func: FuncInfo = call.func
            value = self.value(node.value, func.params[0].info.var) if not call.reflected else None
            if value is None:
                recv = self.method_receiver(node.value, func)
                arg = self.types.convert(old, func.params[0].info.var)
                return self.call_result(f"{recv.code}{func.cpp_name}({arg.code})", func)
            return self.call_result(f"{old.paren(P_PRIMARY)}->{func.cpp_name}({value.code})", func)
        value = self.own(node.value)
        if getattr(node, "dynamic", False):
            old = self.types.convert(old, ANY, explicit=True)
            value = self.types.convert(value, ANY, explicit=True)
        ty = self.aug_result(node, old.ty, value.ty)
        plain = is_number(node.value) and old.ty is FLOAT
        return self.binary(node.op, old, value, ty, plain)

    def aug_result(self, node: ast.AugAssign, left: Type, right: Type) -> Type:
        found = getattr(node, "result_ty", None)
        if found is not None:
            return type_of(found)
        numbers = (INT, FLOAT, BOOL)
        if left in numbers and right in numbers:
            if isinstance(node.op, ast.Div) or FLOAT in (left, right):
                return FLOAT
            if isinstance(node.op, ast.Pow):
                value = node.value
                return INT if isinstance(value, ast.Constant) else ANY
            return INT
        if left is STR and isinstance(node.op, (ast.Add, ast.Mult, ast.Mod)):
            return STR
        return left if isinstance(left, Con) else ANY

    # -- del ---------------------------------------------------------------
    def _s_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            if isinstance(target, ast.Name):
                self._delete_name(target)
            elif isinstance(target, ast.Subscript):
                self._delete_item(target)
            elif isinstance(target, (ast.Tuple, ast.List)):
                self._s_Delete(ast.copy_location(ast.Delete(targets=target.elts), target))
            else:
                raise self.error("deleting an attribute is not supported", target)

    def _delete_name(self, target: ast.Name) -> None:
        info: VarInfo = target.sym
        if info in self.vars.flags:
            self.read_var(info)
        place = self.place(info)
        if place.ty not in (INT, FLOAT, BOOL):
            self.out.line(f"{place.code} = {self.types.cpp(place.ty)}();")
        flag = self.vars.flags.get(info)
        if flag is not None:
            self.out.line(f"{flag} = false;")

    def _delete_item(self, target: ast.Subscript) -> None:
        call = getattr(target, "op_call", None)
        base = self.ty(target.value)
        if call is not None:
            self.out.line(f"{self.dunder(call.func, target.value, [target.slice], target).code};")
            return
        recv = self._container(target)
        if isinstance(target.slice, ast.Slice):
            self.out.line(f"{recv}.del_slice({', '.join(self.slice_args(target.slice))});")
        elif base is ANY:
            self.out.line(f"{recv}.delitem({self.own(target.slice).code});")
        else:
            self.out.line(f"{recv}.del_({self._index(target.slice, base).code});")


__all__ = ["AssignMixin", "NONE", "InstT", "TypeLike", "cpp_ident"]
