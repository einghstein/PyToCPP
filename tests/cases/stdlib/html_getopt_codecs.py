"""html.unescape, html.entities, getopt and codecs."""
import codecs
import getopt
import html
from html.entities import codepoint2name, entitydefs, html5, name2codepoint

# -- html
for text in ("&lt;b&gt; &amp;amp; &quot;x&quot;", "&notit; &not; &notin; &copy2024", "&#65;&#x42;&#x43 &#0; &#128; &#xD800; &#1;|", "caf&eacute; &Aacute &NotEqualTilde;",
             "no reference & here", "&unknown; &;", "&#99999999999;", html.escape("<a href='x'>\"&</a>")):
    print(repr(html.unescape(text)))
print(html.escape("a<b>'\"", quote=False), len(html5), len(name2codepoint), html5["amp"], html5["gt;"], repr(html5["NewLine;"]))
print(name2codepoint["euro"], codepoint2name[0xE9], entitydefs["alpha"], sum(name2codepoint.values()), max(html5, key=len))

# -- getopt
for args in (["-a", "-ofile", "--long=3", "x", "-b"], ["-ab", "-o", "f", "--ver", "--", "-a"], ["--verb"], ["-x"], ["-o"], ["--long"], ["--verbose=1"],
             ["--nothing"], [], ["-"], ["x", "-a", "y"]):
    for parse in (getopt.getopt, getopt.gnu_getopt):
        try:
            print(args, *parse(args, "abo:", ["long=", "verbose", "verify"]))
        except getopt.GetoptError as e:
            print(args, "failed:", e, "|", e.msg, "|", e.opt)
options, rest = getopt.getopt(["-n", "3", "name"], "n:")
for option, value in options:
    if option == "-n":
        print(int(value) * 2, rest)
try:
    getopt.getopt(["-q"], "")
except getopt.error as e:
    print(repr(e))

# -- codecs
print(codecs.encode("Hello, World", "rot13"), codecs.decode("Uryyb", "rot_13"), codecs.encode(b"abc", "hex"), codecs.decode(b"616263", "hex"))
print(codecs.encode("é€"), codecs.decode(b"\xc3\xa9"), codecs.encode("é", "latin-1"), codecs.decode(b"a\xff", "ascii", "replace"))
print(codecs.encode(b"ab" * 40, "base64"), codecs.decode(b"YWJj", "base64"), codecs.BOM_UTF8, codecs.BOM_UTF16_LE + codecs.BOM_UTF16_BE)
print([codecs.lookup(n).name for n in ("UTF8", "latin-1", "ascii", "utf-16-le", "U8", "rot13", "utf_8_sig")], codecs.lookup("utf-8").encode("aé"))
for action in (lambda: codecs.lookup("nonsense"), lambda: codecs.encode("abc", "hex"), lambda: codecs.decode(b"\xff"), lambda: codecs.encode("é", "ascii")):
    try:
        print(action())
    except (LookupError, TypeError, ValueError) as e:
        print(type(e).__name__, e)
