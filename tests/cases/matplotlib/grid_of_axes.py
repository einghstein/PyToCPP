import math
import random
import matplotlib.pyplot as plt


class Monitor:
    def __init__(self, name):
        self.name = name
        self.values = []

    def add(self, v):
        self.values.append(v)

    def draw(self, ax, color=None):
        line, = ax.plot(self.values, label=self.name, color=color)
        line.set_linewidth(2)
        return line


def decorate(ax, title):
    ax.set(title=title, xlabel="step", ylabel="y")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.spines[["top", "right"][0]].set_visible(False)


random.seed(4)
monitors = [Monitor(f"m{i}") for i in range(3)]
for m in monitors:
    level = 0.0
    for _ in range(200):
        level += random.gauss(0, 1)
        m.add(level)
fig, axes = plt.subplots(3, 2, sharex="col", figsize=(9, 9))
for m, ax in zip(monitors, axes.flat):
    m.draw(ax)
    decorate(ax, m.name)
for i, ax in enumerate(axes.flatten()):
    if i >= 3:
        ax.plot([0, 50, 100], [i, i * 2, i], "k--", lw=1)
        ax.fill([0, 50, 100], [i, i * 2, i], alpha=0.2)
        ax.axhline(i * 1.5, color="0.5")
        ax.set_ylim(0, 12)
fig.subplots_adjust(hspace=0.4, left=0.1)
fig.savefig("f.png")
plt.close(fig)

plt.figure(2, figsize=(6, 4))
squares = [n * n for n in range(1, 11)]
plt.loglog(range(1, 11), squares, "o-", label="squares")
plt.loglog(range(1, 11), [2 ** n for n in range(1, 11)], "s--", label="powers")
plt.legend(title="growth", framealpha=1)
plt.grid(True, which="both", ls="-", alpha=0.3)
plt.title("Growth")
plt.savefig("f2.png")
print(plt.get_fignums(), plt.xlim()[0] > 0)
plt.close("all")

fig, ax = plt.subplots(figsize=(7, 3), dpi=120)
w = 0.35
quarters = ["Q1", "Q2", "Q3", "Q4"]
at = list(range(4))
a = ax.bar([p - w / 2 for p in at], [20, 34, 30, 35], w, yerr=[2, 3, 4, 1], capsize=3, label="Men")
b = ax.bar([p + w / 2 for p in at], [25, 32, 34, 20], w, label="Women")
ax.set_xticks(at, quarters)
ax.bar_label(a, padding=3)
ax.bar_label(b, fmt="%.1f", label_type="center", color="white")
ax.legend(loc="center left", bbox_to_anchor=(1, 0.5))
ax.set_ylim(top=45)
fig.savefig("f3.png", bbox_inches="tight", facecolor="whitesmoke")
