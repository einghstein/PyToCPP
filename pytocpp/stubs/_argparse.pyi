# The class of the results of argparse; pytocpp/library/argparse.py does the rest.
from _pytocpp import open, ref

@ref
@open
class Namespace:
    def __init__(self, **kwargs: Any) -> None: ...
    def __contains__(self, key: str) -> bool: ...

def terminal_columns() -> int: ...
