from dataclasses import dataclass, field


class InsufficientFunds(Exception):
    pass


@dataclass
class Account:
    number: int
    owner: str
    balance: int = 0
    log: list[str] = field(default_factory=list)

    def deposit(self, amount: int) -> None:
        if amount <= 0:
            raise ValueError("deposit must be positive")
        self.balance += amount
        self.log.append(f"+{amount}")

    def withdraw(self, amount: int) -> None:
        if amount > self.balance:
            raise InsufficientFunds(f"{self.owner} has only {self.balance}")
        self.balance -= amount
        self.log.append(f"-{amount}")


class SavingsAccount(Account):
    def withdraw(self, amount: int) -> None:
        if self.balance - amount < 100:
            raise InsufficientFunds("savings must keep 100")
        super().withdraw(amount)


class Bank:
    def __init__(self) -> None:
        self.accounts: dict[int, Account] = {}
        self.next_number = 1000

    def open(self, owner: str, initial: int, savings: bool = False) -> Account:
        cls = SavingsAccount if savings else Account
        account = cls(self.next_number, owner)
        account.deposit(initial)
        self.accounts[account.number] = account
        self.next_number += 1
        return account

    def transfer(self, src: int, dst: int, amount: int) -> bool:
        try:
            target = self.accounts[dst]
            self.accounts[src].withdraw(amount)
            target.deposit(amount)
        except KeyError as e:
            print("no such account", e)
            return False
        except (InsufficientFunds, ValueError) as e:
            print("transfer failed:", e)
            return False
        return True


bank = Bank()
bank.open("ana", 500)
bank.open("ben", 300, savings=True)
bank.open("cy", 50)
for src, dst, amount in [(1000, 1001, 200), (1001, 1002, 450), (1001, 1002, 400),
                         (1002, 1000, 1000), (1000, 9999, 1), (1002, 1000, -5), (1002, 1000, 450)]:
    print(src, dst, amount, bank.transfer(src, dst, amount))
for acct in sorted(bank.accounts.values(), key=lambda a: (-a.balance, a.owner)):
    print(type(acct).__name__, acct.number, acct.owner, acct.balance, ",".join(acct.log))
print("total", sum(a.balance for a in bank.accounts.values()))
