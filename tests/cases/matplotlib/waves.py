import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
x = [i / 10 for i in range(100)]
plt.plot(x, [math.sin(v) for v in x], label="sin")
plt.plot(x, [math.cos(v) for v in x], "r--", label="cos")
plt.title("Waves")
plt.xlabel("time [s]")
plt.ylabel("value")
plt.legend()
plt.grid(True)
plt.savefig("a.png")
