"""k-means, a small neural network and linear regression."""
import numpy as np


class KMeans:
    def __init__(self, k, max_iter=50, seed=0):
        self.k = k
        self.max_iter = max_iter
        self.rng = np.random.default_rng(seed)
        self.centers = None
        self.labels = None

    def fit(self, X):
        self.centers = X[self.rng.choice(len(X), self.k, replace=False)]
        for step in range(self.max_iter):
            distance = np.sqrt(((X[:, None, :] - self.centers[None, :, :]) ** 2).sum(axis=2))
            self.labels = distance.argmin(axis=1)
            new = np.array([X[self.labels == j].mean(axis=0) if np.any(self.labels == j) else self.centers[j] for j in range(self.k)])
            if np.allclose(new, self.centers):
                break
            self.centers = new
        return step + 1

    def inertia(self, X):
        return float(((X - self.centers[self.labels]) ** 2).sum())


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


class Network:
    def __init__(self, sizes: list[int], seed: int = 1) -> None:
        rng = np.random.default_rng(seed)
        self.weights = [rng.normal(0, 1, (a, b)) for a, b in zip(sizes, sizes[1:])]
        self.biases = [np.zeros((1, b)) for b in sizes[1:]]

    def forward(self, x: np.ndarray) -> list[np.ndarray]:
        activations = [x]
        for w, b in zip(self.weights, self.biases):
            activations.append(sigmoid(activations[-1] @ w + b))
        return activations

    def train(self, x, y, epochs, rate):
        losses = []
        for epoch in range(epochs):
            acts = self.forward(x)
            error = acts[-1] - y
            losses.append(np.mean(error ** 2))
            delta = error * acts[-1] * (1 - acts[-1])
            for i in reversed(range(len(self.weights))):
                grad_w = acts[i].T @ delta
                grad_b = delta.sum(axis=0, keepdims=True)
                delta = (delta @ self.weights[i].T) * acts[i] * (1 - acts[i])
                self.weights[i] -= rate * grad_w
                self.biases[i] -= rate * grad_b
        return losses


def regression(x, y):
    A = np.column_stack([np.ones_like(x), x])
    return np.linalg.solve(A.T @ A, A.T @ y)


def main():
    rng = np.random.default_rng(42)
    X = np.vstack([rng.normal(c, 0.5, (30, 2)) for c in ((0, 0), (4, 4), (0, 5))])
    km = KMeans(3)
    print("steps", km.fit(X), "sizes", np.bincount(km.labels), f"inertia {km.inertia(X):.6f}")
    print(np.round(km.centers, 6))
    x = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], dtype=float)
    y = np.array([[0], [1], [1], [0]])
    net = Network([2, 4, 1])
    losses = net.train(x, y, 2000, 1.0)
    print(f"{losses[0]:.6f} {losses[-1]:.6f}", np.round(net.forward(x)[-1].ravel(), 4), len(losses))
    t = np.linspace(0, 10, 50)
    noise = np.random.RandomState(0).randn(50) * 0.1
    print(np.round(regression(t, 3 + 2 * t + noise), 8))
    scores = {name: (t[i::3] ** 2).mean().round(3) for i, name in enumerate(["a", "b", "c"])}
    print(scores, max(scores, key=scores.get), sorted(scores.items(), key=lambda kv: -kv[1])[0])


if __name__ == "__main__":
    main()
