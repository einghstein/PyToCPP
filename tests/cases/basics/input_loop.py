# stdin: 4\n10 20 30\nhello world\n3.5\n  padded  \nlast
n = int(input())
nums = list(map(int, input().split()))
text = input()
value = float(input("prompt> "))
print()
print(n * 2, sum(nums), text.title(), value / 2)
padded = input()
print(repr(padded), len(padded))
print(input())
try:
    input()
except EOFError as e:
    print("EOFError:", e)
