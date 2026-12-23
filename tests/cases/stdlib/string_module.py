import string

print(string.ascii_lowercase)
print(string.ascii_uppercase)
print(string.digits, string.hexdigits, string.octdigits)
print(string.punctuation)
print(repr(string.whitespace))
print(string.ascii_letters[20:32], len(string.printable))


def caesar(text: str, shift: int) -> str:
    out = []
    for ch in text:
        for alphabet in (string.ascii_lowercase, string.ascii_uppercase):
            if ch in alphabet:
                ch = alphabet[(alphabet.index(ch) + shift) % 26]
                break
        out.append(ch)
    return "".join(out)


secret = caesar("Hello, World! zZ", 3)
print(secret, caesar(secret, -3))
table = str.maketrans("abc", "xyz", "!")
print("aabbcc!cab".translate(table))
clean = "".join(c for c in "Don't stop -- ever." if c not in string.punctuation)
print(clean.split())
print(string.capwords("  the   OLD man and the sea "))
