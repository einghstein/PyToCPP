"""Writes runtime/pyrt/unicode_data.hpp and unicode_names.hpp from this Python's unicodedata.

usage: python3 tools/unicode_tables.py, in the main folder
"""
import unicodedata as u, sys
cats=sorted({u.category(chr(c)) for c in range(0x110000)}); bidi=sorted({u.bidirectional(chr(c)) for c in range(0x110000)})
runs=[];last=None
for c in range(0x110000):
    ch=chr(c); k=(cats.index(u.category(ch)),bidi.index(u.bidirectional(ch)),u.combining(ch))
    if k!=last: runs.append((c,k)); last=k
dec=[(c,u.decomposition(chr(c))) for c in range(0x110000) if u.decomposition(chr(c)) and not 0xAC00<=c<=0xD7A3]
comp=[]
for c,d in dec:
    if d[0]!='<' and len(d.split())==2:
        a,b=(int(x,16) for x in d.split())
        if u.normalize('NFC',chr(a)+chr(b))==chr(c): comp.append((a,b,c))
comp.sort()
names=[]
for c in range(0x110000):
    n=u.name(chr(c),'')
    if n and not (0xAC00<=c<=0xD7A3) and not n.startswith('CJK UNIFIED IDEOGRAPH-'): names.append((c,n))
cjk=[];p=None
for c in range(0x110000):
    if u.name(chr(c),'').startswith('CJK UNIFIED IDEOGRAPH-'):
        if p==c-1: cjk[-1][1]=c
        else: cjk.append([c,c])
        p=c
def wrap(xs):
    out=[];line=' '
    for x in xs:
        if len(line)+len(x)>150: out.append(line); line=' '
        line+=x+','
    return '\n'.join(out+[line])
q=lambda xs: ', '.join(f'"{x}"' for x in xs)
with open('runtime/pyrt/unicode_data.hpp','w') as f:
    f.write(f'''// Data of mod_unicodedata.hpp, Unicode {u.unidata_version}.  Generated from Python's unicodedata.
#pragma once
#include <cstdint>
namespace py::unicodedata::data {{
inline constexpr const char* kVersion = "{u.unidata_version}";
inline constexpr const char* kCategories[] = {{{q(cats)}}};
inline constexpr const char* kDirections[] = {{{q(bidi)}}};
// First code point of a run << 18 | category << 13 | direction << 8 | combining class.
inline constexpr std::uint64_t kRuns[] = {{
{wrap(hex(c<<18|k[0]<<13|k[1]<<8|k[2]) for c,k in runs)}
}};
// Code point << 32 | offset of its text in kDecomposition, which ends with ";".
''')
    off=0;ent=[];txt=''
    for c,d in dec: ent.append(hex(c<<32|off)); txt+=d+';'; off+=len(d)+1
    f.write('inline constexpr std::uint64_t kDecomposed[] = {\n'+wrap(ent)+'\n};\ninline constexpr const char kDecomposition[] =\n')
    f.write('\n'.join('  "'+txt[i:i+150]+'"' for i in range(0,len(txt),150))+';\n')
    f.write('struct Pair { char32_t first, second, whole; };\ninline constexpr Pair kComposed[] = {\n'+wrap('{%#x,%#x,%#x}'%t for t in comp)+'\n};\n')
    f.write('inline constexpr char32_t kIdeographs[][2] = {'+', '.join('{%#x,%#x}'%tuple(t) for t in cjk)+'};\n}  // namespace py::unicodedata::data\n')
nt='';po=-1
with open('runtime/pyrt/unicode_names.hpp','w') as f:
    f.write('// "code point in hex;NAME\\n", in order.  Generated from Python\'s unicodedata.\n#pragma once\nnamespace py::unicodedata::data {\ninline constexpr const char kNames[] =\n')
    f.write('\n'.join(f'  "{c:x};{n}\\n"' for c,n in names)+';\n}  // namespace py::unicodedata::data\n')
print(len(runs),len(dec),len(comp),len(names),cjk)

widths = ["N", "A", "F", "H", "Na", "W"]
runs, last = [], None
for c in range(0x110000):
    kind = u.east_asian_width(chr(c))
    if kind != last:
        runs.append(hex(c << 3 | widths.index(kind)))
        last = kind
rows, line = [], " "
for run in runs:
    if len(line) > 140:
        rows.append(line)
        line = " "
    line += run + ","
rows.append(line)
path = "runtime/pyrt/unicode_data.hpp"
with open(path) as f:
    text = f.read()
mark = "// Code point << 32 | offset"
table = ("// First code point of a run << 3 | east_asian_width().\n"
         'inline constexpr const char* kWidths[] = {"N", "A", "F", "H", "Na", "W"};\n'
         "inline constexpr std::uint32_t kWidthRuns[] = {\n" + "\n".join(rows) + "\n};\n")
assert text.count(mark) == 1
with open(path, "w") as f:
    f.write(text.replace(mark, table + mark))
