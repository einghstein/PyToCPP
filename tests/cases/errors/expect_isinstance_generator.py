# expect-error: isinstance\(\) with Generator is not supported
from collections.abc import Generator


def numbers():
    yield 1


print(isinstance(numbers(), Generator))
