"""Pictures in files and in bytes."""
import io
import os
import pathlib
import tempfile
import zlib

import pygame

pygame.init()
pygame.display.set_mode((64, 48))
folder = tempfile.mkdtemp()


def show(name, s):
    alpha = s.get_masks()[3] != 0
    data = pygame.image.tobytes(s, "RGBA" if alpha else "RGB")
    print(name, s, s.get_flags(), s.get_masks(), s.get_colorkey(), s.get_alpha(), len(data), zlib.crc32(data))


a = pygame.Surface((20, 12), pygame.SRCALPHA)
b = pygame.Surface((20, 12))
for y in range(12):
    for x in range(20):
        a.set_at((x, y), (x * 12, y * 20, x * y, 255 - x * 10))
        b.set_at((x, y), (x * 12, y * 20, x * y))
c = b.convert(8)
k = b.copy()
k.set_colorkey((0, 0, 0))
for name, s in (("a", a), ("b", b), ("c", c), ("k", k)):
    for ending in ("png", "bmp", "tga", "PNG"):
        path = os.path.join(folder, name + "." + ending)
        pygame.image.save(s, path)
        back = pygame.image.load(path)
        show(name + ending, back)
        show(name + ending + " converted", back.convert())
        show(name + ending + " alpha", back.convert_alpha())
        if ending == "png":
            show("path", pygame.image.load(pathlib.Path(path)))
            with open(path, "rb") as f:
                show("file", pygame.image.load(f))
            with open(path, "rb") as f:
                show("bytes", pygame.image.load(io.BytesIO(f.read()), "x.png"))
    path = os.path.join(folder, name + ".jpg")
    pygame.image.save(s, path)
    back = pygame.image.load(path)
    print(name, "jpg", back, back.get_flags(), back.get_bitsize())
out = io.BytesIO()
pygame.image.save(a, out, "png")
print(len(out.getvalue()) > 50, out.getvalue()[:8])
show("from memory", pygame.image.load(io.BytesIO(out.getvalue())))
for form in ("RGB", "RGBA", "ARGB", "BGRA", "RGBX", "P"):
    for flipped in (False, True):
        for name, s in (("a", a), ("b", b), ("c", c), ("k", k)):
            try:
                data = pygame.image.tobytes(s, form, flipped)
                if name == "a" or form in ("RGB", "P"):
                    print(form, flipped, name, len(data), zlib.crc32(data))
                back = pygame.image.frombytes(data, s.get_size(), form if form != "P" else "P", flipped)
                if name == "a" or form in ("RGB", "P"):
                    show("back", back)
            except Exception as e:
                print(form, flipped, name, type(e).__name__, e)
raw = bytes(range(48))
show("buffer", pygame.image.frombuffer(raw, (4, 4), "RGB"))
show("string", pygame.image.fromstring(raw, (4, 3), "RGBA"))
for size, form in (((4, 4), "RGBA"), ((4, 4), "XYZ"), ((5, 4), "RGB"), ((-1, 4), "RGB")):
    for f in (pygame.image.frombytes, pygame.image.frombuffer):
        try:
            print(f(raw, size, form))
        except Exception as e:
            print(size, form, type(e).__name__, e)
for name in ("nope.png", folder + "/a.txt", folder):
    try:
        pygame.image.load(name)
    except Exception as e:
        print(type(e).__name__, str(e).replace(folder, "DIR").split(" in working")[0])
with open(folder + "/a.txt", "w") as f:
    f.write("no picture")
try:
    pygame.image.load(folder + "/a.txt")
except Exception as e:
    print(type(e).__name__, e)
try:
    pygame.image.save(a, folder + "/no/a.png")
except Exception as e:
    print(type(e).__name__, str(e).replace(folder, "DIR").split(" in working")[0])
print(pygame.image.get_extended())
