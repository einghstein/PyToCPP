class AppError(Exception):
    pass
class Coded(AppError):
    def __init__(self, code):
        super().__init__(f"code {code}")
        self.code = code
def fail(kind, *args):
    raise kind(*args)
def fail1(kind, text):
    raise kind(text)
for err in (AppError, ValueError, KeyError):
    try:
        raise err("inner")
    except Exception as e:
        print(type(e).__name__, e)
for err in [AppError, ValueError]:
    try:
        raise err
    except Exception as e:
        print(type(e).__name__, repr(e))
    try:
        fail1(err, "t")
    except Exception as e:
        print(type(e).__name__, repr(e))
table = {"a": AppError, "v": ValueError, "o": OSError}
for k in table:
    try:
        raise table[k](2, "two")
    except Exception as e:
        print(k, type(e).__name__, repr(e))
for args in ((AppError,), (AppError, 1), (ValueError, 1, 2), (Coded, 5)):
    try:
        fail(*args)
    except Exception as e:
        print(type(e).__name__, repr(e), e.args)
