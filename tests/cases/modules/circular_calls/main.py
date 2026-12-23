from even import describe, is_even
import odd

for n in range(6):
    print(describe(n))
print(is_even(100), odd.is_odd(31))
print(len(odd.calls), odd.calls[:10])
