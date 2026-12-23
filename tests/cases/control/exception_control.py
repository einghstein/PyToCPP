class Retry(Exception):
    def __init__(self, attempt):
        super().__init__(f"attempt {attempt} failed")
        self.attempt = attempt


def flaky(state):
    state["calls"] += 1
    if state["calls"] < 4:
        raise Retry(state["calls"])
    return "success"


state = {"calls": 0}
result = None
while True:
    try:
        result = flaky(state)
    except Retry as r:
        print(r, r.attempt, r.args)
        continue
    else:
        print("no error")
        break
    finally:
        print("calls so far", state["calls"])
print(result)


def parse_all(items):
    good, bad = [], []
    for item in items:
        try:
            good.append(int(item))
        except (ValueError, TypeError) as e:
            bad.append((item, type(e).__name__))
    return good, bad


good, bad = parse_all(["1", "2.5", " 30 ", None, "-4", "x1", "1_000"])
print(good)
print(bad)

try:
    raise Retry(9)
except Exception as e:
    print(isinstance(e, Retry), isinstance(e, ValueError), str(e), repr(ValueError("a", 2)))
try:
    {}["missing"]
except LookupError as e:
    print("lookup", repr(e), e)
