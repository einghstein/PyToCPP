"""quill: a static site generator.  python3 main.py build site -o public"""
import sys

from quill.cli import main

if __name__ == "__main__":
    sys.exit(main())
