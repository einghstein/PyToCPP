"""The files are real PNG and SVG pictures of the right size."""
import struct
import matplotlib.pyplot as plt

fig, ax = plt.subplots(figsize=(5, 3))
line, = ax.plot([1, 4, 2], label="v")
line.set_color("green")
print(line.get_label(), [float(v) for v in line.get_ydata()])
for name, dpi in (("a.png", 100), ("b.png", 50), ("c", 200)):
    fig.savefig(name, dpi=dpi)
    with open(name if "." in name else name + ".png", "rb") as f:
        data = f.read()
    print(data[:8], struct.unpack(">II", data[16:24]), data[-8:-4])
fig.savefig("d.svg")
with open("d.svg") as f:
    text = f.read()
print(text.startswith("<?xml"), text.rstrip().endswith("</svg>"), "#008000" in text)
