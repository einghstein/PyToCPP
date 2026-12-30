import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

names = ["apple", "pear", "plum", "fig"]
sales = [12, 30.5, 7, 21]
fig, axes = plt.subplots(2, 2, figsize=(10, 8))
bars = axes[0, 0].bar(names, sales, color="tab:orange", edgecolor="black")
axes[0, 0].set_title("Sales")
axes[0, 0].set_ylabel("tons")
for b in bars:
    axes[0, 0].text(b.get_x() + b.get_width() / 2, b.get_height(), f"{b.get_height()}", ha="center", va="bottom")
axes[0, 1].barh(names, sales, color=["red", "green", "blue", "#ffcc00"])
axes[0, 1].invert_yaxis()
data = [(i * 7919 % 1000) / 100 + (i * 31 % 17) / 5 for i in range(500)]
n, edges, patches = axes[1, 0].hist(data, bins=20, alpha=0.7, label="data")
print(sum(n), len(edges), len(patches), round(edges[0], 6))
axes[1, 0].axvline(sum(data) / len(data), color="k", linestyle="--", label="mean")
axes[1, 0].legend()
axes[1, 1].pie(sales, labels=names, autopct="%1.1f%%", startangle=90)
fig.suptitle("Fruit")
plt.tight_layout()
plt.savefig("b.png")
