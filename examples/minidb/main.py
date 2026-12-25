"""minidb: python3 main.py --help, or python3 main.py -f demo.sql"""
import sys

from minidb.shell import main

if __name__ == "__main__":
    sys.exit(main())
