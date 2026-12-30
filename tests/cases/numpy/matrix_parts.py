"""numpy.linalg: eigenvalues, singular values, QR, least squares."""
import numpy as np
from numpy import linalg as LA


def close(a, b):
    return bool(np.allclose(a, b, atol=1e-9))


def show(label, f):
    try:
        print(label, f())
    except (ValueError, IndexError) as e:
        print(label, type(e).__name__, e)


rng = np.random.default_rng(3)
s3 = np.array([[2.0, 1, 0], [1, 3, 1], [0, 1, 4]])
print(LA.eigvalsh(s3).round(9), LA.eigvalsh([[2, 9], [1, 2]]), LA.eigvalsh([[2, 9], [1, 2]], UPLO="U"))
for n in (1, 2, 5, 12):
    m = rng.normal(size=(n, n))
    a = m + m.T
    w, v = LA.eigh(a)
    print(n, w.round(8), close(a @ v, v * w), close(v.T @ v, np.eye(n)))
r = LA.eigh(s3)
print(r.eigenvalues.round(8), r.eigenvectors.shape, close(np.abs(r[1][:, 0]), np.abs(r.eigenvectors[:, 0])), len(r), type(r).__name__)
for shape in ((3, 2), (2, 3), (4, 4), (6, 3), (1, 5), (5, 1)):
    a = rng.normal(size=shape)
    u, s, vh = LA.svd(a)
    ut, st, vt = LA.svd(a, full_matrices=False)
    k = min(shape)
    print(shape, u.shape, s.round(8), vh.shape, ut.shape, vt.shape, close(u[:, :k] * s @ vh[:k], a), close(ut * st @ vt, a), close(u.T @ u, np.eye(shape[0])), close(vh @ vh.T, np.eye(shape[1])))
    q, rr = LA.qr(a)
    print(q.round(8) + 0.0, rr.round(8) + 0.0)
    qc, rc = LA.qr(a, mode="complete")
    print(qc.shape, rc.shape, close(qc @ rc, a), qc.round(7) + 0.0)
    p = LA.pinv(a)
    print(p.round(8) + 0.0, LA.matrix_rank(a), repr(LA.cond(a).round(6)))
print(LA.svd(s3, compute_uv=False).round(8), LA.svdvals(s3).round(8), LA.svd(s3).S.round(8))
low = np.outer([1.0, 2, 3], [1.0, 1]) 
print(LA.matrix_rank(low), LA.matrix_rank(np.zeros((2, 2))), LA.matrix_rank([1, 2]), LA.matrix_rank(np.eye(3), tol=2), LA.pinv(low).round(9), LA.svdvals(low).round(8) + 0.0)
u, s, vh = LA.svd(low)
print(close(u.T @ u, np.eye(3)), close(u[:, :2] * s @ vh, low))
a = np.vstack([np.arange(6.0), np.ones(6)]).T
y = np.array([1.0, 3, 2, 5, 7, 8])
(slope, start), left, rank, s = LA.lstsq(a, y, rcond=None)
print(round(slope, 9), round(start, 9), left.round(9), repr(rank), s.round(8))
x, left, rank, s = LA.lstsq(a, np.column_stack([y, y * 2]))
print(x.round(9), left.round(9), rank)
x, left, rank, s = LA.lstsq(np.ones((3, 2)), np.arange(3.0), rcond=None)
print(x.round(9), left, rank)
x, left, rank, s = LA.lstsq(a.T, np.arange(2.0), rcond=None)
print(x.round(9), left, rank)
sign, log = LA.slogdet(s3)
print(sign, log.round(9), LA.slogdet([[0, 1], [1, 0]]), LA.slogdet(np.ones((2, 2)))[0], LA.slogdet(s3).logabsdet.round(9))
print(LA.eigvalsh(s3.astype(np.float32)).dtype, LA.qr(s3.astype(np.float32)).R.dtype, LA.norm(s3, 1), LA.norm(s3, np.inf), LA.norm(s3, -1), LA.norm(s3, "fro").round(9))
show("not square", lambda: LA.eigh(np.ones((2, 3))))
show("vector", lambda: LA.qr(np.arange(3)))
show("sizes", lambda: LA.lstsq(np.ones((3, 2)), np.arange(2.0)))
show("nan", lambda: LA.svd(np.array([[np.nan, 1], [1, 1]])))
points = rng.normal(size=(50, 3)) @ np.diag([3.0, 1.0, 0.1])
centered = points - points.mean(axis=0)
values, vectors = LA.eigh(np.cov(centered.T))
order = np.argsort(values)[::-1]
print("PCA", values[order].round(8), np.abs(centered @ vectors[:, order[:2]]).sum(axis=0).round(7))
