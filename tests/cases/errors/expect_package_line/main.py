# expect-error: runner.py:2
"""Something unsupported in a package is reported with its own file and line."""
import runner

print(runner.run("1 + 1"))
