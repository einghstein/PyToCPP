from datetime import date, datetime, timedelta

start = date(2024, 2, 27)
for i in range(4):
    d = start + timedelta(days=i)
    print(d, d.year, d.month, d.day, d.weekday(), d.isoweekday(), d.strftime("%a %d %b %Y"))
print(date(2024, 12, 31) - date(2024, 1, 1), (date(2025, 3, 1) - date(2025, 2, 1)).days)
print(start < date(2024, 3, 1), start.isoformat(), repr(start))
print(date.fromisoformat("2023-07-04"), start.replace(year=2023))

moment = datetime(2024, 1, 31, 23, 59, 30)
later = moment + timedelta(seconds=45)
print(moment, later, later - moment)
print(later.strftime("%Y-%m-%d %H:%M:%S"), later.hour, later.minute, later.second)
print(datetime.strptime("2022-05-06 07:08:09", "%Y-%m-%d %H:%M:%S"))
delta = timedelta(days=1, hours=5, minutes=30)
print(delta, delta.days, delta.seconds, delta.total_seconds(), delta * 2, -delta)
birthdays = [date(1990, 5, 17), date(1985, 11, 2), date(2000, 1, 1)]
print(sorted(birthdays)[0], max(birthdays))
