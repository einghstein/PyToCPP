from dataclasses import dataclass


@dataclass
class Token:
    kind: str
    text: str


class ParseError(Exception):
    pass


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    while i < len(source):
        ch = source[i]
        if ch.isspace():
            i += 1
        elif ch.isdigit():
            j = i
            while j < len(source) and (source[j].isdigit() or source[j] == "."):
                j += 1
            tokens.append(Token("num", source[i:j]))
            i = j
        elif ch in "+-*/()^":
            tokens.append(Token("op", ch))
            i += 1
        else:
            raise ParseError(f"bad character {ch!r} at {i}")
    tokens.append(Token("end", ""))
    return tokens


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> str:
        return self.tokens[self.pos].text

    def take(self) -> Token:
        self.pos += 1
        return self.tokens[self.pos - 1]

    def expr(self) -> float:
        value = self.term()
        while self.peek() in ("+", "-"):
            if self.take().text == "+":
                value += self.term()
            else:
                value -= self.term()
        return value

    def term(self) -> float:
        value = self.factor()
        while self.peek() in ("*", "/"):
            if self.take().text == "*":
                value *= self.factor()
            else:
                value /= self.factor()
        return value

    def factor(self) -> float:
        base = self.unary()
        if self.peek() == "^":
            self.take()
            return base ** self.factor()
        return base

    def unary(self) -> float:
        token = self.take()
        if token.text == "-":
            return -self.unary()
        if token.text == "(":
            value = self.expr()
            if self.take().text != ")":
                raise ParseError("expected )")
            return value
        if token.kind == "num":
            return float(token.text)
        raise ParseError(f"unexpected {token.text or 'end of input'}")


for source in ["1 + 2 * 3", "(4 - 1) ^ 2 / 3", "2^3^2", "-(3 + 4) * 2", "10 / 4 - 1.5",
               "1 / (2 - 2)", "1 +", "(2 * 3", "2 $ 3"]:
    try:
        parser = Parser(tokenize(source))
        print(f"{source!r:>18} = {parser.expr()}")
    except ParseError as e:
        print(f"{source!r:>18} error: {e}")
    except ZeroDivisionError:
        print(f"{source!r:>18} divides by zero")
print(tokenize("7*(1)"))
