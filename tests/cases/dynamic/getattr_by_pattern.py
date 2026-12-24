import json
class Node:
    def __init__(self, *kids): self.kids = kids
class Num(Node):
    def __init__(self, v): super().__init__(); self.v = v
class Add(Node): pass
class Neg(Node): pass
class Visitor:
    def __init__(self): self.log: list[str] = []; self.count: dict[str, int] = {}
    def visit(self, node):
        name = "visit_" + type(node).__name__
        self.count[name] = self.count.get(name, 0) + 1
        return getattr(self, name, self.generic)(node)
    def generic(self, node): self.log.append(f"generic {type(node).__name__}"); return [self.visit(k) for k in node.kids]
class Eval(Visitor):
    visit_total = 0
    def visit_Num(self, node): return node.v
    def visit_Add(self, node): self.log.append("add"); return sum(self.visit(k) for k in node.kids)
class Show(Visitor):
    def visit_Num(self, node): return str(node.v)
    def visit_Add(self, node): return "(" + " + ".join(map(self.visit, node.kids)) + ")"
    def visit_Neg(self, node): return "-" + self.visit(node.kids[0])
tree = Add(Num(1), Add(Num(2), Num(3)), Neg(Num(4)))
e, s = Eval(), Show(); print(s.visit(tree), s.count, s.log)
try: print(e.visit(tree))
except TypeError as x: print("TypeError", x, e.log, e.count)
class Shell:
    prompt = "> "
    def __init__(self): self.vars: dict[str, int] = {"a": 1}; self.done = False; self.x_get = 5
    def do_set(self, name, value): self.vars[name] = int(value); return name
    def do_get(self, name): return self.vars.get(name, 0)
    def do_quit(self): self.done = True
    def help_set(self): return "set NAME VALUE"
    def run(self, line):
        cmd, *args = line.split()
        if not hasattr(self, f"do_{cmd}"): return f"unknown {cmd}"
        try: return getattr(self, "do_%s" % cmd)(*args)
        except TypeError as x: return str(x)
    def help(self, cmd): h = getattr(self, "help_{}".format(cmd), None); return h() if h else "no help"
sh = Shell(); print([sh.run(l) for l in ("set b 7", "get b", "get zz", "nope 1", "get", "vars")], sh.vars, sh.done, sh.run("quit"), sh.done, sh.help("set"), sh.help("get"))
which = "vars" if len(sh.vars) == 2 else "prompt"; print(getattr(sh, which), json.dumps(getattr(sh, which)))
kind = "get"
for kind in ("set", "get"): print(callable(getattr(sh, "do_" + kind)), getattr(sh, "x_" + kind, None))
def attr(o, key="do" + "ne"): return getattr(o, key)
print(attr(sh), attr(sh, "vars"), attr(sh, "prompt"))
