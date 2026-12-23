class VMError(Exception):
    pass


def assemble(source):
    program, labels = [], {}
    for line in source.strip().splitlines():
        line = line.split(";")[0].strip()
        if not line:
            continue
        if line.endswith(":"):
            labels[line[:-1]] = len(program)
            continue
        op, _, arg = line.partition(" ")
        program.append((op, arg.strip() or None))
    return program, labels


def run(program, labels, limit=10000):
    stack, memory, output = [], {}, []
    pc = steps = 0
    while pc < len(program):
        op, arg = program[pc]
        pc += 1
        steps += 1
        if steps > limit:
            raise VMError("step limit")
        match op:
            case "push":
                stack.append(int(arg))
            case "load":
                stack.append(memory.get(arg, 0))
            case "store":
                memory[arg] = stack.pop()
            case "add" | "sub" | "mul" | "mod":
                if len(stack) < 2:
                    raise VMError(f"stack underflow at {pc - 1}")
                b, a = stack.pop(), stack.pop()
                if op == "add":
                    stack.append(a + b)
                elif op == "sub":
                    stack.append(a - b)
                elif op == "mul":
                    stack.append(a * b)
                else:
                    stack.append(a % b)
            case "jmp":
                pc = labels[arg]
            case "jz":
                if stack.pop() == 0:
                    pc = labels[arg]
            case "print":
                output.append(stack[-1])
            case _:
                raise VMError("unknown op " + op)
    return output, memory, steps


FACTORIAL = """
    push 10
    store n
    push 1
    store acc
loop:
    load n
    jz done          ; exit when n == 0
    load acc
    load n
    mul
    print
    store acc
    load n
    push 1
    sub
    store n
    jmp loop
done:
"""
output, memory, steps = run(*assemble(FACTORIAL))
print(output)
print(memory, steps)
for bad in ["push 1\nadd", "frob", "a:\njmp a", "push -7\npush 3\nmod\nprint"]:
    try:
        print(run(*assemble(bad), limit=50))
    except VMError as e:
        print("VMError:", e)
