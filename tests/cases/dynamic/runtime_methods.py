import random
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import threading


def use(box):
    r, p, m, ex, d, t, th, cond, bar = box
    r.seed(5)
    print(r.choices([1, 2, 3], [1, 2, 3]), r.choices("abc", k=4), r.choices([1, 2], cum_weights=[1, 5], k=3))
    print(round(r.triangular(0, 1, 0.5), 6), round(r.expovariate(2), 6), round(r.betavariate(1, 2), 6),
          round(r.gammavariate(1, 2), 6), round(r.lognormvariate(0, 1), 6))
    state = r.getstate()
    a = r.random()
    r.setstate(state)
    print(a == r.random())
    print(p.findall("a1 b22"), p.sub("#", "a1 b22"), p.sub("#", "a1 b22", count=1), p.split("a1b22c"), p.search("x9").group())
    print([x.start() for x in p.finditer("1 2 3")], p.match("x"), p.fullmatch("12").span(), p.pattern, p.flags, p.subn("-", "1 2"), p.groupindex)
    print(m.expand(r"<\1>"), m.group(1), m.start(), m.string, m.lastindex)
    f = ex.submit(lambda: 6 * 7)
    print(f.result(), f.done(), f.cancelled(), f.exception(), list(ex.map(lambda x: x + 1, [1, 2])))
    print(d.replace(year=2020), d.isocalendar()[1], d.ctime(), t.replace(hour=1), t.timestamp() == t.timestamp())
    with cond:
        print(cond.wait_for(lambda: True))
    print(bar.parties, bar.n_waiting, bar.broken)
    print("abc".translate(str.maketrans("ab", "xy")))
    print(list(ex.map(lambda x, y: x * y, [1, 2, 3], (4, 5))))
    seen = []
    f.add_done_callback(lambda g: seen.append(g.result()))
    ex.shutdown()
    print(seen)


use([random.Random(3), re.compile(r"\d+"), re.search(r"(b)", "abc"), ThreadPoolExecutor(2), date(2024, 3, 5),
     datetime(2024, 3, 5, 6, 7), threading.Thread(target=print), threading.Condition(), threading.Barrier(2)])
