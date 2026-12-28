"""Pebble: a small programming language, written in Python.

    python3 main.py run programs/life.pb
    python3 main.py test programs
"""
import sys

from pebble.cli import main

if __name__ == "__main__":
    sys.exit(main())
