def wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        while len(word) > width:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:width])
            word = word[width:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def justify(line: str, width: int) -> str:
    words = line.split()
    if len(words) == 1:
        return line.ljust(width)
    gaps = len(words) - 1
    spaces, extra = divmod(width - sum(map(len, words)), gaps)
    out = ""
    for i, word in enumerate(words[:-1]):
        out += word + " " * (spaces + (1 if i < extra else 0))
    return out + words[-1]


TEXT = ("It was the best of times, it was the worst of times; it was the age of wisdom, "
        "it was the age of foolishness, and an extraordinarily-long-hyphenated-word appeared.")
for width in [12, 24, 40]:
    print("=" * width)
    lines = wrap(TEXT, width)
    for line in lines[:-1]:
        print("|" + justify(line, width) + "|")
    print("|" + lines[-1].center(width, ".") + "|")
    print(len(lines), max(len(x) for x in lines))
print(wrap("", 10), wrap("   ", 3))
