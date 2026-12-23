print(True + True, True * 3, False - 1, True / 2, -True, ~True)
print(True == 1, True is True, 1 == 1.0 == True, bool("False"), bool(""), bool(0.0), bool([0]), bool({}))
print(sum([True, False, True]), [False, True][True], "ab"[False])
print(int(True), str(True), float(False), repr(None), str(None))
print(not None, not [], not [None], None is None, None == 0, None == False)
print(True & False, True | False, True ^ True, True & 1, type(True & True).__name__, type(True & 1).__name__)
print(isinstance(True, int), isinstance(True, bool), isinstance(1, bool), type(True).__name__)
print(0 or "default", "" or 0 or None, 5 and 7, 0 and 7, [] or [1], None and 1)
print(1 < 2 < 3, 1 < 3 < 2, 1 == 1 != 2, 3 > 2 >= 2, not 1 == 2)
print(max(True, False), sorted([True, False, True]), {True: "a"}.get(1), any([]), all([]))
print(any([0, "", 3]), all([1, "a", 0.5]), any(x > 2 for x in [1, 2, 3]), all(x > 2 for x in [3, 4]))
value = None
if value is None:
    value = 3
print(value)


def truth(x):
    if x:
        return "truthy"
    return "falsy"


print(truth(0), truth(-1), truth(""), truth(" "), truth([]), truth([[]]), truth(None), truth(0.0), truth((0,)))
flag = True
flag &= False
print(flag)
flag |= 3 > 2
print(flag, f"{flag}", str(flag).lower())
