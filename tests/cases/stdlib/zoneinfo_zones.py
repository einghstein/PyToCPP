"""zoneinfo: summer time, fold, old and far years, and comparing."""
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones


def show(key):
    try:
        print(ZoneInfo(key))
    except ZoneInfoNotFoundError as e:
        print("not found", e, isinstance(e, KeyError))
    except ValueError as e:
        print("ValueError", e)


prague = ZoneInfo("Europe/Prague")
print(prague, repr(prague), prague.key, prague is ZoneInfo("Europe/Prague"), prague.utcoffset(None), prague.tzname(None))
for key in ("No/Where", "../etc/passwd", "/etc/x", "", "Europe"):
    show(key)
zones = available_timezones()
print("Europe/Prague" in zones, "UTC" in zones, "posixrules" in zones, len(zones) > 300)

d = datetime(2024, 7, 1, 12, 30, tzinfo=prague)
print(d, repr(d), d.utcoffset(), d.tzname(), d.isoformat(), d.timestamp(), d.strftime("%H:%M %Z %z"))
print(d.astimezone(timezone.utc), d.astimezone(ZoneInfo("America/New_York")), d.astimezone(ZoneInfo("Asia/Kolkata")))
print(d + timedelta(days=180), (d + timedelta(days=180)).tzname(), datetime.fromtimestamp(1_700_000_000, prague))

twice = datetime(2024, 10, 27, 2, 30, tzinfo=prague)
again = twice.replace(fold=1)
print(twice, again, twice.fold, again.fold, repr(again), twice == again, again - twice, hash(twice) == hash(again))
print(twice.timestamp(), again.timestamp(), twice.astimezone(timezone.utc), again.astimezone(timezone.utc))
utc = datetime(2024, 10, 27, 0, 30, tzinfo=timezone.utc)
print(twice == utc, utc.astimezone(prague) == utc, d == d.astimezone(timezone.utc), (utc + timedelta(hours=1)).astimezone(prague).fold)
missing = datetime(2024, 3, 31, 2, 30, tzinfo=prague)
print(missing, missing.replace(fold=1), missing.astimezone(timezone.utc), missing.replace(fold=1).astimezone(timezone.utc))
day = datetime(2024, 3, 30, 12, tzinfo=prague)
print(day + timedelta(days=1), (day + timedelta(days=1)) - day, (day + timedelta(days=1)).astimezone(timezone.utc) - day.astimezone(timezone.utc))
print((twice + timedelta(0)).fold, again.date(), again.replace(hour=5).fold, min(d, twice) is d, twice < again)
try:
    datetime(2024, 1, 1, fold=2)
except ValueError as e:
    print(e)

print(again.replace(tzinfo=None), again.replace(tzinfo=None, fold=0), again.replace(tzinfo=timezone.utc, fold=0), d.replace(day=3, fold=1).tzinfo)
keys = ["Europe/Prague", "Europe/London", "Europe/Dublin", "America/New_York", "America/Sao_Paulo", "America/St_Johns", "Australia/Lord_Howe",
        "Asia/Kathmandu", "Asia/Tehran", "Africa/Casablanca", "Pacific/Apia", "Pacific/Auckland", "Antarctica/Troll", "America/Nuuk", "UTC",
        "Asia/Jerusalem", "Asia/Gaza", "Etc/GMT+5", "Africa/Monrovia", "Pacific/Kwajalein"]
rng = random.Random(7)
start = datetime(1850, 1, 1, tzinfo=timezone.utc)
for key in keys:
    zone = ZoneInfo(key)
    total = 0
    for i in range(600):
        moment = start + timedelta(seconds=rng.randrange(0, 250 * 365 * 86400))
        there = moment.astimezone(zone)
        back = there.astimezone(timezone.utc)
        wall = there.replace(tzinfo=None, fold=0)
        other = wall.replace(tzinfo=zone, fold=1)
        total = (total * 31 + int(there.utcoffset().total_seconds()) + int(other.utcoffset().total_seconds()) * 3 + there.fold) % 1_000_003
        assert back == moment or there.fold or there != there.replace(fold=1), (key, moment)
        for c in there.tzname():
            total = (total * 7 + ord(c)) % 1_000_003
    print(key, total)
for key in ("Europe/Prague", "America/New_York", "Australia/Lord_Howe", "Europe/Dublin", "Africa/Casablanca"):   # near each change
    zone = ZoneInfo(key)
    line = []
    for year in (1945, 1980, 2024, 2037, 2038, 2060, 2100):
        moment = datetime(year, 1, 1, tzinfo=timezone.utc)
        before = moment.astimezone(zone)
        for hour in range(0, 366 * 24):
            now = (moment + timedelta(hours=hour)).astimezone(zone)
            if now.utcoffset() != before.utcoffset() or now.fold != before.fold:
                line.append(f"{now:%y%m%d%H%M}{now.tzname()}{now.fold}")
            before = now
    print(key, *line)
