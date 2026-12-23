class InsufficientFunds(Exception):
    def __init__(self, balance, amount):
        super().__init__(f"balance {balance}, requested {amount}")
        self.balance = balance


class Wallet:
    def __init__(self):
        self.balance = 0

    def add(self, n):
        self.balance += n

    def spend(self, n):
        if n > self.balance:
            raise InsufficientFunds(self.balance, n)
        self.balance -= n


w = Wallet()
w.add(100)
for amount in [30, 50, 40]:
    print("spending", amount)
    w.spend(amount)
    print("left", w.balance)
