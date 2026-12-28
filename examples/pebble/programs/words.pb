# Texts and maps.
import "lists.pb" as lists

const TEXT = "the quick brown fox jumps over the lazy dog while the other fox sleeps under a tree"
let counts = {}
for word in TEXT.split() { counts[word] = counts.get(word, 0) + 1 }
let top = counts.sorted(fn(pair) => [-pair[1], pair[0]])[0..3]
print(top)  # prints: [["the", 3], ["fox", 2], ["a", 1]]
for word, count in top { print("{word.pad(5, ".")}{"*" * count}") }
# prints: the..***
# prints: fox..**
# prints: a....*

let by_length = TEXT.split() |> lists.unique |> lists.group_by(len)
print(by_length.keys().sorted(), by_length[4])  # prints: [1, 3, 4, 5, 6] ["over", "lazy", "tree"]
print(TEXT.split().filter(fn(w) => w == w.reversed()))  # prints: ["a"]
print(lists.permutations(list("abc")).map(fn(p) => p.join()).join(" "))  # prints: abc acb bac bca cab cba
print("café 😀".upper(), len("😀"), "tab\tand \{braces\}")  # prints: CAFÉ 😀 1 tab	and {braces}
print("a-b-c".split("-"), "a-b-c".replace("-", ""), "x" in "text", "  trim ".trim() + "|")  # prints: ["a", "b", "c"] abc true trim|
try { lists._hidden() } catch problem { print(problem) }  # prints: name error: module lists has no '_hidden'
