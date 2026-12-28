fn counter(start = 0, step = 1) {
    let count = start
    return {
        "next": fn() {
            count += step
            return count
        },
        "reset": fn() { count = start },
        "peek": fn() => count,
    }
}

let a = counter()
let b = counter(10, 5)
a.next()
a.next()
b.next()
print(a.peek(), b.peek())  # prints: 2 15
b.reset()
print(b.peek())  # prints: 10

# every turn of a loop has its own variable
let functions = []
for i in 1..=3 {
    let square = i * i
    functions.push(fn(plus) => square + plus)
}
print(functions.map(fn(f) => f(100)))  # prints: [101, 104, 109]

fn compose(first, second) => fn(x) => second(first(x))
let shout = compose(fn(t) => t.upper(), fn(t) => t + "!")
print("hello" |> shout)  # prints: HELLO!

fn memo(function) {
    let known = {}
    return fn(x) {
        if not x in known { known[x] = function(x) }
        return known[x]
    }
}
let fib = nil
fib = memo(fn(k) => k < 2 ? k : fib(k - 1) + fib(k - 2))
print(fib(80))  # prints: 23416728348467685

let total = 0
[1, 2, 3].each(fn(x) { total += x })
print(total, 1..=5 |> reduce(1, fn(x, y) => x * y))  # prints: 6 120
