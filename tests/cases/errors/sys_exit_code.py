import sys


class Guard:
    def __enter__(self):
        print("enter")
        return self

    def __exit__(self, *args):
        print("exit")


def main():
    for i in range(10):
        print("step", i)
        if i == 3:
            with Guard():
                try:
                    sys.exit(3)
                except Exception:
                    print("not caught by Exception")
                finally:
                    print("finally before exit")


main()
print("not reached")
