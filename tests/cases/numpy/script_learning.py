import numpy as np

rng = np.random.default_rng(0)
X = rng.standard_normal((120, 3)); true_w = np.array([1.5, -2.0, 0.7])
yy = (X @ true_w + 0.1 * rng.standard_normal(120) > 0).astype(np.float64)
idx = rng.permutation(len(X)); X, yy = X[idx], yy[idx]
Xtr, Xte = np.split(X, [90]); ytr, yte = np.split(yy, [90])
def sigmoid(z): return 1 / (1 + np.exp(-z))
w = np.zeros(3); b = 0.0
for epoch in range(200):
    p = sigmoid(Xtr @ w + b); e = p - ytr
    w -= 0.5 * Xtr.T @ e / len(Xtr); b -= 0.5 * e.mean()
acc = np.mean((sigmoid(Xte @ w + b) > 0.5) == yte); print(np.round(w, 4), round(float(b), 4), acc)
def softmax(z, axis=-1):
    z = z - np.max(z, axis=axis, keepdims=True); e = np.exp(z); return e / np.sum(e, axis=axis, keepdims=True)
W = rng.normal(scale=0.1, size=(3, 4)); s = softmax(X[:5] @ W); print(np.round(s, 4), s.sum(1))
lab = rng.integers(0, 4, 5); print(-np.log(s[np.arange(5), lab]).mean().round(5)); onehot = np.eye(4)[lab]; print(onehot)
C = X[rng.choice(len(X), 3, replace=False)]
for _ in range(10):
    d = np.linalg.norm(X[:, np.newaxis] - C, axis=2); l = d.argmin(axis=1)
    C = np.array([X[l == k].mean(axis=0) if np.any(l == k) else C[k] for k in range(3)])
print(np.round(C, 4), np.bincount(l))
Xc = X - X.mean(0); U, S, Vt = np.linalg.svd(Xc, full_matrices=False); print(np.round(S, 4), (S**2 / np.sum(S**2)).round(4))
cm = np.zeros((2, 2), dtype=int); np.add.at(cm, (yte.astype(int), (sigmoid(Xte @ w + b) > 0.5).astype(int)), 1); print(cm)
relu = lambda v: np.maximum(0, v); print(relu(W)[0].round(3))
funcs = {"tanh": np.tanh, "mean": np.mean, "sum": np.sum}
for name, f in funcs.items(): print(name, np.round(f(X[:2]), 4))
def reduce(f, a): return f(a, axis=0)
print(reduce(np.mean, X).round(4), reduce(np.std, X).round(4), reduce(np.max, X).round(4))
A = np.c_[np.ones(len(X)), X]; coef, res, rank, sv = np.linalg.lstsq(A, yy, rcond=None); print(coef.round(4), rank)
v, c = np.unique(l, return_counts=True); print(dict(zip(v.tolist(), c.tolist())))
order = np.argsort(d.min(axis=1))[::-1][:3]; print(order)
m = {"w": w, "b": np.array(b)}; np.savez("model.npz", **m); z = np.load("model.npz"); print(z["w"].round(4), z.files)
print(np.isnan(X).any(), np.triu(np.ones((3, 3)), 1), np.array_equiv([1, 2], [[1, 2], [1, 2]]))
print(np.einsum("...ij,...jk->...ik", np.ones((2, 2, 3)), np.ones((2, 3, 2))), np.linalg.multi_dot([X[:2], W, W.T]).round(4))
print(np.log(s).dtype, np.logaddexp(1.0, 2.0), np.array([1, 2], dtype="float32").astype("int64"), X[:2].astype(np.float32).dtype)
print(np.linalg.inv(np.stack([np.eye(2), 2 * np.eye(2)])))
