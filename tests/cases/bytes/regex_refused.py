# expect-error: re works on str only, not on bytes
"""Patterns on bytes are refused; the hint says how to decode."""
import re

print(re.findall(rb"\d+", b"a1b22"))
