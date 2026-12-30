"""np.mgrid, np.r_, np.add.at and the like, .npy files and text files."""
import io
import os
import tempfile
from pathlib import Path
import numpy as np


def show(label, f):
    try:
        x = f()
        print(label, repr(x), getattr(x, "dtype", ""), getattr(x, "shape", ""))
    except Exception as e:
        print(label, type(e).__name__, e)


a = np.arange(6).reshape(2, 3)
show("mgrid", lambda: np.mgrid[0:2, 0:3])
show("mgrid 1", lambda: np.mgrid[2:9:3])
show("mgrid f", lambda: np.mgrid[0:1:0.25, 0:2])
y, x = np.mgrid[0:2, 0:3]
print(y, x, (x * y).sum())
show("ogrid", lambda: np.ogrid[0:2, 0:3])
oy, ox = np.ogrid[-1:2, -1:2]
print(ox ** 2 + oy ** 2 <= 1)
show("r_", lambda: np.r_[1:4, 7, [8, 9]])
show("r_ f", lambda: np.r_[0.5, 0:3])
show("r_ 2", lambda: np.r_[a, a])
show("c_", lambda: np.c_[[1, 2], [3.5, 4]])
show("c_ 2", lambda: np.c_[a, [7, 8]])
show("c_ 1", lambda: np.c_[np.arange(3)])
def at(kind, target, where, what):
    if kind == "add":
        np.add.at(target, where, what)
    elif kind == "subtract":
        np.subtract.at(target, where, what)
    elif kind == "multiply":
        np.multiply.at(target, where, what)
    else:
        np.maximum.at(target, where, what)
    return target
show("add.at", lambda: at("add", np.zeros(4), [0, 1, 1, 3], 1))
show("add.at v", lambda: at("add", np.zeros(4), np.array([0, 1, 1, 3]), [1, 2, 3, 4]))
show("add.at 2d", lambda: at("add", np.zeros((2, 2), dtype=int), ([0, 0, 1], [1, 1, 0]), 1))
show("add.at slice", lambda: at("add", np.zeros((2, 2)), slice(0, 1), 5))
show("subtract.at", lambda: at("subtract", np.zeros(3), [2, 2], 1.5))
show("multiply.at", lambda: at("multiply", np.ones(3), [2, 2], 3))
show("maximum.at", lambda: at("maximum", np.zeros(3), [0, 0, 1], [3, 1, 2]))
show("add.at e", lambda: at("add", np.zeros(3, dtype=int), [0], [0]))
show("add.at i", lambda: at("add", np.zeros(3), [5], 1))
show("reduce", lambda: (np.add.reduce([1, 2, 3]), np.multiply.reduce([[1, 2], [3, 4]]), np.maximum.reduce(a, axis=1), np.minimum.reduce(a), np.logical_and.reduce([True, False]), np.logical_or.reduce(a > 4)))
show("accumulate", lambda: (np.add.accumulate([1, 2, 3]), np.multiply.accumulate([1, 2, 3]), np.maximum.accumulate([1, 3, 2, 5]), np.minimum.accumulate([[3.0, np.nan], [2, 1]]), np.maximum.accumulate(a[:, ::-1], axis=1)))
show("outer", lambda: (np.multiply.outer([1, 2], [3, 4]), np.subtract.outer([1, 2], [0.5, 1]), np.add.outer([1], a).shape, np.maximum.outer([1, 5], [3, 4])))
def out_of(shape, kind):
    c = np.zeros(shape, dtype=kind)
    d = np.add(a, 1, out=c)
    print(d is c, end=" ")
    np.multiply(c, 2, out=c)
    return c
show("out", lambda: out_of((2, 3), float))
show("out int", lambda: out_of((2, 3), int))
show("out shape", lambda: out_of((3, 3), int))
show("out big", lambda: out_of((2, 2, 3), int))
show("out small", lambda: out_of((3,), int))
try:
    np.divide(a, 2, out=np.zeros((2, 3), dtype=int))
except TypeError as e:
    print(e)

folder = tempfile.mkdtemp()
name = os.path.join(folder, "data")
for x in (a, a.T, a / 3, np.array([True, False]), np.float32(2.5), np.zeros((0, 3)), np.arange(3, dtype=np.uint8)):
    np.save(name, x)
    data = Path(name + ".npy").read_bytes()
    back = np.load(name + ".npy")
    print(len(data), data[:10], back.dtype, back.shape, np.array_equal(back, x))
buffer = io.BytesIO()
np.save(buffer, a)
buffer.seek(0)
show("BytesIO", lambda: np.load(buffer))
show("load nothing", lambda: np.load("nope.npy"))
show("loadtxt nothing", lambda: np.loadtxt("nope.txt"))
text = Path(folder) / "t.txt"
np.savetxt(text, a)
print(text.read_text())
show("loadtxt", lambda: np.loadtxt(text))
np.savetxt(text, a / 3, fmt="%.3f", delimiter=",", header="one,two,three\nx", footer="end")
print(text.read_text())
show("loadtxt ,", lambda: np.loadtxt(text, delimiter=","))
np.savetxt(str(text), a, fmt="%d", delimiter=";", comments="")
print(text.read_text())
np.savetxt(text, np.arange(3), fmt="%d")
print(repr(text.read_text()))
np.savetxt(text, a, fmt=["%d", "%.2f", "%e"])
print(repr(text.read_text()))
np.savetxt(text, a, fmt="%d %d -> %d")
print(repr(text.read_text()))
def reading(s, **options):
    return s
show("StringIO", lambda: np.loadtxt(io.StringIO("1 2\n3 4")))
show("one", lambda: np.loadtxt(io.StringIO("5")))
show("row", lambda: np.loadtxt(io.StringIO("5 6 7")))
show("column", lambda: np.loadtxt(io.StringIO("5\n6"), ndmin=2))
show("row 2", lambda: np.loadtxt(io.StringIO("5 6"), ndmin=2))
show("int", lambda: np.loadtxt(io.StringIO("1 2\n3 4"), dtype=int, usecols=1))
show("cols", lambda: np.loadtxt(io.StringIO("1 2 3\n3 4 5"), usecols=(0, 2), unpack=True))
show("skip", lambda: np.loadtxt(io.StringIO("a,b\n1,2 # c\n\n3,4\n"), delimiter=",", skiprows=1))
show("max", lambda: np.loadtxt(io.StringIO("1 2\n3 4\n5 6"), max_rows=2))
show("ragged", lambda: np.loadtxt(io.StringIO("1,2\n3"), delimiter=","))
show("word", lambda: np.loadtxt(io.StringIO("1,a"), delimiter=","))
show("bool", lambda: np.loadtxt(["1 2", "3 4"], dtype=np.float32))
xs, ys = np.loadtxt(io.StringIO("1 2\n3 4"), unpack=True)
print(xs, ys)
