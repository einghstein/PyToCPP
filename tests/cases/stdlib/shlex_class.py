"""shlex.shlex with its settings, on made-up and real lines."""
import random
import shlex

rng = random.Random(9)


def tokens(text, posix, split):
    lexer = shlex.shlex(text, posix=posix)
    lexer.whitespace_split = split
    out = []
    try:
        for token in lexer:
            out.append((token, lexer.lineno))
    except ValueError as e:
        out.append((str(e), lexer.lineno))
    return out


for line in ('NAME="Debian GNU/Linux"\nID=debian # note\n', "a 'b c' \\d \"e\\\"f\"", "x=1;y=(2)", "'open", "back\\"):
    for posix in (True, False):
        print(tokens(line, posix, True), tokens(line, posix, False))
total = 0
for _ in range(3000):
    text = "".join(rng.choice("ab \n\t'\"\\#=.,-é") for _ in range(rng.randrange(14)))
    for token, number in tokens(text, rng.random() < 0.6, rng.random() < 0.5):
        for c in token:
            total = (total * 31 + ord(c) + number) % 1_000_003
print(total)
lexer = shlex.shlex("one two")
lexer.push_token("zero")
lexer.wordchars += "."
print(lexer.get_token(), lexer.get_token(), lexer.get_token(), repr(lexer.get_token()))
