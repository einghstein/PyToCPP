"""graphlib and colorsys."""
from __future__ import annotations

import colorsys
from graphlib import CycleError, TopologicalSorter

needs = {"cake": {"batter", "oven"}, "batter": {"eggs", "flour"}, "oven": set(), "icing": {"sugar"}}
order = list(TopologicalSorter(needs).static_order())
print(sorted(order), all(order.index(a) < order.index(b) for b, before in needs.items() for a in before))
print(list(TopologicalSorter({3: [2], 2: [1]}).static_order()))

sorter: TopologicalSorter[str] = TopologicalSorter()
sorter.add("d", "b", "c")
sorter.add("b", "a")
sorter.add("c", "a")
sorter.prepare()
step = 0
while sorter.is_active():
    ready = sorter.get_ready()
    step += 1
    print(step, sorted(ready), sorter.get_ready())
    sorter.done(*ready)
print(bool(sorter))

try:
    list(TopologicalSorter({"a": ["b"], "b": ["c"], "c": ["a"]}).static_order())
except CycleError as e:
    print(e.args[0], len(e.args[1]), e.args[1][0] == e.args[1][-1])
for wrong in range(4):
    s = TopologicalSorter({1: [2]})
    try:
        if wrong == 0:
            s.get_ready()
        elif wrong == 1:
            s.prepare()
            s.done(1)
        elif wrong == 2:
            s.prepare()
            s.done(9)
        else:
            s.prepare()
            s.add(5)
    except ValueError as e:
        print("ValueError", e)

for r, g, b in ((0.2, 0.4, 0.4), (1.0, 0.0, 0.0), (0.5, 0.5, 0.5), (0.1, 0.9, 0.3), (0.0, 0.0, 0.0)):
    h, s1, v = colorsys.rgb_to_hsv(r, g, b)
    h2, l, s2 = colorsys.rgb_to_hls(r, g, b)
    y, i, q = colorsys.rgb_to_yiq(r, g, b)
    print(f"{h:.6f} {s1:.6f} {v:.6f} | {h2:.6f} {l:.6f} {s2:.6f} | {y:.6f} {i:.6f} {q:.6f}")
    print([round(x, 9) for x in colorsys.hsv_to_rgb(h, s1, v)], [round(x, 9) for x in colorsys.hls_to_rgb(h2, l, s2)],
          [round(x, 6) for x in colorsys.yiq_to_rgb(y, i, q)])
