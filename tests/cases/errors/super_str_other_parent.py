# expect-error: reaches KeyError.__str__
class Low(Exception):
    def __str__(self): return "low:" + super().__str__()
class Mix(Low, KeyError): pass
print(Mix("k"))
