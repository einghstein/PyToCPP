def a(i: int, j: int) -> float:
    ij = i + j
    return 1.0 / (ij * (ij + 1) // 2 + i + 1)


def mul_av(u: list[float]) -> list[float]:
    n = len(u)
    return [sum(a(i, j) * u[j] for j in range(n)) for i in range(n)]


def mul_atv(u: list[float]) -> list[float]:
    n = len(u)
    return [sum(a(j, i) * u[j] for j in range(n)) for i in range(n)]


def mul_atav(u: list[float]) -> list[float]:
    return mul_atv(mul_av(u))


def main(n: int) -> None:
    u = [1.0] * n
    v = u
    for _ in range(10):
        v = mul_atav(u)
        u = mul_atav(v)
    vbv = sum(ue * ve for ue, ve in zip(u, v))
    vv = sum(ve * ve for ve in v)
    print(f"{(vbv / vv) ** 0.5:.9f}")


main(350)
