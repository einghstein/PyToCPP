"""The complete emitter: every aspect of code generation in one object."""
from __future__ import annotations

from typing import Optional

from ..model import ClassInfo, FuncInfo, ModuleInfo
from .analysis import Placement
from .assign import AssignMixin
from .bridges import BridgeMixin
from .calls import CallMixin
from .classes import ClassMixin
from .closures import ClosureMixin
from .context import Generator, Names
from .exprs import ExpressionMixin
from .flow import FlowMixin
from .functions import FunctionMixin
from .specials import SpecialMixin
from .statements import StatementMixin


class Emitter(ExpressionMixin, CallMixin, SpecialMixin, ClosureMixin, AssignMixin, StatementMixin,
              FlowMixin, FunctionMixin, BridgeMixin, ClassMixin):
    """Emits code for one function, or for a module's top level when ``func`` is None."""

    def __init__(self, gen: Generator, module: ModuleInfo, func: Optional[FuncInfo] = None,
                 cls: Optional[ClassInfo] = None, names: Optional[Names] = None,
                 self_expr: str = "this") -> None:
        super().__init__(gen, module, func, cls, names or gen.names(), self_expr)
        self.placement = Placement([], [], lambda v: False)
        self.declarable = set()
        self.walrus = set()
        self.last_line = 0
        self.reraise = None
