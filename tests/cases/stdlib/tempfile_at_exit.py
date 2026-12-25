"""The folder is removed when the program ends."""
import tempfile
box = tempfile.TemporaryDirectory(prefix="left-over-")
with open(box.name + "/x", "w") as f:
    f.write("1")
print("ends without cleanup")
