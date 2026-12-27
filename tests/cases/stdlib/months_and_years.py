"""calendar."""
from __future__ import annotations

import calendar
import time

print(calendar.month(2024, 2), calendar.TextCalendar(calendar.SUNDAY).formatmonth(2026, 12), sep="")
print(calendar.calendar(2025, m=4)[:700])
print(calendar.isleap(1900), calendar.isleap(2000), calendar.leapdays(1900, 2025))
print(calendar.monthrange(2024, 2), calendar.weekday(2026, 12, 26), calendar.monthrange(2023, 2)[1])
for week in calendar.monthcalendar(2026, 12):
    print(week)
print(list(calendar.day_name), calendar.month_abbr[12], calendar.month_name[5], calendar.FRIDAY, repr(calendar.FRIDAY))
c = calendar.Calendar(firstweekday=6)
print(list(c.iterweekdays()), [str(d) for d in c.itermonthdates(2024, 1)][:3], list(c.itermonthdays2(2024, 1))[:4])
print(c.monthdayscalendar(2024, 1)[0], len(c.yeardayscalendar(2024)), list(c.itermonthdays4(2024, 1))[-1])
print(calendar.timegm(time.gmtime(1_700_000_000)), calendar.timegm((1970, 1, 2, 0, 0, 5, 0, 0, 0)))
try:
    calendar.monthrange(2024, 13)
except ValueError as e:
    print(type(e).__name__, e)
if calendar.weekday(2024, 7, 5) == calendar.FRIDAY:
    print("friday", calendar.weekday(2024, 7, 5).name, calendar.Month.MAY + 1)
calendar.setfirstweekday(calendar.SUNDAY)
print(calendar.firstweekday(), calendar.weekheader(3))
calendar.prmonth(2024, 5)
