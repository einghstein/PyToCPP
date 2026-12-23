def returns_in_finally():
    try:
        return "from try"
    finally:
        print("cleanup 1")


def finally_overrides():
    try:
        raise ValueError("lost")
    finally:
        return "from finally"


def except_return(x):
    log = []
    try:
        log.append("try")
        y = 10 // x
    except ZeroDivisionError as e:
        log.append("except " + str(e))
        return log
    else:
        log.append("else " + str(y))
        return log
    finally:
        log.append("finally")


print(returns_in_finally())
print(finally_overrides())
print(except_return(0))
print(except_return(3))

for i in range(6):
    try:
        if i == 1:
            continue
        if i == 4:
            break
        if i == 2:
            raise KeyError(i)
        print("body", i)
    except KeyError as e:
        print("caught", e)
        continue
    finally:
        print("finally", i)
print("after", i)

count = 0
while count < 5:
    count += 1
    try:
        try:
            if count % 2 == 0:
                raise ValueError(f"even {count}")
        finally:
            print("inner finally", count)
    except ValueError as err:
        print("outer caught", err)
        if count == 4:
            break
print("count", count)

try:
    try:
        int("x")
    except ValueError:
        raise RuntimeError("wrapped")
except RuntimeError as e:
    print("got", e)

try:
    try:
        [1][5]
    except IndexError:
        print("reraising")
        raise
except (KeyError, IndexError) as e:
    print(type(e).__name__, e)
