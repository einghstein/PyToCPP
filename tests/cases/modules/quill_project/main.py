# The example site generator: a small site written to a temporary folder, built and checked.
import hashlib
import os
import tempfile
from pathlib import Path

from quill import markdown
from quill.cli import main as quill
from quill.config import parse_toml
from quill.errors import ConfigError, TemplateError
from quill.templates import Environment

FILES = {
    "quill.toml": '''title = "Tiny & small"
base_url = "https://example.org/t/"
paginate = 2
plugins = ["shortcodes", "external-links", "wordcloud"]

[params]
since = 2020-01-02
''',
    "content/index.md": "---\ntitle: Welcome\n---\nHello *there*, see [the posts](/posts/) and [gone](/gone/).\n",
    "content/posts/2024-01-05-first.md": "---\ntitle: First\ntags: [a, b]\n---\n# First\n\nSome `code` & text.\n\n- one\n- two\n",
    "content/posts/2024-02-06-second.md": "---\ntitle: Second\ntags: [b]\naliases: [/old/]\n---\n{{< note text=\"Mind\" >}}\n\n"
                                          "| a | b |\n|---|--:|\n| 1 | 2 |\n",
    "content/posts/2024-03-07-third.md": "---\ntitle: Third\ndraft: true\n---\nNot yet.\n",
    "content/posts/2024-03-08-fourth.md": "---\ntitle: Fourth\n---\n```python\nprint(\"x\")  # hi\n```\n\nEnd[^1].\n\n[^1]: A note.\n",
    "static/robots.txt": "User-agent: *\n",
    "templates/base.html": "<title>{% block title %}{{ title }} | {{ config.title }}{% endblock %}</title>\n{% block main %}{% endblock %}\n",
    "templates/page.html": '{% extends "base.html" %}{% block main %}{{ content }}{% for tag in page.terms.tags or [] %}[{{ tag|upper }}]'
                           "{% endfor %}{% endblock %}",
    "templates/home.html": '{% extends "page.html" %}{% block title %}{{ super() }} (home){% endblock %}{% block main %}{{ content }}'
                           "{% for page in site.regular|limit(2) %}{{ loop.index }}/{{ loop.length }} {{ page.title }}: {{ page.summary }}\n"
                           "{% endfor %}{% endblock %}",
    "templates/section.html": '{% extends "page.html" %}',
    "templates/list.html": '{% extends "base.html" %}{% block main %}{{ part.number }}/{{ part.total }}{% for p in part.pages %}'
                           '<a href="{{ url(p) }}">{{ p.title }}</a>{% else %}nothing{% endfor %}{% endblock %}',
    "templates/terms.html": '{% extends "base.html" %}{% block main %}{% for term, pages in terms %}{{ term.name }}={{ pages|length }} '
                            "{% endfor %}{% endblock %}",
}


def run(*args: str) -> None:
    code = quill(list(args))
    print("exit code", code)


def commands(folder: Path) -> None:
    for name, text in FILES.items():
        target = folder / "site" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    os.chdir(folder)
    run("build", "site", "-o", "out", "--now", "2024-04-01")
    run("build", "site", "-o", "out", "--now", "2024-04-01")
    run("build", "site", "-o", "out", "--now", "2024-04-01", "--drafts", "-j", "1")
    run("check", "site")
    for path in sorted(Path("out").rglob("*")):
        if path.is_file() and path.name != ".quill-cache.json":
            data = path.read_bytes()
            print(path.as_posix(), len(data), hashlib.sha256(data).hexdigest()[:12])


def pieces() -> None:
    print(markdown.render("# Hi\n\n> quoted **text** with <b>html</b> & [link](http://x.y 'T')\n\n1. a\n2. b\n").html)
    env = Environment()
    env.add("base", "<{% block body %}none{% endblock %}>")
    env.add("page", '{% extends "base" %}{% block body %}{% for k, v in items %}{{ loop.index }}{{ k|upper }}={{ v }};'
                    "{% else %}empty{% endfor %}{% endblock %}")
    print(env.render("page", {"items": [("a", 1), ("b", "<x>")]}), env.render("page", items=[]))
    for text in ("{% if %}", "{{ 1 | nothing }}", "{% for x in 5 %}{% endfor %}", "{{ 'a' + 1 }}"):
        try:
            print(env.render_string(text))
        except TemplateError as e:
            print(type(e).__name__, e)
    print(parse_toml('a = [1, 2.5, "x"]\n[b.c]\nd = 2024-01-02\ne = {f = true}\n'))
    try:
        parse_toml("a = \n")
    except ConfigError as e:
        print("ConfigError", e)


with tempfile.TemporaryDirectory() as name:
    here = os.getcwd()
    commands(Path(name))
    os.chdir(here)
pieces()
