# expect-error: finalizers are not supported
class Noisy:
    def __del__(self):
        print("gone")


Noisy()
