# expect-error: 'ndarray' object has no attribute 'tofile'
import numpy as np

np.arange(4).tofile("numbers.bin")
