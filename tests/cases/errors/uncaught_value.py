def parse_age(text):
    value = int(text)
    if value < 0:
        raise ValueError(f"negative age: {value}")
    return value


for t in ["4", "17", " 8 "]:
    print(parse_age(t))
try:
    parse_age("abc")
except ValueError as e:
    print("handled:", e)
print("now an uncaught one")
print(parse_age("-3"))
print("not reached")
