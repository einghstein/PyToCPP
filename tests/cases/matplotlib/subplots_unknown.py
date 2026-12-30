# expect-error: must be written as numbers
import matplotlib.pyplot as plt

n = len([1, 2, 3])
fig, axes = plt.subplots(n)
print(len(axes))
