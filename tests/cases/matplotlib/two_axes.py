import matplotlib.pyplot as plt

plt.rcParams["font.size"] = 12
fig, ax = plt.subplots()
years = [2020, 2021, 2022, 2023, 2024]
ax.plot(years, [0.0012, 0.0015, 0.0011, 0.0019, 0.0021], marker="^", color="C3", label="rate")
ax.set_xlabel("year")
ax.set_ylabel("rate", color="C3")
ax.tick_params(axis="y", labelcolor="C3")
ax.spines["top"].set_visible(False)
right = ax.twinx()
right.bar(years, [5, 7, 3, 8, 6], width=0.5, alpha=0.3, label="count")
right.set_ylabel("count")
ax.legend(loc="upper left", title="Legend", fontsize="small")
right.legend(loc="lower right", ncol=2)
ax.set_title("Two axes\nsecond line", loc="left", fontweight="bold")
print([round(float(v), 6) for v in ax.get_xlim()], round(float(right.get_ylim()[1]), 6))
fig.savefig("e.png", bbox_inches="tight")
