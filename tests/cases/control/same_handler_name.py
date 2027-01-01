for x in (ValueError("v"), OSError("o"), KeyboardInterrupt()):
    try: raise x
    except ValueError as e: print("V", e)
    except BaseException as e: print("B", repr(e))
