for n in (1, 2, 3, 4, 10, 11, 13, 17, 20, 21, 32, 104, 110, 111, 5, 99):
    try:
        raise OSError(n, "text", "file")
    except PermissionError as e:
        print("permission", type(e).__name__, e, e.errno)
    except ConnectionError as e:
        print("connection", type(e).__name__, e)
    except OSError as e:
        print(type(e).__name__, e, e.strerror, e.filename)
print(type(OSError(2)).__name__, type(OSError("a", "b")).__name__, type(IOError(2, "x")).__name__)
class Own(OSError): pass
print(type(Own(2, "x")).__name__, Own(2, "x"))
