"""Tables, charts and files."""
from __future__ import annotations

import csv
import io
from functools import singledispatch
from itertools import zip_longest
from typing import Any, Iterable, Sequence

from .model import Ship
from .simulation import Result
from .stats import Level, Tally, describe
from .units import Money, clock, span


@singledispatch
def show(value: object) -> str:
    return str(value)


@show.register
def _(value: float) -> str:
    return f"{value:,.1f}"


@show.register
def _(value: bool) -> str:
    return "yes" if value else "no"


@show.register
def _(value: None) -> str:
    return "-"


@show.register(list)
@show.register(tuple)
def _(value: Sequence[Any]) -> str:
    return ", ".join(map(show, value))


class Table:
    """Columns are as wide as they need to be; numbers go to the right."""

    def __init__(self, *titles: str) -> None:
        self.titles = titles
        self.rows: list[tuple[Any, ...]] = []

    def add(self, *cells: Any) -> Table:
        if len(cells) > len(self.titles):
            raise ValueError(f"{len(cells)} cells for {len(self.titles)} columns")
        self.rows.append(cells)
        return self

    def __str__(self) -> str:
        shown = [[show(c) for c in row] for row in self.rows]
        columns = list(zip_longest(*shown, fillvalue="")) or [()] * len(self.titles)
        widths = [max(map(len, (title, *column))) for title, column in zip_longest(self.titles, columns, fillvalue="")]
        right = [all(isinstance(row[i], (int, float, Money)) for row in self.rows if i < len(row))
                 for i in range(len(self.titles))]
        lines = [self._line(self.titles, widths, right), "  ".join("-" * w for w in widths)]
        lines += (self._line(row, widths, right) for row in shown)
        return "\n".join(lines)

    @staticmethod
    def _line(cells: Iterable[str], widths: list[int], right: list[bool]) -> str:
        done = [f"{c:>{w}}" if r else f"{c:<{w}}" for c, w, r in zip_longest(cells, widths, right, fillvalue="")]
        return "  ".join(done).rstrip()


def spark(level: Level, until: float, width: int = 60) -> str:
    """The course of a level as one line of blocks."""
    marks = " ▁▂▃▄▅▆▇█"
    values = [level.at(until * (i + 0.5) / width) for i in range(width)]
    top = max(values) or 1
    return "".join(marks[round(v / top * (len(marks) - 1))] for v in values)


def bars(result: Result, bins: int = 8, width: int = 40) -> str:
    rows = list(result.waiting.histogram(bins))
    most = max((n for *_, n in rows), default=1)
    return "\n".join(f"{span(low):>8} - {span(high):<8} {'#' * round(n / most * width)} {n}" for low, high, n in rows)


def summary(result: Result, length: float) -> str:
    done = len(result.ships)
    text = [
        f"{result.scenario}: {done} ships in {span(length)}, policy {result.policy}",
        "=" * 72,
        f"turned away      {result.turned_away}",
        f"late             {len(result.late)} ({len(result.late) / max(1, done):.1%})",
        f"trucks busy      {result.trucks:.1%}",
        f"reshuffles       {result.reshuffles}",
        f"lost to storms   {span(result.lost_to_storms)}",
        f"income           {result.income}",
    ]
    for line, cents in result.lines.most_common():
        text.append(f"  {line:<14} {Money(cents):>18}")
    text += ["", str(statistics(result)), "", "waiting for a berth", bars(result), "",
             f"queue |{spark(result.queue, length)}|", f"yard  |{spark(result.fill, length)}|"]
    return "\n".join(text)


def statistics(result: Result) -> Table:
    rows = describe([result.waiting, result.handling, result.queue, result.fill])
    keys = list(dict.fromkeys(k for row in rows.values() for k in row))
    table = Table("", *keys)
    for name, row in rows.items():
        table.add(name, *(row.get(k) for k in keys))
    return table


def ship_table(ships: Iterable[Ship]) -> Table:
    table = Table("ship", "arrival", "wait", "TEU", "urgency", "late")
    for s in sorted(ships):
        table.add(s.name, clock(s.arrival), span(s.waited), s.teu, s.urgency.name.lower(), s.late > 0)
    return table


def ships_csv(ships: Iterable[Ship]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, ["name", "arrival", "waited", "containers", "late"], lineterminator="\n")
    writer.writeheader()
    for s in ships:
        writer.writerow({"name": s.name, "arrival": round(s.arrival, 2), "waited": round(s.waited, 2),
                         "containers": len(s.cargo), "late": round(s.late, 2)})
    return out.getvalue()


def as_json(result: Result) -> dict[str, Any]:
    tallies: list[Tally | Level] = [result.waiting, result.handling, result.queue]
    return {
        "scenario": result.scenario,
        "policy": result.policy,
        "ships": [{"name": s.name, "left": round(s.left or 0, 3), "urgency": s.urgency} for s in result.ships],
        "income": result.income.cents,
        "statistics": {t.name: t.summary() for t in tallies},
        "storm": result.lost_to_storms > 0,
    }
