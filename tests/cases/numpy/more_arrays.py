"""Functions for pictures, signals, statistics, choosing and putting, with their errors."""
import numpy as np

np.set_printoptions(precision=6, suppress=True)


def show(name, f):
    try:
        print(name, f())
    except (ValueError, TypeError, IndexError, KeyError) as e:
        print(name, type(e).__name__, e)


a = np.arange(24.0).reshape(4, 6) ** 1.5
i3 = np.array([[3, 1, 2], [9, 7, 8]])

# slopes
gy, gx = np.gradient(a)
print(gy, gx)
gy, gx = np.gradient(a, 0.5, [0, 1, 3, 4, 7, 9], edge_order=2)
print(gy, gx)
g0, g1, g2 = np.gradient(np.arange(27).reshape(3, 3, 3) ** 2)
print(g0[0], g1[1], g2[2])
show("g1", lambda: np.gradient(np.array([1.0, 4, 9, 16, 25]), edge_order=2))
show("g2", lambda: np.gradient([1, 4, 9], [0, 1, 3]))
show("g3", lambda: np.gradient(np.ones(3, np.float32)).dtype)
show("g4", lambda: np.gradient([1.0, 2, 3], [0, 1]))
show("g5", lambda: np.gradient([1.0, 2], edge_order=2))
show("g6", lambda: np.gradient([1.0, 2, 4], edge_order=3))
show("g7", lambda: np.gradient(a, 1.0, 2.0, 3.0))
show("g8", lambda: np.gradient(a, axis=5))

# einsum with ...
t = np.arange(24).reshape(2, 3, 4)
show("e1", lambda: np.einsum("...ij->...ji", t).shape)
show("e2", lambda: np.einsum("...i,i->...", t, [1, 2, 3, 4]))
show("e3", lambda: np.einsum("i...,i...", i3, i3))
show("e4", lambda: np.einsum("...ij,...jk->...ik", t, np.ones((4, 2), int)))
show("e5", lambda: np.einsum("...i->i", t))
show("e6", lambda: np.einsum("..i->i", t))
show("e7", lambda: np.einsum("...", i3))

# windows and padding
w = np.lib.stride_tricks.sliding_window_view(np.arange(6), 3)
print(w, w.mean(axis=-1), np.lib.stride_tricks.sliding_window_view(i3, (2, 2)).shape)
show("w1", lambda: np.lib.stride_tricks.sliding_window_view(np.arange(3), 4))
show("w2", lambda: np.lib.stride_tricks.sliding_window_view(i3, 2))
show("w3", lambda: np.lib.stride_tricks.sliding_window_view(i3, 2, axis=1))
for mode in ("reflect", "symmetric", "wrap", "edge", "mean", "maximum", "minimum", "linear_ramp", "foo"):
    show(mode, lambda: np.pad(i3, ((1, 2), (2, 1)), mode=mode))
show("pad1", lambda: np.pad([1, 2, 3], 7, mode="reflect"))
show("pad2", lambda: np.pad([1, 2, 3], (1, 2), constant_values=(8, 9)))
show("pad3", lambda: np.pad(np.zeros(0), 1, mode="edge"))
show("pad4", lambda: np.pad([1.0, 2.0], (2, 3), mode="linear_ramp", end_values=(5, -4)))

# statistics
b = a.copy()
b[1, 2] = np.nan
show("nm", lambda: np.nanmedian(b, axis=0))
show("nq", lambda: np.nanquantile(b, [0.25, 0.5], axis=1))
show("np", lambda: np.nanpercentile(b, 30))
show("ns", lambda: (np.nansum(b, axis=1, keepdims=True), np.nanmean(b, axis=0, keepdims=True), np.nanstd(b, axis=1, keepdims=True)))
data = np.array([3, 1, 4, 1, 5, 9, 2, 6])
for method in ("linear", "lower", "higher", "nearest", "midpoint", "hazen", "weibull", "median_unbiased", "normal_unbiased", "interpolated_inverted_cdf"):
    show(method, lambda: np.percentile(data, [0, 10, 33, 50, 99, 100], method=method))
show("pk", lambda: np.percentile(a, 40, axis=1, keepdims=True))
show("pb", lambda: np.percentile(data, 50, method="foo"))
show("avg", lambda: np.average(a, axis=0, weights=[1, 2, 3, 4], returned=True))
show("max", lambda: (np.max(data, initial=20), np.min(i3, axis=0, initial=5), np.max(np.zeros(0), initial=-1)))
show("h1", lambda: np.histogram(data, bins=4, density=True))
show("h2", lambda: np.histogram(data, bins=[0, 3, 6, 9], weights=np.arange(8) / 2))
show("h3", lambda: np.histogram(data, 3, weights=np.arange(8)))
show("h4", lambda: np.histogram2d([1, 2, 2, 3.5], [0, 1, 1, 2], bins=(3, [0, 1, 2])))
show("h5", lambda: np.histogram2d([1, 2, 2, 3.5], [0, 1, 1, 2], bins=2, density=True)[0])
show("h6", lambda: np.histogram2d([1, 2], [0, 1, 1]))
show("h7", lambda: np.histogram_bin_edges(data, 4))
show("cs", lambda: (np.cumulative_sum(data, include_initial=True), np.cumulative_prod(i3, axis=1)))
show("dg", lambda: (np.digitize([0.5, 1, 2, 3, 4], [3, 2, 1]), np.digitize([1, 2, 3], [3, 2, 1], right=True)))
show("d2", lambda: np.digitize([1, 2], [1, 3, 2]))
rows = np.array([[2, 1], [1, 5], [2, 1], [0, 9]])
show("u1", lambda: np.unique(rows, axis=0))
show("u2", lambda: np.unique(rows, axis=0, return_index=True))
show("u3", lambda: np.unique(rows, axis=0, return_counts=True))
show("u4", lambda: np.unique([3, 1, 3, 2], True, True))
show("u5", lambda: np.unique([3, 1, 3, 2], return_index=True, return_counts=True))
show("u6", lambda: np.unique([3, 1, 3, 2], return_inverse=True, return_counts=True))
show("u7", lambda: np.unique([3, 1, 3, 2], return_index=True, return_inverse=True, return_counts=True))
show("u8", lambda: np.unique(rows, axis=1))
show("u9", lambda: np.unique(rows, axis=2))

# signals
for size in (0, 1, 2, 7):
    print(np.hanning(size), np.hamming(size), np.blackman(size).round(9), np.bartlett(size))
show("sinc", lambda: (np.sinc([0, 0.5, 1, -2.5]), np.sinc(0)))
show("cor", lambda: (np.correlate([1, 2, 3], [0, 1, 0.5]), np.correlate([1, 2, 3], [0, 1, 0.5], "same"), np.correlate([1, 2], [1, 2, 3, 4], "full")))
show("unw", lambda: np.unwrap([0.0, 3, 6.5, 0.4, -3.1, 9], axis=0))
show("un2", lambda: np.unwrap(np.array([[0.0, 350, 10], [1, 90, 300]]), period=360))
show("edf", lambda: np.ediff1d([1, 4, 9], to_begin=[-1, 0], to_end=7))
show("dif", lambda: (np.diff(i3, prepend=0), np.diff([1, 3], append=[9, 10]), np.diff(i3, axis=0, prepend=[[1, 1, 1]])))
show("itp", lambda: np.interp([-1, 0.5, 9], [0, 1, 2], [5, 6, 8], left=-7, right=np.nan))
show("trp", lambda: (np.trapezoid(a, axis=0), np.trapezoid(a, [0, 1, 2, 4, 5, 9]), np.trapezoid(a, dx=0.5, axis=1)))
show("lae", lambda: (np.logaddexp(1, [2, 1, -3]), np.logaddexp2(3.0, 4.0), np.nextafter(1.0, 2.0) - 1, np.spacing(4.0), np.float_power(2, 3), np.ldexp(1.5, 3)))
show("mod", lambda: (np.modf([1.5, -2.25]), np.frexp([8.0, -0.3]), np.divmod([7, -7], 3)))
show("inf", lambda: (np.isposinf([np.inf, -np.inf, 1]), np.isneginf([np.inf, -np.inf, 1]), np.bitwise_count([7, -8, 0])))

# shapes
show("blk", lambda: np.block([[np.eye(2), np.zeros((2, 1))], [np.ones((1, 2)), 5]]))
show("bl2", lambda: np.block([[1, 2], 3]))
show("rsz", lambda: np.resize([1, 2, 3], (2, 4)))
show("trm", lambda: (np.trim_zeros(np.array([0, 0, 1, 0, 2, 0])), np.trim_zeros(np.array([0, 1, 0]), "f"), np.trim_zeros(np.zeros(3))))
show("ord", lambda: (np.reshape(i3, (3, 2), order="F"), i3.reshape(3, 2, order="F"), i3.ravel(order="F"), i3.ravel("F"), i3.flatten("F"), np.ravel(i3, order="C")))
show("mvx", lambda: (np.moveaxis(t, [0, 1], [-1, 0]).shape, np.rollaxis(t, 2).shape, np.roll(i3, (1, 1), axis=(0, 1)), np.expand_dims(i3, (0, 3)).shape))
show("mv2", lambda: np.moveaxis(t, [0, 1], [2]).shape)
show("at3", lambda: (np.atleast_3d([1, 2]).shape, np.atleast_3d(5).shape, [p.shape for p in np.dsplit(t, 2)], [x.tolist() for x in np.unstack(i3)]))
show("bca", lambda: [x.tolist() for x in np.broadcast_arrays([1, 2], [[3], [4]])])
show("bcs", lambda: (np.broadcast_shapes((2, 1), (1, 3), (5, 1, 1)), np.broadcast_shapes(3)))
show("bce", lambda: np.broadcast_shapes((2, 3), (4,)))
show("lin", lambda: (np.linspace(0, 1, 5, retstep=True), np.linspace(0, 1, 4, endpoint=False, retstep=True)))
show("mtr", lambda: (np.matrix_transpose(t).shape, t.mT.shape, t.strides, np.linalg.matrix_transpose(i3)))
show("mte", lambda: np.matrix_transpose([1, 2]))

# choosing and putting
order = np.argsort(i3, axis=1)
show("taa", lambda: (np.take_along_axis(i3, order, axis=1), np.take_along_axis(i3, np.array([[1], [0]]), axis=1)))
show("ta2", lambda: np.take_along_axis(i3, order[0], axis=1))
show("ta3", lambda: np.take_along_axis(i3, order + 5, axis=1))
c = i3.copy()
np.put_along_axis(c, np.array([[0], [2]]), -1, axis=1)
np.put(c, [1, -2], [50, 60])
print(c)
np.putmask(c, c > 7, [1, 2, 3])
np.place(c, c < 3, [70, 80])
print(c)
c.put([0, 1], 4)
c[c == 4] = [11, 12]
c[0][[2, 0]] = [5, 6]
print(c, c[[1, 0, 1]], c[[True, False]], c[np.array([[0], [1]])].shape)
show("idx", lambda: c[[0, 2]])
show("prt", lambda: (np.partition([3, 1, 2], 1)[1], np.argpartition([3, 1, 2], 0)[0]))
show("pre", lambda: np.partition([3, 1, 2], 3))
show("cmp", lambda: (np.compress([True, False, True], i3, axis=1), np.compress([1, 0, 0, 1], i3), i3.compress([0, 1], axis=0)))
show("cho", lambda: (np.choose([0, 1, 0], [[1, 2, 3], [4, 5, 6]]), np.choose([0, 5, -1], [[1, 2, 3], [4, 5, 6]], mode="clip"), np.choose([0, 5, -1], [[1, 2, 3], [4, 5, 6]], mode="wrap")))
show("ch2", lambda: np.choose([0, 5], [[1, 2], [4, 5]]))
show("xor", lambda: (np.setxor1d([1, 2, 3], [3, 4]), np.array_equiv([1, 2], [[1, 2], [1, 2]]), np.isin([1, 2], [2], invert=True)))
x = np.linspace(-2, 2, 5)
show("pcw", lambda: np.piecewise(x, [x < 0, x >= 1], [lambda v: -v, lambda v: v * 10, 7]))
show("frf", lambda: np.fromfunction(lambda i, j: i * 10 + j, (2, 3)))
show("bit", lambda: (np.packbits([1, 0, 1, 1, 0, 0, 0, 1, 1]), np.unpackbits(np.array([5, 200], dtype=np.uint8))))
show("rda", lambda: (np.add.reduceat(np.arange(8), [0, 4, 1, 6]), np.add.reduceat(i3, [0, 2], axis=1)))
show("ins", lambda: (np.insert([1, 2, 3], [0, 2], [8, 9]), np.insert(i3, [1, 1], 0, axis=1), np.insert([1, 2, 3], [-1, 3], 7)))
show("crs", lambda: (np.cross(i3, [1, 0, 2]), np.cross([1, 2, 3], [4, 5, 6])))

# products, texts, out=
show("tdt", lambda: (np.tensordot(i3, i3, 2), np.tensordot(t, i3, axes=([1], [1])).shape, np.tensordot([1, 2], [3, 4], 0)))
show("td2", lambda: np.tensordot(i3, i3, 1))
show("vec", lambda: (np.vecdot(i3, i3), np.linalg.multi_dot([np.eye(2), i3, np.ones(3)]), np.promote_types("i4", "f4")))
show("txt", lambda: np.array2string(a[0], precision=2, separator=", ") + np.array_str(i3[0]) + np.array_repr(i3[0]))
out = np.zeros(3)
np.log([1, 0, np.e], out=out, where=np.array([True, False, True]))
np.sqrt([4, 9, 16], out=out, where=out == 0)
print(out, np.divide([1.0, 2, 3], [0, 1, 2], out=np.full(3, -1.0), where=np.array([0, 1, 1]) != 0), np.clip(a[0], 1, 3, out=np.zeros(6)), np.clip([1, 5, 9], min=2, max=6))
show("ou1", lambda: np.sqrt([1, 4], out=np.zeros(2, int)))
show("ou2", lambda: np.sqrt([1, 4], out=np.zeros(3)))

# long ones take another way
r = np.random.default_rng(1)
f = np.concatenate([r.normal(size=3000), [np.nan, -0.0, 0.0, np.inf, -np.inf, 0.0]])
k = r.integers(-50, 50, 3000)
u8 = k.astype(np.uint8)
print(np.sort(f)[[0, 1, -3, -2, -1]], np.argsort(f)[[0, 1, -2, -1]], np.argsort(k, kind="stable")[:12], np.argsort(u8, kind="stable")[-5:], np.sort(u8)[::300], np.sort(k.astype(np.int16))[::500])
print(np.argsort(f.astype(np.float32))[1000:1004], np.unique(k).size, np.unique(u8)[-3:], np.median(f[:3000]), np.percentile(k, [5, 50]), (np.sort(f[:3001])[:-1] == f[np.argsort(f[:3001])][:-1]).all())
m = r.random((40, 50))
print(m.sum(axis=0)[:3], m.max(axis=0)[:3], m.min(axis=0)[:3], m.prod(axis=0)[:2], (m > 0.02).all(axis=0)[:9], np.argwhere(m > 0.998), np.nonzero(m[0] > 0.9))
show("bd", lambda: np.zeros(0)[np.zeros(0, bool)])
