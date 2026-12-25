# stdin: ab\r\nc\r\r\nlast
for _ in range(3):
    print(repr(input()))
try:
    input()
except EOFError as e:
    print("EOFError", e)
