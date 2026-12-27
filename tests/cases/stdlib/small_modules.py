"""secrets, uuid, keyword, errno, timeit, sched, traceback, platform and string.Template."""
from __future__ import annotations

import errno
import io
import keyword
import os
import platform
import sched
import secrets
import string
import sys
import timeit
import traceback
import uuid
from string import Template

# secrets: random, so only what is always true
print(len(secrets.token_bytes(10)), len(secrets.token_hex(5)), len(secrets.token_urlsafe(9)), len(secrets.token_bytes()))
print(all(0 <= secrets.randbelow(7) < 7 for _ in range(200)), len({secrets.randbelow(3) for _ in range(200)}))
print(all(secrets.randbits(5) < 32 for _ in range(100)), secrets.randbits(0), secrets.choice(["only"]))
print(secrets.choice("abc") in "abc", secrets.compare_digest("a", "a"), secrets.compare_digest(b"a", b"b"))
for bad in (0, -5):
    try:
        secrets.randbelow(bad)
    except ValueError as e:
        print(e)
try:
    secrets.choice([])
except IndexError as e:
    print(e)

# uuid
print(uuid.uuid5(uuid.NAMESPACE_DNS, "example.org"), uuid.uuid3(uuid.NAMESPACE_URL, "http://x.y/"))
u = uuid.UUID("{12345678-1234-5678-1234-567812345678}")
print(repr(u), u.hex, u.urn, u.bytes, u.bytes_le, u.version, u.variant)
print(u.time_low, u.time_mid, u.time_hi_version, u.clock_seq, u.node, u.fields, u.time)
print(u == uuid.UUID(bytes=u.bytes), u == uuid.UUID(bytes_le=u.bytes_le), u == uuid.UUID(fields=u.fields), u == "x")
a, b = uuid.uuid4(), uuid.uuid4()
print(a != b, a.version, a.variant == uuid.RFC_4122, len(str(a)), len({a, b, uuid.UUID(str(a))}), (a < b) != (b < a))
first, second = uuid.uuid1(), uuid.uuid1()
print(first.version, second.time > first.time, first.node == second.node)
for text in ("123", "g" * 32):
    try:
        uuid.UUID(text)
    except ValueError as e:
        print(e)
try:
    uuid.UUID()
except TypeError as e:
    print(e)

print([w for w in "for x in lambda match".split() if keyword.iskeyword(w)], keyword.issoftkeyword("match"),
      len(keyword.kwlist), keyword.softkwlist)
print(errno.ENOENT, errno.errorcode[errno.EACCES], errno.EAGAIN == errno.EWOULDBLOCK)
try:
    open("/no/such/file")
except OSError as e:
    print(e.errno == errno.ENOENT, errno.errorcode[e.errno or 0])

# timeit
calls: list[int] = []
print(timeit.timeit(lambda: calls.append(1), number=25) >= 0, len(calls))
print(len(timeit.repeat(lambda: None, repeat=3, number=10)), timeit.default_timer() > 0)
clock = iter(range(100))
print(timeit.Timer(lambda: None, setup=lambda: calls.clear(), timer=lambda: float(next(clock))).timeit(5), len(calls))


# sched, with a clock of its own
class Clock:
    def __init__(self) -> None:
        self.now = 0

    def time(self) -> int:
        return self.now

    def sleep(self, seconds: int) -> None:
        self.now += seconds


clock2 = Clock()
plan = sched.scheduler(clock2.time, clock2.sleep)


def say(text: str, mark: str = ".") -> None:
    print(clock2.now, text + mark)
    if text == "first":
        plan.enter(1, 1, say, ("added",))


plan.enter(5, 1, say, ("late",), {"mark": "!"})
plan.enter(2, 2, say, argument=("second",))
plan.enter(2, 1, say, argument=("first",))
gone = plan.enter(3, 1, say, ("never",))
plan.cancel(gone)
print(len(plan.queue), [e.time for e in plan.queue], plan.empty())
try:
    plan.cancel(gone)
except ValueError as e:
    print("ValueError", e)
print(plan.run(blocking=False))
plan.run()
print(plan.empty(), clock2.now)


# traceback: only the last line, the others name lines of the program
class OwnError(Exception):
    pass


for error in (ValueError("bad"), KeyError("k"), OwnError(), OSError(2, "gone", "f")):
    try:
        raise error
    except Exception as e:
        last = traceback.format_exc().splitlines()
        print(last[0], "|", last[-1])
        print(traceback.format_exception_only(e))
        text = io.StringIO()
        traceback.print_exc(file=text)
        print(text.getvalue() == "".join(traceback.format_exception(e)))

print(platform.system(), platform.machine() == os.uname().machine, platform.node() == os.uname().nodename)
print(platform.python_version().split(".")[:1], platform.python_implementation(), platform.python_version_tuple()[0])
print(platform.platform().startswith("Linux-" + platform.release()))

# string.Template
t = Template("Dear $name, you owe ${amount} $$ to $who.\nBye $name")
print(t.substitute(name="Ann", amount=5, who=None), t.get_identifiers(), t.is_valid(), t.template)
print(t.safe_substitute({"name": "Bob"}), t.safe_substitute({"name": "Bob"}, who="x"))
for text2 in ("a $", "x\n é$1", "${a", "${}", "$a-$b"):
    try:
        print(string.Template(text2).substitute({"a": 1}))
    except (KeyError, ValueError) as e:
        print(type(e).__name__, e)
    print(string.Template(text2).safe_substitute({"a": 1}))
sys.stdout.flush()
