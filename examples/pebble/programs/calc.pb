# A calculator, written in Pebble: a language inside a language.
record Token(kind, value)
record Reader(tokens, at = 0) {
    fn peek() => self.at < len(self.tokens) ? self.tokens[self.at].value : nil
    fn next() {
        self.at += 1
        return self.tokens[self.at - 1]
    }
    fn expression() {
        let value = self.term()
        while self.peek() in ["+", "-"] {
            value = self.next().value == "+" ? value + self.term() : value - self.term()
        }
        return value
    }
    fn term() {
        let value = self.factor()
        while self.peek() in ["*", "/"] {
            value = self.next().value == "*" ? value * self.factor() : value / self.factor()
        }
        return value
    }
    fn factor() {
        let token = self.next()
        if token.kind == "number" { return token.value }
        if token.value == "-" { return -self.factor() }
        if token.value != "(" { throw error("syntax", "unexpected {token.value}") }
        let value = self.expression()
        assert(self.next().value == ")", "a ) is missing")
        return value
    }
}

fn tokenize(text) {
    let tokens, i = [[], 0]
    while i < len(text) {
        let c = text[i]
        if c.is_digit() {
            let digits = ""
            while i < len(text) and (text[i].is_digit() or text[i] == ".") {
                digits += text[i]
                i += 1
            }
            tokens.push(Token("number", "." in digits ? float(digits) : int(digits)))
            continue
        }
        if c in "+-*/()" {
            tokens.push(Token("symbol", c))
        } elif c != " " {
            throw error("syntax", "what is {c}?")
        }
        i += 1
    }
    return tokens
}

fn calculate(text) => Reader(tokenize(text)).expression()

for text in ["1 + 2 * 3", "(1 + 2) * 3", "-(4 - 6) / 4", "2.5 * 4 - 1", "10 / (5 - 5)", "2 $ 3", "1 + )"] {
    try { print("{text} = {calculate(text)}") } catch problem { print("{text}: {problem}") }
}
# prints: 1 + 2 * 3 = 7
# prints: (1 + 2) * 3 = 9
# prints: -(4 - 6) / 4 = 0.5
# prints: 2.5 * 4 - 1 = 9.0
# prints: 10 / (5 - 5): value error: division by zero
# prints: 2 $ 3: syntax error: what is $?
# prints: 1 + ): syntax error: unexpected )
