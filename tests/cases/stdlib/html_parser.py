from html.parser import HTMLParser


class Shown(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        print("  " * self.depth + "<" + tag, attrs, self.getpos())
        self.depth += 1

    def handle_startendtag(self, tag, attrs):
        print("  " * self.depth + "</>", tag, attrs)

    def handle_endtag(self, tag):
        self.depth -= 1
        print("  " * self.depth + ">" + tag)

    def handle_data(self, data):
        print("  " * self.depth + repr(data))

    def handle_comment(self, data):
        print("comment", repr(data))

    def handle_decl(self, decl):
        print("decl", repr(decl))

    def handle_pi(self, data):
        print("pi", repr(data))


p = Shown()
p.feed("""<!DOCTYPE html><html><!-- a -- b --><body class="x y" id=z checked>a &amp; b &eacute; &#65;<br/>
<p title='q"q'>one<p>two</p><script>if (a<b) "</p>"</script><?php x ?></body>""")
p.feed("<a href='x?a=1&amp;b=2'>li")
p.feed("nk</a> <b")
p.close()
q = HTMLParser(convert_charrefs=False)
print(q.getpos(), q.rawdata == "")
