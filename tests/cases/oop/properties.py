class Temperature:
    def __init__(self, celsius: float = 0.0) -> None:
        self.celsius = celsius

    @property
    def celsius(self) -> float:
        return self._celsius

    @celsius.setter
    def celsius(self, value: float) -> None:
        if value < -273.15:
            raise ValueError(f"{value} is below absolute zero")
        self._celsius = value

    @property
    def fahrenheit(self) -> float:
        return self._celsius * 9 / 5 + 32

    @fahrenheit.setter
    def fahrenheit(self, value: float) -> None:
        self.celsius = (value - 32) * 5 / 9


class Account:
    def __init__(self, owner: str) -> None:
        self.owner = owner
        self._history: list[int] = []

    @property
    def balance(self) -> int:
        return sum(self._history)

    @property
    def history(self) -> tuple[int, ...]:
        return tuple(self._history)

    def move(self, amount: int) -> None:
        self._history.append(amount)


t = Temperature(25.0)
print(t.celsius, t.fahrenheit)
t.fahrenheit = 212.0
print(t.celsius)
t.celsius += 0.5
print(t.celsius, t.fahrenheit)
try:
    t.celsius = -300.0
except ValueError as e:
    print(e)
print(t.celsius)
acct = Account("kim")
acct.move(50)
acct.move(-20)
print(acct.balance, acct.history, acct.owner)
try:
    acct.balance = 5
except AttributeError:
    print("read only")
