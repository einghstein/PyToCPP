"""Writes runtime/pyrt/mod_matplotlib_data.hpp: the letters of DejaVu Sans (the font that comes with
matplotlib), its color names and its colormaps, from the installed matplotlib and fontTools.

    python3 tools/matplotlib_data.py
"""
from pathlib import Path

import matplotlib
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from matplotlib.colors import CSS4_COLORS, to_rgb
from matplotlib.font_manager import findfont, FontProperties

DIGITS = "".join(chr(c) for c in range(35, 127) if c != 92)     # printable, without " ! and backslash
BASE = len(DIGITS)
MAPS = """viridis plasma inferno magma cividis gray Greys Blues Greens Reds Oranges Purples YlOrRd YlGnBu hot cool
jet coolwarm bwr seismic RdBu RdYlBu RdYlGn Spectral PiYG terrain rainbow turbo twilight hsv bone copper spring summer
autumn winter""".split()
TEXT = [*range(32, 127), *range(160, 384), *range(0x391, 0x3CA), 0x3D1, 0x3D5, 0x3F5]
SIGNS = [0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0x2032, 0x20AC, 0x2190, 0x2191, 0x2192, 0x2193, 0x2202,
         0x2206, 0x2207, 0x2208, 0x2211, 0x2212, 0x221A, 0x221E, 0x222B, 0x2248, 0x2260, 0x2264, 0x2265, 0x22C5, 0x00B1]


def number(v: int) -> str:
    v += BASE * BASE // 2
    assert 0 <= v < BASE * BASE, v
    return DIGITS[v // BASE] + DIGITS[v % BASE]


def face(weight: str, style: str, codes: list[int]) -> str:
    font = TTFont(findfont(FontProperties(family="DejaVu Sans", weight=weight, style=style)))
    glyphs, names = font.getGlyphSet(), font.getBestCmap()
    out = []
    for code in sorted(set(codes)):
        if code not in names:
            continue
        pen = DecomposingRecordingPen(glyphs)
        glyphs[names[code]].draw(pen)
        points, x, y = [], 0, 0

        def add(kind: int, px: float, py: float) -> None:
            nonlocal x, y
            px, py = round(px), round(py)
            points.append(DIGITS[kind] + number(px - x) + number(py - y))
            x, y = px, py

        for op, args in pen.value:                              # 0 move, 1 line, 2 control point, 3 end of curve
            if op == "moveTo":
                add(0, *args[0])
            elif op == "lineTo":
                add(1, *args[0])
            elif op == "qCurveTo":
                *controls, end = args
                assert end is not None
                for i, c in enumerate(controls):
                    add(2, *c)
                    if i + 1 < len(controls):
                        n = controls[i + 1]
                        add(3, (c[0] + n[0]) / 2, (c[1] + n[1]) / 2)
                add(3, *end)
        out.append(number(code - 4000 if code < 8000 else code - 8000) + DIGITS[code >= 8000]
                   + number(glyphs[names[code]].width) + number(len(points)) + "".join(points))
    return "".join(out)


def kerning() -> str:
    font = TTFont(findfont(FontProperties(family="DejaVu Sans")))
    names = font.getBestCmap()
    table = font["kern"].kernTables[0].kernTable
    out = []
    for a in range(33, 127):
        for b in range(33, 127):
            if k := table.get((names[a], names[b])):
                out.append(number(a) + number(b) + number(k))
    return "".join(out)


def literal(text: str) -> str:
    return "\n".join(f'    "{text[i:i + 120]}"' for i in range(0, len(text), 120)).replace("??", '?""?')


def main() -> None:
    lines = ["// Written by tools/matplotlib_data.py. The letters are those of DejaVu Sans, whose license allows",
             "// embedding (Bitstream Vera and Arev fonts); colors and colormaps are those of matplotlib.",
             "#pragma once", "", "namespace py::mpl::data {"]
    for name, weight, style, codes in (("kRegular", "normal", "normal", TEXT + SIGNS), ("kBold", "bold", "normal", TEXT + SIGNS),
                                       ("kOblique", "normal", "oblique", TEXT)):
        lines.append(f"inline constexpr char {name}[] =\n{literal(face(weight, style, codes))};")
    lines.append(f"inline constexpr char kKerning[] =\n{literal(kerning())};")
    lines.append("struct Named { const char* name; unsigned rgb; };\ninline constexpr Named kColors[] = {")
    row = [f'{{"{n}", 0x{h[1:].lower()}}},' for n, h in CSS4_COLORS.items()]
    lines += ["    " + " ".join(row[i:i + 5]) for i in range(0, len(row), 5)] + ["};"]
    lines.append("struct Map { const char* name; const char* rgb; };\ninline constexpr Map kMaps[] = {")
    for name in MAPS:
        table = matplotlib.colormaps[name].resampled(256)(range(256), bytes=True)
        lines.append(f'  {{"{name}",\n{literal("".join("%02x%02x%02x" % tuple(c[:3]) for c in table))}}},')
    lines += ["};", "}  // namespace py::mpl::data", ""]
    target = Path(__file__).resolve().parent.parent / "runtime/pyrt/mod_matplotlib_data.hpp"
    target.write_text("\n".join(lines))
    print(target, target.stat().st_size)


main()
