"""Sums in the order numpy adds, so that the last digit is the same."""
import numpy as np
rng = np.random.default_rng(5)
for shape in ((20000,), (100, 200), (3, 9000), (10, 5000), (7, 11, 13), (4, 100, 200), (2, 3, 4, 5)):
    a = rng.normal(size=shape)
    print(shape, a.sum(), a.mean(), a.std(), np.sum(a.sum(axis=0)), np.atleast_1d(a.sum(axis=-1))[..., 0], a.T.sum(), a[::2].sum(), a[..., ::3].sum(), np.ravel(a[..., 1:].mean(axis=0))[:3], np.ravel(a.var(axis=-1))[-2:])
    f = a.astype(np.float32)
    print(f.sum(), f.mean(), f.std(), np.ravel(f.sum(axis=0))[:2], np.ravel(f.prod(axis=0))[:2], a.cumsum()[-1], f.cumsum()[-1])
    if a.ndim > 2:
        print(a.sum(axis=(0, 1)).ravel()[:3], a.sum(axis=(1, 2)).ravel(), a.sum(axis=(0, 2)).ravel()[:3], a[:, :, 1:4].sum(axis=(1, 2)).ravel(), a.T.sum(axis=1).ravel()[:3])
