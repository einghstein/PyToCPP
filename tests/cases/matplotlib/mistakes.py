import matplotlib.pyplot as plt


def attempt(f):
    try:
        f()
        print("fine")
    except Exception as e:
        print(type(e).__name__, str(e)[:14])


attempt(lambda: plt.plot([1, 2], [1, 2, 3]))
attempt(lambda: plt.plot([1, 2], [1, 2], color="nocolor"))
attempt(lambda: plt.scatter([1, 2], [1]))
attempt(lambda: plt.pie([-1, 2]))
attempt(lambda: plt.subplot(2, 2, 5))
attempt(lambda: plt.plot([1, 2], [1, 2], linestyle="wavy"))
attempt(lambda: plt.savefig("/nonexistent/x.png"))
plt.close("all")
fig, ax = plt.subplots()
ax.plot([3, 1, 2])
ax.set_xlim(-1, 5)
low, high = ax.get_ylim()
print(round(float(low), 6), round(float(high), 6), [float(v) for v in ax.get_xlim()])
print(ax.get_title() == "", len(fig.axes))
plt.savefig("h.svg")
plt.savefig("h.png", transparent=True)
