"""unittest: TestCase and main().

The translator lists the tests: pytocpp/plainer.py turns `unittest.main()` into `unittest.run_listed([...])`.
Not here: TestSuite, loaders and runners, mock, IsolatedAsyncioTestCase, tests of imported modules, and the
differences that Python shows line by line after `!=`.
"""
from __future__ import annotations

import re
import sys
import time
from typing import Any, Callable, Iterable, Optional


class SkipTest(Exception):
    """Raised to leave a test out."""


class _SubTestFailed(Exception):
    pass


def _short(x: Any) -> str:
    text = repr(x)
    return text if len(text) <= 80 else text[:40] + f"[{len(text) - 80} chars]" + text[-40:]


class _Raises:
    def __init__(self, case: TestCase, expected: Any, pattern: Any, msg: Any) -> None:
        self._case = case
        self._expected = expected
        self._pattern = pattern
        self._msg = msg
        self.exception: Any = None

    def __enter__(self) -> _Raises:
        return self

    def __exit__(self, kind: Any, value: Any, trace: Any) -> bool:
        if value is None:
            names = self._expected if isinstance(self._expected, tuple) else (self._expected,)
            shown = names[0].__name__ if len(names) == 1 else "(" + ", ".join(repr(n) for n in names) + ")"
            self._case._fail(self._msg, f"{shown} not raised")
        if not isinstance(value, self._expected):
            return False
        self.exception = value
        if self._pattern is not None and not re.search(self._pattern, str(value)):
            self._case._fail(self._msg, f'"{self._pattern}" does not match "{value}"')
        return True


class _SubTest:
    def __init__(self, case: TestCase, name: str) -> None:
        self._case = case
        self._name = name

    def __enter__(self) -> None:
        return None

    def __exit__(self, kind: Any, value: Any, trace: Any) -> bool:
        if value is None:
            return True
        if not isinstance(value, Exception) or isinstance(value, SkipTest):
            return False
        self._case._sub_errors.append((self._name, value))
        return True


class TestCase:
    def __init__(self, methodName: str = "runTest") -> None:
        self._name = methodName
        self._class = ""
        self._cleanups: list[Any] = []
        self._sub_errors: list[tuple[str, Any]] = []
        self.failureException = AssertionError

    def setUp(self) -> None:
        pass

    def tearDown(self) -> None:
        pass

    @classmethod
    def setUpClass(cls) -> None:
        pass

    @classmethod
    def tearDownClass(cls) -> None:
        pass

    def id(self) -> str:
        return f"__main__.{self._class}.{self._name}"

    def addCleanup(self, function: Any, /, *args: Any, **kwargs: Any) -> None:
        self._cleanups.append((function, args, kwargs))

    def doCleanups(self) -> None:
        while self._cleanups:
            function, args, kwargs = self._cleanups.pop()
            function(*args, **kwargs)

    def skipTest(self, reason: str) -> None:
        raise SkipTest(reason)

    def subTest(self, msg: Any = None, **params: Any) -> _SubTest:
        parts: list[str] = [] if msg is None else [f"[{msg}]"]
        if params:
            parts.append("(" + ", ".join(f"{k}={v!r}" for k, v in params.items()) + ")")
        return _SubTest(self, " ".join(parts) or "(<subtest>)")

    def _fail(self, msg: Any, standard: str) -> None:
        raise AssertionError(standard if msg is None else f"{standard} : {msg}")

    def fail(self, msg: Any = None) -> None:
        raise AssertionError(msg)

    def assertEqual(self, first: Any, second: Any, msg: Any = None) -> None:
        if not first == second:
            self._fail(msg, f"{_short(first)} != {_short(second)}")

    def assertNotEqual(self, first: Any, second: Any, msg: Any = None) -> None:
        if not first != second:
            self._fail(msg, f"{_short(first)} == {_short(second)}")

    def assertListEqual(self, list1: Any, list2: Any, msg: Any = None) -> None:
        self._same_kind(list1, list2, list, "list", msg)

    def assertTupleEqual(self, tuple1: Any, tuple2: Any, msg: Any = None) -> None:
        self._same_kind(tuple1, tuple2, tuple, "tuple", msg)

    def assertDictEqual(self, d1: Any, d2: Any, msg: Any = None) -> None:
        self._same_kind(d1, d2, dict, "dict", msg)

    def assertSetEqual(self, set1: Any, set2: Any, msg: Any = None) -> None:
        self.assertEqual(set1, set2, msg)

    def assertSequenceEqual(self, seq1: Any, seq2: Any, msg: Any = None) -> None:
        if len(seq1) != len(seq2) or any(a != b for a, b in zip(seq1, seq2)):
            self._fail(msg, f"Sequences differ: {_short(seq1)} != {_short(seq2)}")

    def assertMultiLineEqual(self, first: str, second: str, msg: Any = None) -> None:
        self.assertEqual(first, second, msg)

    def _same_kind(self, a: Any, b: Any, kind: Any, name: str, msg: Any) -> None:
        for x, which in ((a, "First"), (b, "Second")):
            if not isinstance(x, kind):
                self._fail(msg, f"{which} argument is not a {name}: {x!r}")
        self.assertEqual(a, b, msg)

    def assertTrue(self, expr: Any, msg: Any = None) -> None:
        if not expr:
            self._fail(msg, f"{_short(expr)} is not true")

    def assertFalse(self, expr: Any, msg: Any = None) -> None:
        if expr:
            self._fail(msg, f"{_short(expr)} is not false")

    def assertIs(self, expr1: Any, expr2: Any, msg: Any = None) -> None:
        if expr1 is not expr2:
            self._fail(msg, f"{_short(expr1)} is not {_short(expr2)}")

    def assertIsNot(self, expr1: Any, expr2: Any, msg: Any = None) -> None:
        if expr1 is expr2:
            self._fail(msg, f"unexpectedly identical: {_short(expr1)}")

    def assertIsNone(self, obj: Any, msg: Any = None) -> None:
        if obj is not None:
            self._fail(msg, f"{_short(obj)} is not None")

    def assertIsNotNone(self, obj: Any, msg: Any = None) -> None:
        if obj is None:
            self._fail(msg, "unexpectedly None")

    def assertIn(self, member: Any, container: Any, msg: Any = None) -> None:
        if member not in container:
            self._fail(msg, f"{_short(member)} not found in {_short(container)}")

    def assertNotIn(self, member: Any, container: Any, msg: Any = None) -> None:
        if member in container:
            self._fail(msg, f"{_short(member)} unexpectedly found in {_short(container)}")

    def assertIsInstance(self, obj: Any, cls: Any, msg: Any = None) -> None:
        if not isinstance(obj, cls):
            self._fail(msg, f"{_short(obj)} is not an instance of {cls!r}")

    def assertNotIsInstance(self, obj: Any, cls: Any, msg: Any = None) -> None:
        if isinstance(obj, cls):
            self._fail(msg, f"{_short(obj)} is an instance of {cls!r}")

    def assertLess(self, a: Any, b: Any, msg: Any = None) -> None:
        if not a < b:
            self._fail(msg, f"{_short(a)} not less than {_short(b)}")

    def assertLessEqual(self, a: Any, b: Any, msg: Any = None) -> None:
        if not a <= b:
            self._fail(msg, f"{_short(a)} not less than or equal to {_short(b)}")

    def assertGreater(self, a: Any, b: Any, msg: Any = None) -> None:
        if not a > b:
            self._fail(msg, f"{_short(a)} not greater than {_short(b)}")

    def assertGreaterEqual(self, a: Any, b: Any, msg: Any = None) -> None:
        if not a >= b:
            self._fail(msg, f"{_short(a)} not greater than or equal to {_short(b)}")

    def assertAlmostEqual(self, first: Any, second: Any, places: Any = None, msg: Any = None, delta: Any = None) -> None:
        if first == second:
            return
        if delta is not None and places is not None:
            raise TypeError("specify delta or places not both")
        diff = abs(first - second)
        if delta is not None:
            if diff > delta:
                self._fail(msg, f"{_short(first)} != {_short(second)} within {_short(delta)} delta ({_short(diff)} difference)")
            return
        places = 7 if places is None else places
        if round(diff, places) != 0:
            self._fail(msg, f"{_short(first)} != {_short(second)} within {places} places ({_short(diff)} difference)")

    def assertNotAlmostEqual(self, first: Any, second: Any, places: Any = None, msg: Any = None, delta: Any = None) -> None:
        if delta is not None:
            if first == second or abs(first - second) <= delta:
                self._fail(msg, f"{_short(first)} == {_short(second)} within {_short(delta)} delta")
            return
        places = 7 if places is None else places
        if first == second or round(abs(first - second), places) == 0:
            self._fail(msg, f"{_short(first)} == {_short(second)} within {places} places")

    def assertRegex(self, text: str, expected_regex: str, msg: Any = None) -> None:
        if not re.search(expected_regex, text):
            self._fail(msg, f"Regex didn't match: {expected_regex!r} not found in {text!r}")

    def assertNotRegex(self, text: str, unexpected_regex: str, msg: Any = None) -> None:
        found = re.search(unexpected_regex, text)
        if found:
            self._fail(msg, f"Regex matched: {found.group()!r} matches {unexpected_regex!r} in {text!r}")

    def assertCountEqual(self, first: Any, second: Any, msg: Any = None) -> None:
        left = list(second)
        extra = []
        for x in first:
            if x in left:
                left.remove(x)
            else:
                extra.append(x)
        if left or extra:
            self._fail(msg, "Element counts were not equal")

    def assertRaises(self, expected_exception: Any, *args: Any, **kwargs: Any) -> Any:
        return self._raises(expected_exception, None, args, kwargs)

    def assertRaisesRegex(self, expected_exception: Any, expected_regex: str, *args: Any, **kwargs: Any) -> Any:
        return self._raises(expected_exception, expected_regex, args, kwargs)

    def _raises(self, expected: Any, pattern: Any, args: Any, kwargs: Any) -> Any:
        if not args:
            return _Raises(self, expected, pattern, kwargs.get("msg"))
        with _Raises(self, expected, pattern, None):
            args[0](*args[1:], **kwargs)
        return None


class Test:
    """One test method, as the translator lists it."""

    def __init__(self, name: str, run: Any, skip: Any, expected_failure: bool, doc: str) -> None:
        self.name = name
        self.run = run
        self.skip = skip
        self.expected_failure = expected_failure
        self.doc = doc


class _Outcome:
    def __init__(self) -> None:
        self.problems: list[tuple[str, str, Any]] = []        # kind, title, exception
        self.skipped = 0
        self.expected = 0
        self.surprises: list[str] = []
        self.ran = 0


def _kind(error: Any) -> str:
    return "FAIL" if isinstance(error, AssertionError) else "ERROR"


def _run_one(case: Any, test: Test, title: str, outcome: _Outcome) -> str:
    found: list[tuple[str, str, Any]] = []
    try:
        try:
            case.setUp()
            try:
                test.run(case)
            except SkipTest:
                raise
            except Exception as e:
                found.append((_kind(e), title, e))
            try:
                case.tearDown()
            except Exception as e:
                found.append((_kind(e), title, e))
        finally:
            case.doCleanups()
    except SkipTest as e:
        outcome.skipped += 1
        return f"skipped {str(e)!r}"
    except Exception as e:
        found.append((_kind(e), title, e))
    for name, error in case._sub_errors:
        found.append((_kind(error), f"{title} {name}", error))
    if test.expected_failure:
        if found:
            outcome.expected += 1
            return "expected failure"
        outcome.surprises.append(title)
        return "unexpected success"
    outcome.problems += found
    return "ok" if not found else "ERROR" if any(k == "ERROR" for k, _, _ in found) else "FAIL"


_LETTERS = {"ok": ".", "FAIL": "F", "ERROR": "E", "expected failure": "x", "unexpected success": "u"}


def run_listed(classes: list[Any], verbosity: int = 1, exit: bool = True, failfast: bool = False, argv: Any = None) -> None:
    """classes: (name, make, tests, set up the class, tear it down, why it is skipped)"""
    words = (sys.argv if argv is None else argv)[1:]
    if "-v" in words or "--verbose" in words:
        verbosity = 2
    if "-q" in words or "--quiet" in words:
        verbosity = 0
    failfast = failfast or "-f" in words or "--failfast" in words
    only = [w for w in words if not w.startswith("-")]
    outcome = _Outcome()
    start = time.perf_counter()
    sys.stdout.flush()
    known = {name for name, *_ in classes} | {f"{c[0]}.{t.name}" for c in classes for t in c[2]}
    for w in only:
        if w not in known:
            print(f"unittest: there is no test {w!r}", file=sys.stderr)
            sys.exit(2)
    plan: list[Any] = []                                      # (class, the name that asked for it)
    for w in only or [""]:
        plan += [(c, w) for c in classes if w in ("", c[0]) or w.startswith(c[0] + ".")]
    for (name, make, tests, set_up, tear_down, why), word in plan:
        chosen = [t for t in tests if word in ("", name, f"{name}.{t.name}")]
        if not chosen:
            continue
        broken: Any = None
        if why is None:
            try:
                set_up()
            except SkipTest as e:
                why = str(e)
            except Exception as e:
                broken = e
        if broken is not None:
            outcome.problems.append(("ERROR", f"setUpClass (__main__.{name})", broken))
            if verbosity == 1:
                print("E", end="", file=sys.stderr)
            continue
        for test in chosen:
            title = f"{test.name} (__main__.{name}.{test.name})"
            if test.doc:
                title += "\n" + test.doc
            if verbosity > 1:
                print(title, end=" ... ", file=sys.stderr, flush=True)
            reason = why if why is not None else test.skip
            outcome.ran += 1
            before = len(outcome.problems)
            if reason is not None:
                outcome.skipped += 1
                result = f"skipped {reason!r}"
            else:
                case = make()
                case._name = test.name
                case._class = name
                result = _run_one(case, test, title, outcome)
            sys.stdout.flush()
            if verbosity > 1:
                new = outcome.problems[before:]
                if new and new[0][1] != title:
                    print(file=sys.stderr)                    # only parts of it failed
                    for kind, part, _ in new:
                        print(f"  {part} ... {kind}", file=sys.stderr)
                else:
                    print(result, file=sys.stderr)
            elif verbosity == 1:
                failed = "".join(k[0] for k, _, _ in outcome.problems[before:])
                print(failed or _LETTERS.get(result, "s"), end="", file=sys.stderr, flush=True)
            if failfast and outcome.problems:
                break
        if why is None:
            try:
                tear_down()
            except Exception as e:
                outcome.problems.append(("ERROR", f"tearDownClass (__main__.{name})", e))
        if failfast and outcome.problems:
            break
    _report(outcome, time.perf_counter() - start, verbosity)
    if exit:
        sys.exit(5 if outcome.ran == 0 and not outcome.problems else 1 if outcome.problems or outcome.surprises else 0)


def _report(outcome: _Outcome, seconds: float, verbosity: int) -> None:
    err = sys.stderr
    if verbosity:
        print(file=err)
    for wanted in ("ERROR", "FAIL"):
        for kind, title, error in outcome.problems:
            if kind == wanted:
                text = str(error)
                print("=" * 70, f"{kind}: {title}", "-" * 70, "Traceback (most recent call last):",
                      type(error).__name__ + (f": {text}" if text else ""), "", sep="\n", file=err)
    print("-" * 70, file=err)
    print(f"Ran {outcome.ran} test{'' if outcome.ran == 1 else 's'} in {seconds:.3f}s\n", file=err)
    failures = sum(k == "FAIL" for k, _, _ in outcome.problems)
    errors = len(outcome.problems) - failures
    counts = [("failures", failures), ("errors", errors), ("skipped", outcome.skipped),
              ("expected failures", outcome.expected), ("unexpected successes", len(outcome.surprises))]
    notes = ", ".join(f"{n}={c}" for n, c in counts if c)
    word = "FAILED" if outcome.problems or outcome.surprises else "NO TESTS RAN" if outcome.ran == 0 else "OK"
    print(word + (f" ({notes})" if notes else ""), file=err)
