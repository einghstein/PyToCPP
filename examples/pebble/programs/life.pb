# Conway's Game of Life.
import "lists.pb" as lists

const WIDTH = 24
const HEIGHT = 10

fn parse(rows) {
    let cells = {}
    for y in 0..len(rows) {
        for x in 0..len(rows[y]) {
            if rows[y][x] == "#" { cells[y * WIDTH + x] = true }
        }
    }
    return cells
}

fn neighbours(cell) {
    let x, y = [cell % WIDTH, cell // WIDTH]
    let result = []
    for dy in [HEIGHT - 1, 0, 1] {
        for dx in [WIDTH - 1, 0, 1] {
            if dx != 0 or dy != 0 {
                result.push((y + dy) % HEIGHT * WIDTH + (x + dx) % WIDTH)
            }
        }
    }
    return result
}

fn step(cells) {
    let counts = {}
    for cell in cells.keys() {
        for other in neighbours(cell) { counts[other] = counts.get(other, 0) + 1 }
    }
    let next = {}
    for cell, count in counts {
        if count == 3 or count == 2 and cell in cells { next[cell] = true }
    }
    return next
}

fn draw(cells) {
    (0..WIDTH * HEIGHT).map(fn(c) => c in cells ? "#" : ".") |> lists.chunks(WIDTH) |> each(fn(row) => print(row.join()))
}

let cells = parse([
    ".#......................",
    "..#.........###.........",
    "###.....................",
    "...............##.......",
    "...............##.......",
])
const TURNS = len(args) > 0 ? int(args[0]) : 12
for turn in 0..TURNS { cells = step(cells) }
draw(cells)
print("{len(cells)} cells after {TURNS} turns")
