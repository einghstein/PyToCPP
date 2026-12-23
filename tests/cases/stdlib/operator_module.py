import operator
from operator import attrgetter, itemgetter


class Book:
    def __init__(self, title, year, pages):
        self.title, self.year, self.pages = title, year, pages

    def __repr__(self):
        return f"{self.title}({self.year})"


books = [Book("Dune", 1965, 412), Book("Emma", 1815, 474), Book("Solaris", 1961, 204), Book("Ubik", 1965, 202)]
print(sorted(books, key=attrgetter("year", "title")))
print(max(books, key=attrgetter("pages")))
rows = [("bo", 3, 9), ("al", 3, 2), ("cy", 1, 5)]
print(sorted(rows, key=itemgetter(1)))
print(sorted(rows, key=itemgetter(1, 2)))
print(list(map(itemgetter(0), rows)), itemgetter(2, 0)(rows[0]))
ops = [operator.add, operator.sub, operator.mul, operator.truediv, operator.floordiv, operator.mod,
       operator.pow, operator.eq, operator.lt, operator.ge]
for f in ops:
    print(f(17, 5), end=" ")
print()
print(operator.neg(4), operator.not_([]), operator.contains([1, 2], 2), operator.getitem("abc", 1))
print(list(map(operator.add, [1, 2, 3], [10, 20, 30])))
