"""urllib.parse and xml.sax.saxutils"""
from urllib.parse import (parse_qs, parse_qsl, quote, quote_from_bytes, quote_plus, unquote, unquote_plus, unquote_to_bytes,
                          urldefrag, urlencode, urljoin, urlparse, urlsplit, urlunparse, urlunsplit)
from xml.sax.saxutils import escape, quoteattr, unescape
import urllib.parse

URLS = ["http://user:pw@www.Example.com:8080/a/b;p?q=1&r=%20x#frag", "//host/path", "/only/path?x", "mailto:me@here.org",
        "a/b/../c", "http://[::1]:80/x", "https://h", "", "#top", "?q=%C3%A9", "HTTP://UP/case", "x:y:z", "path;par?q#f"]
for url in URLS:
    s = urlsplit(url)
    p = urlparse(url)
    print(s, s.hostname, s.port, s.username, s.password, s.geturl() == urlunsplit(s))
    print(p, urlunparse(p), urldefrag(url))
BASE = "http://a/b/c/d;p?q"
for ref in ["g:h", "g", "./g", "g/", "/g", "//g", "?y", "g?y", "#s", "g#s", ";x", "", ".", "./", "..", "../", "../g", "../..",
            "../../g", "../../../g", "/./g", "/../g", "g.", ".g", "./../g", "g;x=1/../y", "http:g"]:
    print(ref, "=>", urljoin(BASE, ref))
for text in ["a b/c", "é&=?", "100%", "~safe-._", "日本", "a+b", "\n"]:
    print(quote(text), quote(text, safe=""), quote_plus(text), unquote(quote(text)) == text, unquote_plus(quote_plus(text)) == text)
print(unquote("%zz%4", errors="replace"), unquote("%E9%"), quote_from_bytes(b"\x00\xffab"), unquote_to_bytes("a%20%ff"))
print(parse_qs("a=1&b=2&a=3&c="), parse_qs("a=1&c=", keep_blank_values=True), parse_qsl("x=%20+y&z"))
print(urlencode({"a": "1 2", "b": "é"}), urlencode([("k", "v/w"), ("k", "2")]), urlencode({"m": ["1", "2"]}, doseq=True))
for bad in ["http://h:port/", "http://h:99999/", "http://[::1/"]:
    try:
        print(urlsplit(bad).port)
    except ValueError as e:
        print("ValueError:", e)
print(urllib.parse.quote("x y"), escape("<a & b>"), escape("a\"b", {'"': "&quot;"}), unescape("&lt;&amp;lt;&gt;"))
print(quoteattr('say "hi"'), quoteattr("it's"), quoteattr("both ' and \""), quoteattr("a\nb\t<"))
