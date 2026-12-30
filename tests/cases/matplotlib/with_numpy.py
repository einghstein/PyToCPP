"""NumPy arrays drawn with matplotlib."""
import os
import tempfile

import matplotlib.pyplot as plt
import numpy as np

x = np.linspace(0, 2 * np.pi, 50)
fig, (left, right) = plt.subplots(1, 2, figsize=(8, 3))
left.plot(x, np.sin(x), label="sin")
left.plot(x, np.cos(x) * 0.5, "--", label="cos")
left.fill_between(x, np.sin(x), np.zeros(50), alpha=0.2)
left.legend()
left.set_title(f"{x.size} points")
rng = np.random.default_rng(1)
points = rng.normal(size=(100, 2))
right.scatter(points[:, 0], points[:, 1], c=points[:, 0], s=np.abs(points[:, 1]) * 30)
right.set_xlim(points[:, 0].min(), points[:, 0].max())
folder = tempfile.mkdtemp()
name = os.path.join(folder, "a.png")
fig.savefig(name)
print(os.path.getsize(name) > 1000)
plt.figure()
n, edges, _ = plt.hist(rng.normal(size=1000), bins=10)
print(len(n), len(edges), int(sum(n)))
plt.imshow(np.arange(12).reshape(3, 4), cmap="viridis")
plt.bar(np.arange(3), np.array([1, 5, 2]))
plt.plot(np.array([1, 2, 3], dtype=np.float32), np.array([3, 2, 1]))
plt.axvline(np.float64(1.5))
plt.xticks(np.arange(0, 4))
plt.savefig(name)
print(os.path.getsize(name) > 1000)
os.remove(name)
os.rmdir(folder)
