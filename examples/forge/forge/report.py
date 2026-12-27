"""Results for people and for other programs."""
from __future__ import annotations

import calendar
import json
import os
import platform
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Any, Iterable, Sequence

from .model import Outcome, Status


def table(rows: Sequence[Sequence[object]], header: Sequence[str]) -> list[str]:
    """Columns as wide as they need to be; numbers to the right."""
    texts = [[str(cell) for cell in row] for row in rows]
    widths = [max(len(title), *(len(row[i]) for row in texts)) if texts else len(title) for i, title in enumerate(header)]
    right = [all(isinstance(row[i], (int, float)) for row in rows) for i in range(len(header))]

    def line(cells: Sequence[str]) -> str:
        return "  ".join(f"{c:>{w}}" if r else f"{c:<{w}}" for c, w, r in zip(cells, widths, right)).rstrip()

    return [line(header), line(["-" * w for w in widths]), *map(line, texts)]


def totals(outcomes: Iterable[Outcome]) -> str:
    counts = Counter(o.status for o in outcomes)
    parts = [f"{counts[status]} {status.value}" for status in Status if counts[status]]
    return ", ".join(parts) or "nothing to do"


def as_xml(outcomes: Sequence[Outcome], run: str, when: str) -> str:
    """The format of JUnit, which many tools can read."""
    failed = sum(o.status is Status.FAILED for o in outcomes)
    skipped = sum(o.status is Status.SKIPPED for o in outcomes)
    suite = ET.Element("testsuite", name="forge", id=run, timestamp=when, tests=str(len(outcomes)),
                       failures=str(failed), skipped=str(skipped))
    for outcome in outcomes:
        case = ET.SubElement(suite, "testcase", {"name": outcome.task, "time": f"{outcome.seconds:.3f}"})
        if outcome.status is Status.FAILED:
            ET.SubElement(case, "failure", message=outcome.error).text = outcome.output or None
        elif outcome.status is Status.SKIPPED:
            ET.SubElement(case, "skipped", message=outcome.error)
        elif outcome.output:
            ET.SubElement(case, "system-out").text = outcome.output
    ET.indent(suite)
    return ET.tostring(suite, encoding="unicode") + "\n"


def read_xml(path: str) -> list[tuple[str, str]]:
    """Task and result of each case in a report."""
    results = []
    for case in ET.parse(path).getroot().iterfind("testcase"):
        kind = next((child.tag for child in case if child.tag in ("failure", "skipped")), "passed")
        results.append((case.get("name", "?"), kind))
    return results


def as_json(outcomes: Iterable[Outcome]) -> str:
    return json.dumps([{"task": o.task, "status": o.status.value, "error": o.error or None,
                        "reason": o.reason._asdict() if o.reason else None} for o in outcomes], indent=2)


def month_view(history: list[dict[str, Any]], year: int, month: int) -> list[str]:
    """A calendar with the number of runs under each day."""
    runs: Counter[int] = Counter()
    bad: set[int] = set()
    for entry in history:
        y, m, d = (int(part) for part in entry["when"][:10].split("-"))
        if (y, m) == (year, month):
            runs[d] += 1
            if "failed" in entry["tasks"].values():
                bad.add(d)
    lines = [f"{calendar.month_name[month]} {year}".center(34).rstrip(), " ".join(f"{n:>4}" for n in calendar.day_abbr)]
    for week in calendar.monthcalendar(year, month):
        lines.append(" ".join(f"{day:>4}" if day else "    " for day in week).rstrip())
        if any(day in runs for day in week if day):
            cells = (f"{runs[day]}{'!' if day in bad else 'x'}" if day in runs else "" for day in week)
            lines.append(" ".join(f"{cell:>4}" for cell in cells).rstrip())
    return lines


def doctor(root: str) -> list[tuple[str, str]]:
    """What a bug report should say."""
    facts = [("system", platform.system()), ("machine", platform.machine()),
             ("python", platform.python_implementation()), ("processors", str(os.cpu_count() or "?"))]
    for program in ("sh", "cat", "no-such-program"):
        facts.append((program, "found" if shutil.which(program) else "missing"))
    facts.append(("folder can be written", "yes" if os.access(root, os.W_OK) else "no"))
    return facts
