import math
import matplotlib.pyplot as plt

plt.figure(figsize=(10, 6))
plt.subplot(231)
values = [math.sin(i) * 3 + 100 for i in range(400)]
plt.hist(values, bins=15, histtype="step", density=True, color="r", linewidth=2)
plt.hist(values, bins=15, histtype="stepfilled", density=True, alpha=0.3, cumulative=True)
plt.subplot(232)
plt.imshow([[1, 2, 3], [4, float("nan"), 6]], cmap="coolwarm", origin="lower", aspect="auto", extent=[0, 3, 0, 20])
plt.colorbar(orientation="horizontal", shrink=0.8)
plt.subplot(233)
plt.imshow([[[255, 0, 0], [0, 255, 0]], [[0, 0, 255], [255, 255, 0]]])
plt.axis("off")
plt.title("rgb")
plt.subplot(234)
angle = [i * math.pi / 50 for i in range(101)]
plt.plot([math.cos(a) for a in angle], [math.sin(a) for a in angle])
plt.axis("equal")
plt.scatter([0, 0.5], [0, 0.5], s=80, marker="*", c=["red", "blue"], edgecolors="black")
plt.subplot(235)
plt.plot([1.00001e5, 1.00002e5, 1.00003e5], [1e-7, 3e-7, 2e-7])
plt.xlabel(r"$\frac{a}{b} + \sqrt{x_1}$")
plt.subplot(236)
plt.pie([1, 2, 3], explode=[0, 0.1, 0], colors=["gold", "skyblue", "tomato"], wedgeprops=dict(width=0.4, edgecolor="w"), labels=["x", "y", "z"])
plt.savefig("g.png")
plt.figure()
marks = ".ov^<>sp*hHDd|_+xPX8"
for i, m in enumerate(marks):
    plt.plot(i % 5, i // 5, m, markersize=12, markerfacecolor="C%d" % (i % 10), markeredgecolor="black")
    plt.annotate(m, (i % 5, i // 5), textcoords="offset points", xytext=(12, 5))
plt.vlines([0.5, 1.5], 0, 3, colors="gray", linestyles="dashed")
plt.hlines(2.5, -0.2, 4.2, color="green")
plt.xlim(-0.5, 5)
plt.gca().set_facecolor("#f0f0ff")
plt.minorticks_on()
plt.savefig("g2.png")
