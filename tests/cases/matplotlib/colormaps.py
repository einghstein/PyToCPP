import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig, (one, two, three) = plt.subplots(1, 3, figsize=(13, 4))
xs = [math.cos(i) * i for i in range(80)]
ys = [math.sin(i) * i for i in range(80)]
dots = one.scatter(xs, ys, c=[i for i in range(80)], cmap="plasma", s=[5 + i for i in range(80)], alpha=0.8)
fig.colorbar(dots, ax=one, label="time")
grid = [[math.sin(r / 4) * math.cos(c / 5) for c in range(30)] for r in range(20)]
im = two.imshow(grid, cmap="viridis")
fig.colorbar(im, ax=two)
two.set_title("heat")
t = [i / 5 for i in range(1, 60)]
three.plot(t, [math.exp(v) for v in t], "g-o", markersize=3)
three.set_yscale("log")
three.set_xlabel("$x^2$ and $\\alpha$")
three.grid(True, which="both", alpha=0.4)
fig.tight_layout()
fig.savefig("c.png")
