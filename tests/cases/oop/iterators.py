class Countdown:
    def __init__(self, start):
        self.current = start

    def __iter__(self):
        return self

    def __next__(self):
        if self.current <= 0:
            raise StopIteration
        self.current -= 1
        return self.current + 1


class Deck:
    def __init__(self, cards):
        self.cards = list(cards)

    def __iter__(self):
        for card in self.cards:
            yield card

    def __len__(self):
        return len(self.cards)

    def __contains__(self, card):
        print("  contains check", card)
        return card in self.cards


c = Countdown(4)
print(next(c))
print(list(c))
print(list(c))
deck = Deck(["A", "K", "Q"])
for x in deck:
    for y in deck:
        if x < y:
            print(x, y)
print(len(deck), "K" in deck, "J" not in deck)
print(sorted(deck), max(deck), list(enumerate(deck)))
first, *others = deck
print(first, others)
print(sum(Countdown(10)), list(zip(Countdown(3), deck)))
it = iter(deck)
print(next(it), next(it), next(it), next(it, "empty"))
print(bool(Deck([])), bool(deck))
