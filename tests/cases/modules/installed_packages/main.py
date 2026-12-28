"""Importing packages from a site-packages folder: only the parts in use are translated."""
import tidy
from tidy import Box, make_label, stats
from tidy.optional import describe
from oddities import VERSION, shout
import single_file
from old_habits import find_words, pick

print(tidy.__version__, make_label("a  b"), VERSION, shout("hey"))
box = Box([3, 1, 2])
box.add(5)
print(box, len(box), box.biggest(), sorted(box))
print(stats.mean([1, 2, 4]), stats.spread(box))
print(describe(3), describe("x"))
print(single_file.twice(21), single_file.COLORS["red"])
try:
    print(tidy.load_yaml("a: 1"))
except ModuleNotFoundError as e:
    print(type(e).__name__, e)
print([tidy.visit(n) for n in ("num", "text", "other")])
print(find_words("one, two"), pick("inside"), pick("other"))
