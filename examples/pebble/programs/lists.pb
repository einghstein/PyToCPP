# Helpers for lists, used by other programs.

fn chunks(items, size) {
    let result = []
    for i in 0..len(items) {
        if i % size == 0 { result.push([]) }
        result[-1].push(items[i])
    }
    return result
}

fn group_by(items, key) {
    let groups = {}
    for item in items {
        let k = key(item)
        if not k in groups { groups[k] = [] }
        groups[k].push(item)
    }
    return groups
}

fn unique(items) {
    let result = []
    for item in items {
        if not item in result { result.push(item) }
    }
    return result
}

fn permutations(items) {
    if len(items) <= 1 { return [items] }
    let result = []
    for i in 0..len(items) {
        for rest in permutations(items[0..i] + items[i + 1..len(items)]) {
            result.push([items[i]] + rest)
        }
    }
    return result
}

fn _hidden() => "not for others"
