data = [10, 20, 30]
print(data[0], data[-1], data[-3])
for i in range(3):
    print(data[i])
try:
    data[-4]
except IndexError as e:
    print("caught", e)
i = 0
while True:
    print("item", data[i])
    i += 1
