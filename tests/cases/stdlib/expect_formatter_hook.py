# expect-error: _split_lines\(\) is not in the C\+\+ library, so overriding it would have no effect
"""Overriding a private method of a library class that the C++ version does not have."""
import argparse


class Lines(argparse.HelpFormatter):
    def _split_lines(self, text, width):
        return text.splitlines()


print(argparse.ArgumentParser(formatter_class=Lines, prog="x").format_help())
