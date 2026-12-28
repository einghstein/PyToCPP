# Three ways to sort, compared with the built-in one.
fn quick(items) {
    if len(items) < 2 { return items }
    let pivot, rest = [items[0], items[1..len(items)]]
    return quick(rest.filter(fn(x) => x < pivot)) + [pivot] + quick(rest.filter(fn(x) => x >= pivot))
}

fn merge(items) {
    if len(items) < 2 { return items }
    let middle = len(items) // 2
    let left, right = [merge(items[0..middle]), merge(items[middle..len(items)])]
    let result, i, j = [[], 0, 0]
    while i < len(left) and j < len(right) {
        if left[i] <= right[j] {
            result.push(left[i])
            i += 1
        } else {
            result.push(right[j])
            j += 1
        }
    }
    return result + left[i..len(left)] + right[j..len(right)]
}

fn insertion(items) {
    let result = items[0..len(items)]
    for i in 1..len(result) {
        let x, j = [result[i], i]
        while j > 0 and result[j - 1] > x {
            result[j] = result[j - 1]
            j -= 1
        }
        result[j] = x
    }
    return result
}

seed(7)
let numbers = (0..150).map(fn(_i) => random(1000))
let expected = numbers.sorted()
for name, sort in {"quick": quick, "merge": merge, "insertion": insertion} {
    print(name, sort(numbers) == expected)
}
# prints: quick true
# prints: merge true
# prints: insertion true
