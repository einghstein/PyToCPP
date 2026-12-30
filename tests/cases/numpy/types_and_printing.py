"""Element types, how they combine, and how arrays print."""
import numpy as np

# dtypes, promotion, wrapping
for t in (np.int8, np.uint8, np.int32, np.float32, np.float64, np.bool_):
    a = np.array([1, 0, 3], dtype=t)
    print(repr(a), a.dtype, a.itemsize, repr(a + 1), repr(a * 2.5), repr(a + a))
u = np.array([250, 251, 255], dtype=np.uint8)
print(u + np.uint8(10), (u + 10).dtype, u.sum(), u.astype(np.int64) + 10, u << 1, ~u)
print(np.array([1, 2], dtype="float32") / 3, np.array([1.5, 2.7]).astype(int), np.array([True, False]) | True)
i32 = np.arange(3, dtype=np.int32)
print((i32 + np.arange(3)).dtype, (i32 / 2).dtype, (i32 * 1.5).dtype, (i32 + np.float32(1)).dtype, i32.mean().dtype)
print(-7 // np.array([2, -2, 3]), -7 % np.array([2, -2, 3]), np.array([7.5, -7.5]) // 2, np.array([7.5, -7.5]) % 2)
print(2 ** np.arange(10), np.arange(5) ** 2, np.array([2.0, 3.0]) ** 0.5)
print(np.array([1, 2, 3]) == np.array([1, 5, 3]), np.array([1, 2]) != 2, 3 >= np.arange(5))
# printing
print(np.array([0.1, 0.25, 100.0]), np.array([1e-5, 1.0]), np.array([1e10, 1.0]), np.array([1 / 3, 2 / 3]))
print(np.array([np.nan, 1.0, np.inf, -np.inf]), np.array([1.0, 2.0]), np.array([]), np.zeros((0, 3)))
print(repr(np.array([])), repr(np.zeros((0, 3))), repr(np.array(5)), np.array(5.5), repr(np.array(5.5)))
print(np.arange(2000), np.arange(100).reshape(10, 10))
print(repr(np.arange(2000.0)), repr(np.linspace(0, 1, 30)))
print(np.arange(24).reshape(2, 3, 4))
print(repr(np.arange(24).reshape(2, 3, 4) / 7))
print(np.array([1e300, 1e-300]), np.array([123456789.123, 0.1]), np.array([-1.5, 22.25, 333.125]))
print(repr(np.arange(3, dtype=np.uint16)), repr(np.array([[True, False], [False, True]])), repr(np.float32(0.1)), np.float32(0.1), np.float32(1e20), np.float32(3))
print(repr(np.int64(5)), str(np.float64(1e22)), repr(np.float64(0.1) + 0.2), f"{np.float64(3.14159):.2f} {np.int64(42):05d} {np.float64(2.5)}", np.bool_(True), repr(np.bool_(False)))
np.set_printoptions(precision=3, suppress=True)
print(np.array([1 / 3, 1e-10, 12345.678]))
np.set_printoptions(precision=8, suppress=False)
print(np.arange(1200).reshape(3, 400))

