board = {}
for r in range(3):
    for c in range(3):
        board[r, c] = "."
board[0, 0] = "X"
board[(1, 1)] = "O"
board[2, 2] = "X"
for r in range(3):
    print("".join(board[r, c] for c in range(3)))
print((1, 1) in board, (3, 0) in board, board.get((9, 9), "?"))
print([k for k, v in board.items() if v == "X"])

visited = set()
pos = (0, 0)
for move in "RRULLDDRUD":
    dx, dy = {"R": (1, 0), "L": (-1, 0), "U": (0, 1), "D": (0, -1)}[move]
    pos = (pos[0] + dx, pos[1] + dy)
    visited.add(pos)
print(len(visited), sorted(visited), pos)

memo = {}


def paths(r, c):
    if (r, c) not in memo:
        memo[(r, c)] = 1 if r == 0 or c == 0 else paths(r - 1, c) + paths(r, c - 1)
    return memo[(r, c)]


print(paths(8, 8), len(memo))
keys = {("a", 1): 1, ("a", 2): 2, ("b", 1): 3}
keys[("a", 1)] += 10
print(keys, max(keys), min(keys, key=keys.get))
print((1,), (), ((1, 2), "x"), hash((1, 2)) == hash((1, 2)))
