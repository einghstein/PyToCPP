"""forge: a small build tool.

    python3 examples/forge/main.py -C examples/forge/demo list
    python3 examples/forge/main.py -C examples/forge/demo run all --jobs 4
"""
import sys

from forge.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
