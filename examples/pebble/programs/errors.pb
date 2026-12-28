# What can go wrong, and how programs deal with it.
fn attempt(action) {
    try {
        return action()
    } catch problem {
        return problem
    }
}

let empty = []
let ages = {"Ada": 36}
print(attempt(fn() => 1 / 0))  # prints: value error: division by zero
print(attempt(fn() => empty[0]))  # prints: index error: index 0 is outside a list of length 0
print(attempt(fn() => ages["Bob"]))  # prints: key error: the map has no key "Bob"
print(attempt(fn() => 1 + "1"))  # prints: type error: cannot compute int + text; write "{x}" to put a value into a text
print(attempt(fn() => nil < 1))  # prints: type error: cannot compare nil < int
print(attempt(fn() => 9223372036854775807 + 1))  # prints: overflow error: the number is too large
print(attempt(fn() => attempt(1, 2)))  # prints: type error: attempt() takes 1 argument, got 2
print(attempt(fn() => int("12x")))  # prints: value error: "12x" is not an int
print(attempt(fn() => "x".missing()))  # prints: name error: a text has no method 'missing'
print(attempt(fn() => {[1]: 2}))  # prints: type error: a list cannot be a key of a map
print(attempt(fn() => assert(1 > 2, "one is small")))  # prints: assert error: one is small

fn forever(x) { return forever(x + 1) }
print(attempt(fn() => forever(0)))  # prints: depth error: more than 400 calls inside each other

# a try in a loop, left with break and continue
let log = []
for i in 0..6 {
    try {
        if i == 1 { continue }
        if i == 4 { break }
        if i % 2 == 1 { throw i * 10 }
        log.push("fine {i}")
    } catch thrown {
        log.push("caught {thrown}")
    }
}
print(log)  # prints: ["fine 0", "fine 2", "caught 30"]

fn cleanup() {
    try {
        throw error("custom", "from inside")
    } catch problem {
        throw {"again": problem.message, "kind": problem.kind}
    }
}
try { cleanup() } catch problem { print(problem) }  # prints: {"again": "from inside", "kind": "custom"}

[1, 2, 3].map(fn(x) => x == 3 ? throw_it(x) : x)  # fails: number 3 is too much
fn throw_it(x) { throw error("number {x} is too much") }
