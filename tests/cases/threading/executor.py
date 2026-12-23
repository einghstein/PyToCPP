from concurrent.futures import ThreadPoolExecutor, as_completed


def is_prime(n):
    return n > 1 and all(n % d for d in range(2, int(n ** 0.5) + 1))


def reciprocal(n):
    return 1 / n


with ThreadPoolExecutor(max_workers=4) as pool:
    flags = list(pool.map(is_prime, range(60)))
    print([i for i, f in enumerate(flags) if f])
    print(list(pool.map(pow, [2, 3, 4], [5, 2, 3])))
    future = pool.submit(sum, range(1000))
    print(future.result(), future.done())
    futures = {pool.submit(is_prime, n): n for n in [97, 98, 101, 111]}
    done = sorted((futures[f], f.result()) for f in as_completed(futures))
    print(done)
    bad = pool.submit(reciprocal, 0)
    try:
        bad.result()
    except ZeroDivisionError as e:
        print("error from worker:", e)
    print(type(bad.exception()).__name__)
    ordered = [pool.submit(reciprocal, n) for n in (1, 2, 4, 8)]
    print([f.result() for f in ordered])
print("pool closed")
