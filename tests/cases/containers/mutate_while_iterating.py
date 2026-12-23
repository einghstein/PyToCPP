nums = [1, 2, 2, 3, 4, 4, 4, 5]
for n in nums:
    if n % 2 == 0:
        nums.remove(n)
print(nums)

nums = [1, 2, 3]
for n in nums:
    if len(nums) < 8:
        nums.append(n * 10)
print(nums)

nums = [1, 2, 2, 3, 4, 4, 4, 5]
for n in nums[:]:
    if n % 2 == 0:
        nums.remove(n)
print(nums)

queue = [1]
for item in queue:
    if item < 20:
        queue.extend([item * 2, item * 3 + 1] if item < 5 else [item + 7])
print(queue)

d = {"a": 1, "b": 2, "c": 3}
try:
    for k in d:
        d[k + k] = 0
except RuntimeError as e:
    print("RuntimeError:", e)
print(d)
for k in list(d):
    if d[k] == 0:
        del d[k]
print(d)
for k in d:
    d[k] *= 10
print(d)

s = {1, 2, 3}
try:
    for x in s:
        s.add(x + 100)
except RuntimeError as e:
    print("RuntimeError:", e)

items = list(range(10))
i = 0
while i < len(items):
    if items[i] % 3 == 0:
        items.pop(i)
    else:
        i += 1
print(items)
