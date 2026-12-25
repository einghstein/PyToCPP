from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from typing import Any

prague = timezone(timedelta(hours=1), "CET")
india = timezone(timedelta(hours=5, minutes=30))
odd = timezone(-timedelta(hours=3, minutes=12, seconds=7))
for z in (timezone.utc, prague, india, odd, timezone(timedelta(0)), timezone(timedelta(0), "Z"), timezone(timedelta(microseconds=5))):
    print(z, repr(z), z.utcoffset(None), z.tzname(None), z == timezone.utc, hash(z) == hash(timezone.utc))
print(timezone.min, timezone.max, UTC is timezone.utc)
try:
    timezone(timedelta(days=1))
except ValueError as e:
    print(e)

a = datetime(2024, 3, 1, 12, 30, tzinfo=timezone.utc)
b = datetime(2024, 3, 1, 13, 30, 0, 0, prague)
naive = datetime(2024, 3, 1, 12, 30)
print(a, b, repr(a), repr(b), a == b, a == naive, hash(a) == hash(b), len({a, b, naive}))
print(a - b, a.astimezone(india), b.astimezone(timezone.utc).isoformat(), a.astimezone(odd), a.timestamp(), b.timestamp())
print(a.isoformat(timespec="minutes"), a.isoformat(" ", "milliseconds"), a.strftime("%Y %z|%Z|%:z|%%"), b.strftime("%z %Z"), naive.strftime("[%z%Z]"))
print(a + timedelta(hours=13), (b - timedelta(days=60)).tzinfo, a.replace(tzinfo=None), naive.replace(tzinfo=india), a.replace(hour=1))
print(a.tzinfo, naive.tzinfo, a.utcoffset(), naive.utcoffset(), b.tzname(), naive.tzname(), a.date(), a.time())
print(sorted([b + timedelta(minutes=1), a, a.astimezone(india) - timedelta(seconds=1)]), max(a, b), a < b + timedelta(1))
for f in (lambda: a < naive, lambda: a - naive, lambda: naive >= a):
    try:
        print(f())
    except TypeError as e:
        print(e)
print(datetime.fromtimestamp(1709296200.25, timezone.utc), datetime.fromtimestamp(0, tz=india), datetime.combine(date(2020, 1, 2), time(3, 4), odd))
now = datetime.now(timezone.utc)
print(now.tzinfo, abs(now - datetime.now(india)) < timedelta(seconds=5), datetime.now().tzinfo, abs(datetime.now().astimezone() - now) < timedelta(seconds=5))
for text, form in [("2024-01-02 03:04 +0530", "%Y-%m-%d %H:%M %z"), ("01/02/24 Z", "%d/%m/%y %z"), ("2024 -01:02:03.5", "%Y %z"),
                   ("Mon, 01 Apr 2024 10:00:00 GMT", "%a, %d %b %Y %H:%M:%S %Z"), ("2005 UTC +0000", "%Y %Z %z"), ("2005 +01:0000", "%Y %z"),
                   ("2005 +0100:00", "%Y %z"), ("2005 0100", "%Y %z"), ("2005 +0160", "%Y %z")]:
    try:
        d = datetime.strptime(text, form)
        print(d, repr(d.tzinfo), d.tzname())
    except ValueError as e:
        print(type(e).__name__, e)


def local(when: datetime, zone: tzinfo | None = None) -> str:
    return when.astimezone(zone or prague).strftime("%H:%M %Z")


print(local(a), local(a, odd))
x: Any = a
print(x.tzinfo, x.utcoffset(), x.tzname(), x.astimezone(india), x.isoformat(timespec="hours"), x.date(), x.time(), x.replace(tzinfo=None), x.replace(day=5))
y: Any = india
print(y.utcoffset(None), y.tzname(None), y, isinstance(y, tzinfo), isinstance(y, timezone))
t = time.fromisoformat("T10:11:12.5")
print(t, t.replace(hour=3), t.isoformat("minutes"), time.fromisoformat("0910"))
