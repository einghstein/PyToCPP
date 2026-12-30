import matplotlib.pyplot as plt

plt.plot([1, 5, 2, 8, 3], lw=3)
plt.annotate("local max", xy=(3, 8), xytext=(1, 7), arrowprops=dict(facecolor="black", shrink=0.05))
plt.annotate("red", xy=(2, 2), xytext=(3, 3), arrowprops=dict(facecolor="red", width=2, headwidth=8), bbox=dict(boxstyle="square", fc="w"))
plt.title("big", fontdict={"fontsize": 20, "color": "green"})
plt.savefig("k.png")
print("drawn")
