# expect-error: argparse.Action.__call__\(\) is not in the C\+\+ library
"""An Action class of your own is refused, not ignored."""
import argparse


class Upper(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values.upper())


parser = argparse.ArgumentParser()
parser.add_argument("--name", action=Upper)
print(parser.parse_args(["--name", "x"]))
