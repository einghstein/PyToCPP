class Animal:
    def __init__(self, name): self.name = name
class Swims:
    depth = 3
    def swim(self): return f"swims {self.depth}"
class Flies:
    def fly(self): return "flies"
class Duck(Animal, Swims, Flies): pass
class Fish(Animal, Swims):
    depth = 100
class Dog(Animal): pass
zoo: list[Animal] = [Duck("donald"), Fish("nemo"), Dog("rex")]
for a in zoo:
    if isinstance(a, Swims):
        print(a.name, a.swim(), a.depth)
    if isinstance(a, Flies):
        print(a.name, a.fly())
    elif not isinstance(a, Swims):
        print(a.name, "stays")
