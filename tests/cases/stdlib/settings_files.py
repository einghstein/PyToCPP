"""configparser."""
from __future__ import annotations

import configparser
import io
import os
import tempfile
from configparser import ConfigParser, ExtendedInterpolation

TEXT = """
[DEFAULT]
home = /srv
Retries = 3

[server]
host: example.org
port = 8080        ; not a comment here
debug = yes
path = %(home)s/www
motd = first line
    second line

    after a gap
percent = 100%%

# a comment
[empty]
"""
cfg = ConfigParser()
cfg.read_string(TEXT)
print(cfg.sections(), dict(cfg.defaults()), "server" in cfg, "nope" in cfg, len(cfg), list(cfg))
server = cfg["server"]
print(server["host"], server["path"], repr(server["motd"]), server["percent"], server["HOST"], server)
print(cfg.get("server", "path", raw=True), cfg.getint("server", "retries"), cfg.getboolean("server", "debug"))
print(server.getint("retries") + 1, server.getfloat("nope", 2.5), server.get("nope"), server.get("nope", "other"))
print(cfg.options("server"), cfg.has_option("server", "home"), cfg.has_section("DEFAULT"), "port" in server)
print(cfg.items("empty"), dict(cfg["server"])["port"])
for name in cfg:
    print(name, [key for key in cfg[name]])
port: int = int(server["port"].split()[0])
print(port + 1)

for action in ("section", "option", "int", "bool", "interpolate", "key", "type", "syntax", "depth"):
    try:
        if action == "section":
            cfg.get("nope", "x")
        elif action == "option":
            cfg.get("server", "Nope")
        elif action == "int":
            cfg.getint("server", "host")
        elif action == "bool":
            cfg.getboolean("server", "host")
        elif action == "interpolate":
            cfg.read_dict({"bad": {"x": "%(missing)s"}})
            cfg.get("bad", "x")
        elif action == "key":
            print(cfg["server"]["nope"])
        elif action == "type":
            cfg["server"]["x"] = 5                            # type: ignore[assignment]
        elif action == "syntax":
            cfg["server"]["x"] = "50%"
        else:
            cfg.read_dict({"loop": {"a": "%(b)s", "b": "%(a)s"}})
            cfg.get("loop", "a")
    except configparser.Error as e:
        print(action, type(e).__name__, e)
    except (KeyError, TypeError, ValueError) as e:
        print(action, type(e).__name__, e)

for text in ("key = 1\n", "[a]\n[a]\n", "[a]\nx=1\nX=2\n", "[a]\njust words\n= 5\n"):
    try:
        ConfigParser().read_string(text, "test")
    except configparser.ParsingError as e:
        print(type(e).__name__, repr(str(e)))
    except configparser.Error as e:
        print(type(e).__name__, e)

with tempfile.TemporaryDirectory() as root:
    path = os.path.join(root, "a.ini")
    out = ConfigParser()
    out["one"] = {"x": "1", "y": "two\nlines"}
    out.add_section("two")
    out.set("two", "z", "3")
    out["two"]["w"] = "4"
    with open(path, "w") as f:
        out.write(f)
    print(open(path).read(), end="")
    back = ConfigParser()
    print(len(back.read([path, os.path.join(root, "missing.ini")])), back == out, back["one"]["y"].splitlines())
    with open(path) as f:
        again = ConfigParser()
        again.read_file(f)
    print(again.sections(), again.remove_section("one"), again.remove_section("one"), again.remove_option("two", "z"))
    del again["two"]
    print(again.sections())

special = ConfigParser(allow_no_value=True, inline_comment_prefixes=("#",), delimiters=("=",), interpolation=ExtendedInterpolation())
special.optionxform = str                                     # type: ignore[assignment,method-assign]
special.read_string("[Paths]\nRoot = /x  # note\nflag\nLog = ${Root}/log\n[Other]\nCopy = ${Paths:Log}.bak\nCost = $$5\n")
print(special["Other"]["Copy"], special["Other"]["Cost"], special["Paths"]["flag"], list(special["Paths"]))
text_out = io.StringIO()
special.write(text_out, space_around_delimiters=False)
print(text_out.getvalue())
plain = configparser.RawConfigParser(defaults={"level": "info"})
plain.read_string("[log]\nformat = %(message)s\n")
print(plain["log"]["format"], plain["log"]["level"], plain.items("log"))
print(ConfigParser(interpolation=None).sections(), configparser.DEFAULTSECT)
