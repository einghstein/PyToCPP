class Vehicle:
    wheels = 0

    def __init__(self, name, speed=10):
        self.name = name
        self.speed = speed
        self.odometer = 0

    def drive(self, hours):
        self.odometer += self.speed * hours
        return self

    def describe(self):
        return f"{self.kind()} {self.name}: {self.wheels} wheels, {self.odometer} km"

    def kind(self):
        return "vehicle"


class Car(Vehicle):
    wheels = 4

    def __init__(self, name, seats=5):
        super().__init__(name, speed=80)
        self.seats = seats

    def kind(self):
        return "car"


class Truck(Car):
    wheels = 6

    def __init__(self, name, load):
        super().__init__(name, seats=2)
        self.load = load
        self.speed -= load // 10

    def describe(self):
        return super().describe() + f", load {self.load}t"


class Bike(Vehicle):
    wheels = 2


fleet = [Vehicle("thing"), Car("zoom"), Truck("big", 120), Bike("pedal", 15)]
for v in fleet:
    print(v.drive(2).drive(1).describe())
print([isinstance(v, Car) for v in fleet])
print(issubclass(Truck, Vehicle), issubclass(Vehicle, Truck), isinstance(fleet[2], (Bike, Car)))
print(type(fleet[2]).__name__, Truck.__name__, Car.wheels, Vehicle.wheels)
print(fleet[1].seats, fleet[2].seats, sum(v.wheels for v in fleet))
