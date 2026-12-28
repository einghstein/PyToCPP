class Red:
    name = "red"
    def __init__(self) -> None:
        self.level = 1


class Blue:
    name = "blue"


current = Red()


def turn() -> None:
    import state
    state.current = Blue()
