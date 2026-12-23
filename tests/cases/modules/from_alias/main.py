from helpers import DEFAULTS as SETTINGS
from helpers import clamp as limit
from helpers import join
from shapes_lib import solids as s
from shapes_lib.solids import LIMIT, Box as Crate, biggest
import shapes_lib.solids

print([limit(v) for v in [-5, 3, 30]])
print([limit(v, **SETTINGS) for v in [-5, 3, 30]])
boxes = [Crate(1, 2, 3), Crate(4, 4, 4), s.Box(5, 5, 5)]
print([b.volume() for b in boxes])
print(biggest(boxes).dims, s.biggest(boxes[:2]).volume())
print(join([str(b.volume()) for b in boxes if b.volume() > LIMIT] or ["none"]))
print(shapes_lib.solids.Box is Crate, shapes_lib.solids.LIMIT)
SETTINGS["low"] = 5
print(limit(0, **SETTINGS))
