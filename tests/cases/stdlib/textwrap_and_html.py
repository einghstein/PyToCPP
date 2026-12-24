import textwrap
from html import escape
from textwrap import dedent, TextWrapper
text = "The quick-witted brown fox -- a well-known e-mail user -- jumps over the lazy dog. It's 'fun'!  Isn't it? supercalifragilistic word"
for w in (10, 20, 40):
    print(textwrap.fill(text, w)); print("-" * w)
print(textwrap.wrap(text, 30, initial_indent="* ", subsequent_indent="  "))
print(textwrap.wrap(text, 12, break_long_words=False, break_on_hyphens=False), textwrap.wrap("", 5), textwrap.wrap("  a  b ", 3, drop_whitespace=False))
print(textwrap.shorten(text, 40), textwrap.shorten("Hello  world!", width=12), textwrap.shorten("Hello  world!", width=11), textwrap.shorten("Hello world", width=10, placeholder="..."), sep="|")
print(textwrap.wrap(text, 20, max_lines=2), textwrap.wrap("a.  b", fix_sentence_endings=True), textwrap.wrap("x\ty", 10, tabsize=4))
def usage():
    return dedent("""
        Usage: tool [options]

          -v    verbose
        """).strip()
print(usage()); print(repr(dedent("\t a\n\t  b\n  \n\t c"))); print(textwrap.indent("a\n\n b\n", "> "), textwrap.indent("a\n\nb", "+ ", lambda line: True))
w = TextWrapper(width=16, subsequent_indent="..")
print(w.wrap(text)[:3]); w.width = 25; print(w.fill(text).splitlines()[:2])
try: textwrap.wrap("abc", 0)
except ValueError as e: print(e)
try: textwrap.shorten("abc def", 3)
except ValueError as e: print(e)
print(escape("<a href='x'>\"T&C\"</a>"), escape("<'>", quote=False))
