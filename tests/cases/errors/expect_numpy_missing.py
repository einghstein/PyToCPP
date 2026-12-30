# expect-error: numpy.*fft|fft.*numpy
import numpy as np

print(np.fft.fft(np.arange(4)))
