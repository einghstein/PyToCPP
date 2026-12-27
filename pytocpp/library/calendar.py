"""calendar: months and years as lists and as text.  Not here: HTMLCalendar and the Locale... classes."""
from __future__ import annotations

import datetime
from enum import IntEnum
from typing import Any, Iterator, Optional


class IllegalMonthError(ValueError, IndexError):
    def __init__(self, month: Any) -> None:
        super().__init__(month)
        self.month = month

    def __str__(self) -> str:
        return f"bad month number {self.month!r}; must be 1-12"


class IllegalWeekdayError(ValueError):
    def __init__(self, weekday: Any) -> None:
        super().__init__(weekday)
        self.weekday = weekday

    def __str__(self) -> str:
        return f"bad weekday number {self.weekday!r}; must be 0 (Monday) to 6 (Sunday)"


class Month(IntEnum):
    JANUARY = 1
    FEBRUARY = 2
    MARCH = 3
    APRIL = 4
    MAY = 5
    JUNE = 6
    JULY = 7
    AUGUST = 8
    SEPTEMBER = 9
    OCTOBER = 10
    NOVEMBER = 11
    DECEMBER = 12

    def __repr__(self) -> str:
        return f"calendar.{self.name}"


class Day(IntEnum):
    MONDAY = 0
    TUESDAY = 1
    WEDNESDAY = 2
    THURSDAY = 3
    FRIDAY = 4
    SATURDAY = 5
    SUNDAY = 6

    def __repr__(self) -> str:
        return f"calendar.{self.name}"


JANUARY, FEBRUARY, MARCH, APRIL = Month.JANUARY, Month.FEBRUARY, Month.MARCH, Month.APRIL
MAY, JUNE, JULY, AUGUST = Month.MAY, Month.JUNE, Month.JULY, Month.AUGUST
SEPTEMBER, OCTOBER, NOVEMBER, DECEMBER = Month.SEPTEMBER, Month.OCTOBER, Month.NOVEMBER, Month.DECEMBER
MONDAY, TUESDAY, WEDNESDAY, THURSDAY = Day.MONDAY, Day.TUESDAY, Day.WEDNESDAY, Day.THURSDAY
FRIDAY, SATURDAY, SUNDAY = Day.FRIDAY, Day.SATURDAY, Day.SUNDAY

day_name = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
day_abbr = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
month_name = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
              "November", "December"]
month_abbr = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
mdays = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def isleap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def leapdays(y1: int, y2: int) -> int:
    """Leap years from y1 up to y2, without y2."""
    a, b = y1 - 1, y2 - 1
    return (b // 4 - a // 4) - (b // 100 - a // 100) + (b // 400 - a // 400)


def weekday(year: int, month: int, day: int) -> Day:
    if not 1 <= year <= 9999:                                 # the calendar repeats every 400 years
        year = 2000 + year % 400
    return Day(datetime.date(year, month, day).weekday())


def monthrange(year: int, month: int) -> tuple[Day, int]:
    if not 1 <= month <= 12:
        raise IllegalMonthError(month)
    return weekday(year, month, 1), mdays[month] + (month == 2 and isleap(year))


def _previous(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _next(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


class Calendar:
    def __init__(self, firstweekday: int = 0) -> None:
        self._first = firstweekday

    @property
    def firstweekday(self) -> int:
        return self._first % 7

    @firstweekday.setter
    def firstweekday(self, value: int) -> None:
        self._first = value

    def getfirstweekday(self) -> int:
        return self._first % 7

    def setfirstweekday(self, firstweekday: int) -> None:
        self._first = firstweekday

    def iterweekdays(self) -> Iterator[int]:
        for i in range(7):
            yield (self._first + i) % 7

    def itermonthdays(self, year: int, month: int) -> Iterator[int]:
        first, days = monthrange(year, month)
        before = (first - self.firstweekday) % 7
        for _ in range(before):
            yield 0
        yield from range(1, days + 1)
        for _ in range((self.firstweekday - first - days) % 7):
            yield 0

    def itermonthdays2(self, year: int, month: int) -> Iterator[tuple[int, int]]:
        for i, day in enumerate(self.itermonthdays(year, month), self.firstweekday):
            yield day, i % 7

    def itermonthdays3(self, year: int, month: int) -> Iterator[tuple[int, int, int]]:
        first, days = monthrange(year, month)
        before = (first - self.firstweekday) % 7
        y, m = _previous(year, month)
        last = mdays[m] + (m == 2 and isleap(y))
        for day in range(last - before + 1, last + 1):
            yield y, m, day
        for day in range(1, days + 1):
            yield year, month, day
        y, m = _next(year, month)
        for day in range(1, (self.firstweekday - first - days) % 7 + 1):
            yield y, m, day

    def itermonthdays4(self, year: int, month: int) -> Iterator[tuple[int, int, int, int]]:
        for i, (y, m, d) in enumerate(self.itermonthdays3(year, month), self.firstweekday):
            yield y, m, d, i % 7

    def itermonthdates(self, year: int, month: int) -> Iterator[datetime.date]:
        for y, m, d in self.itermonthdays3(year, month):
            yield datetime.date(y, m, d)

    def monthdayscalendar(self, year: int, month: int) -> list[list[int]]:
        days = list(self.itermonthdays(year, month))
        return [days[i:i + 7] for i in range(0, len(days), 7)]

    def monthdays2calendar(self, year: int, month: int) -> list[list[tuple[int, int]]]:
        days = list(self.itermonthdays2(year, month))
        return [days[i:i + 7] for i in range(0, len(days), 7)]

    def monthdatescalendar(self, year: int, month: int) -> list[list[datetime.date]]:
        days = list(self.itermonthdates(year, month))
        return [days[i:i + 7] for i in range(0, len(days), 7)]

    def yeardayscalendar(self, year: int, width: int = 3) -> list[list[list[list[int]]]]:
        months = [self.monthdayscalendar(year, m) for m in range(1, 13)]
        return [months[i:i + width] for i in range(0, 12, width)]

    def yeardays2calendar(self, year: int, width: int = 3) -> list[list[list[list[tuple[int, int]]]]]:
        months = [self.monthdays2calendar(year, m) for m in range(1, 13)]
        return [months[i:i + width] for i in range(0, 12, width)]

    def yeardatescalendar(self, year: int, width: int = 3) -> list[list[list[list[datetime.date]]]]:
        months = [self.monthdatescalendar(year, m) for m in range(1, 13)]
        return [months[i:i + width] for i in range(0, 12, width)]


class TextCalendar(Calendar):
    def formatday(self, day: int, weekday: int, width: int) -> str:
        return ("" if day == 0 else f"{day:2d}").center(width)

    def formatweek(self, theweek: list[tuple[int, int]], width: int) -> str:
        return " ".join(self.formatday(day, place, width) for day, place in theweek)

    def prweek(self, theweek: list[tuple[int, int]], width: int) -> None:
        print(self.formatweek(theweek, width), end="")

    def formatweekday(self, day: int, width: int) -> str:
        names = day_name if width >= 9 else day_abbr
        return names[day][:width].center(width)

    def formatweekheader(self, width: int) -> str:
        return " ".join(self.formatweekday(i, width) for i in self.iterweekdays())

    def formatmonthname(self, theyear: int, themonth: int, width: int, withyear: bool = True) -> str:
        if not 1 <= themonth <= 12:
            raise IllegalMonthError(themonth)
        text = month_name[themonth]
        return (f"{text} {theyear!r}" if withyear else text).center(width)

    def formatmonth(self, theyear: int, themonth: int, w: int = 0, l: int = 0) -> str:
        w, l = max(2, w), max(1, l)
        lines = [self.formatmonthname(theyear, themonth, 7 * (w + 1) - 1), self.formatweekheader(w)]
        lines += [self.formatweek(week, w) for week in self.monthdays2calendar(theyear, themonth)]
        return "".join(line.rstrip() + "\n" * l for line in lines)

    def prmonth(self, theyear: int, themonth: int, w: int = 0, l: int = 0) -> None:
        print(self.formatmonth(theyear, themonth, w, l), end="")

    def formatyear(self, theyear: int, w: int = 2, l: int = 1, c: int = 6, m: int = 3) -> str:
        w, l, c = max(2, w), max(1, l), max(2, c)
        wide = (w + 1) * 7 - 1
        between = " " * c
        end = "\n" * l
        text = repr(theyear).center(wide * m + c * (m - 1)).rstrip() + end
        for i, row in enumerate(self.yeardays2calendar(theyear, m)):
            months = range(m * i + 1, min(m * (i + 1) + 1, 13))
            text += end
            text += between.join(self.formatmonthname(theyear, k, wide, False).center(wide) for k in months).rstrip() + end
            text += between.join(self.formatweekheader(w).center(wide) for _ in months).rstrip() + end
            for j in range(max(len(weeks) for weeks in row)):
                week = [self.formatweek(weeks[j], w) if j < len(weeks) else "" for weeks in row]
                text += between.join(part.center(wide) for part in week).rstrip() + end
        return text

    def pryear(self, theyear: int, w: int = 0, l: int = 0, c: int = 6, m: int = 3) -> None:
        print(self.formatyear(theyear, w, l, c, m), end="")


_text = TextCalendar()


def firstweekday() -> int:
    return _text.getfirstweekday()


def setfirstweekday(firstweekday: int) -> None:
    if not 0 <= firstweekday <= 6:
        raise IllegalWeekdayError(firstweekday)
    _text.setfirstweekday(firstweekday)


def monthcalendar(year: int, month: int) -> list[list[int]]:
    return _text.monthdayscalendar(year, month)


def month(theyear: int, themonth: int, w: int = 0, l: int = 0) -> str:
    return _text.formatmonth(theyear, themonth, w, l)


def prmonth(theyear: int, themonth: int, w: int = 0, l: int = 0) -> None:
    _text.prmonth(theyear, themonth, w, l)


def calendar(theyear: int, w: int = 2, l: int = 1, c: int = 6, m: int = 3) -> str:
    return _text.formatyear(theyear, w, l, c, m)


def prcal(theyear: int, w: int = 0, l: int = 0, c: int = 6, m: int = 3) -> None:
    _text.pryear(theyear, w, l, c, m)


def weekheader(n: int) -> str:
    return _text.formatweekheader(n)


def timegm(tuple: Any) -> int:
    """The opposite of time.gmtime()."""
    year, month, day, hour, minute, second = [int(tuple[i]) for i in range(6)]
    days = datetime.date(year, month, 1).toordinal() - 719163 + day - 1
    return ((days * 24 + hour) * 60 + minute) * 60 + second
