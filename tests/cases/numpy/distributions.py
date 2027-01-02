import numpy as np
def show(name, f):
    try:
        r = f()
        print(name, np.asarray(r).ravel()[:6].tolist(), np.shape(r), float(np.sum(r)))
    except (ValueError, TypeError) as e:
        print(name, type(e).__name__, e)
def both_g(r, tag):
    n = 4000
    for s in (1.0, 2.5): show(tag + "exp", lambda: r.exponential(s, n))
    show(tag + "exp1", lambda: r.exponential())
    show(tag + "stdexp", lambda: r.standard_exponential(n))
    for k in (0.0, 0.3, 1.0, 2.5, 50.0):
        show(tag + "gamma", lambda: r.gamma(k, 2.0, n)); show(tag + "stdgamma", lambda: r.standard_gamma(k, n))
    for a, b in ((0.3, 0.4), (2, 3), (1, 5.5), (0.001, 0.002), (50, 20)): show(tag + "beta", lambda: r.beta(a, b, n))
    for d in (0.5, 1, 2, 3, 30): show(tag + "chi", lambda: r.chisquare(d, n)); show(tag + "t", lambda: r.standard_t(d, n))
    show(tag + "f", lambda: r.f(3, 7, n)); show(tag + "cauchy", lambda: r.standard_cauchy(n))
    for a in (0.7, 3): show(tag + "pareto", lambda: r.pareto(a, n)); show(tag + "weibull", lambda: r.weibull(a, n)); show(tag + "power", lambda: r.power(a, n))
    show(tag + "weibull0", lambda: r.weibull(0, 5))
    for l, s in ((0, 1), (-3.5, 0.25)):
        show(tag + "laplace", lambda: r.laplace(l, s, n)); show(tag + "gumbel", lambda: r.gumbel(l, s, n))
        show(tag + "logistic", lambda: r.logistic(l, s, n)); show(tag + "lognormal", lambda: r.lognormal(l, s, n))
    show(tag + "rayleigh", lambda: r.rayleigh(2, n)); show(tag + "tri", lambda: r.triangular(-1, 0.5, 3, n)); show(tag + "tri1", lambda: r.triangular(0, 0, 1))
    for lam in (0, 0.1, 1, 5.5, 9.99, 10, 11, 100, 12345.6, 1e9): show(tag + "poisson", lambda: r.poisson(lam, n))
    for k, p in ((10, .5), (10, .9), (1, .3), (100, .02), (100, .5), (1000, .01), (1000, .4), (1000, .97), (5, 0), (5, 1), (0, .5), (10**6, .3), (10**6, 1e-5)):
        show(tag + "binomial", lambda: r.binomial(k, p, n))
    for k, p in ((1, .1), (5, .5), (2.5, .3), (100, .9)): show(tag + "negbin", lambda: r.negative_binomial(k, p, n))
    for p in (0.01, 0.2, 0.333, 0.5, 0.9, 1): show(tag + "geom", lambda: r.geometric(p, n))
    show(tag + "multi", lambda: r.multinomial(20, [0.2, 0.3, 0.5], 1000)); show(tag + "multi1", lambda: r.multinomial(1000, [1 / 6] * 6))
    show(tag + "dir", lambda: r.dirichlet([1, 2, 3], 1000)); show(tag + "dir small", lambda: r.dirichlet([0.05, 0.02, 0.03], 1000)); show(tag + "dir1", lambda: r.dirichlet((0.5, 5)))
    # arrays
    show(tag + "aexp", lambda: r.exponential([1, 2, 3])); show(tag + "apois", lambda: r.poisson([[1.0, 20], [300, 0]])); show(tag + "apois size", lambda: r.poisson([1, 50], (3, 2)))
    show(tag + "abin", lambda: r.binomial([10, 200], [0.1, 0.5])); show(tag + "abin2", lambda: r.binomial(10, np.array([0.1, 0.5, .7]), size=(2, 3)))
    show(tag + "agamma", lambda: r.gamma(np.array([0.5, 1, 4]), 2)); show(tag + "abeta", lambda: r.beta([1, 2], [[3], [0.4]]))
    show(tag + "ageom", lambda: r.geometric([0.1, 0.9])); show(tag + "alog", lambda: r.lognormal([0, 1], 0.1))
    show(tag + "normal after", lambda: r.normal(0, 1, 5))
    # errors
    for name, f in {
        "e1": lambda: r.exponential(-1), "e2": lambda: r.exponential([1, -1]), "e3": lambda: r.poisson(-1), "e4": lambda: r.poisson([1, -1]), "e5": lambda: r.poisson(float("nan")),
        "e6": lambda: r.binomial(-1, .5), "e7": lambda: r.binomial(5, 1.5), "e8": lambda: r.binomial([5, -2], .5), "e9": lambda: r.binomial(5, [.5, 2]),
        "e10": lambda: r.gamma(-1), "e11": lambda: r.gamma(1, -1), "e12": lambda: r.beta(0, 1), "e13": lambda: r.beta(1, 0), "e14": lambda: r.chisquare(0), "e15": lambda: r.standard_t(0),
        "e16": lambda: r.f(0, 1), "e17": lambda: r.f(1, 0), "e18": lambda: r.pareto(0), "e19": lambda: r.weibull(-1), "e20": lambda: r.power(0), "e21": lambda: r.laplace(0, -1),
        "e22": lambda: r.lognormal(0, -1), "e23": lambda: r.rayleigh(-1), "e24": lambda: r.triangular(0, 2, 1), "e25": lambda: r.triangular(1, 0, 2), "e26": lambda: r.triangular(1, 1, 1),
        "e27": lambda: r.geometric(0), "e28": lambda: r.geometric(1.5), "e29": lambda: r.negative_binomial(0, .5), "e30": lambda: r.negative_binomial(1, 2), "e31": lambda: r.negative_binomial(1, 0),
        "e32": lambda: r.multinomial(5, [.9, .9]), "e33": lambda: r.multinomial(-5, [.5, .5]), "e34": lambda: r.multinomial(5, [-.5, .5]), "e35": lambda: r.dirichlet([0, 1]), "e36": lambda: r.dirichlet([-1, 1]),
        "e37": lambda: r.exponential([1, 2], 3), "e38": lambda: r.poisson(1e30), "e39": lambda: r.dirichlet([[1, 2]]), "e40": lambda: r.poisson(5, -1), "e41": lambda: r.beta([1, 2], [1, 2, 3]),
    }.items(): show(tag + name, f)
    show(tag + "end", lambda: r.exponential(1, 3))
def both_r(r, tag):
    n = 4000
    for s in (1.0, 2.5): show(tag + "exp", lambda: r.exponential(s, n))
    show(tag + "exp1", lambda: r.exponential())
    show(tag + "stdexp", lambda: r.standard_exponential(n))
    for k in (0.0, 0.3, 1.0, 2.5, 50.0):
        show(tag + "gamma", lambda: r.gamma(k, 2.0, n)); show(tag + "stdgamma", lambda: r.standard_gamma(k, n))
    for a, b in ((0.3, 0.4), (2, 3), (1, 5.5), (0.001, 0.002), (50, 20)): show(tag + "beta", lambda: r.beta(a, b, n))
    for d in (0.5, 1, 2, 3, 30): show(tag + "chi", lambda: r.chisquare(d, n)); show(tag + "t", lambda: r.standard_t(d, n))
    show(tag + "f", lambda: r.f(3, 7, n)); show(tag + "cauchy", lambda: r.standard_cauchy(n))
    for a in (0.7, 3): show(tag + "pareto", lambda: r.pareto(a, n)); show(tag + "weibull", lambda: r.weibull(a, n)); show(tag + "power", lambda: r.power(a, n))
    show(tag + "weibull0", lambda: r.weibull(0, 5))
    for l, s in ((0, 1), (-3.5, 0.25)):
        show(tag + "laplace", lambda: r.laplace(l, s, n)); show(tag + "gumbel", lambda: r.gumbel(l, s, n))
        show(tag + "logistic", lambda: r.logistic(l, s, n)); show(tag + "lognormal", lambda: r.lognormal(l, s, n))
    show(tag + "rayleigh", lambda: r.rayleigh(2, n)); show(tag + "tri", lambda: r.triangular(-1, 0.5, 3, n)); show(tag + "tri1", lambda: r.triangular(0, 0, 1))
    for lam in (0, 0.1, 1, 5.5, 9.99, 10, 11, 100, 12345.6, 1e9): show(tag + "poisson", lambda: r.poisson(lam, n))
    for k, p in ((10, .5), (10, .9), (1, .3), (100, .02), (100, .5), (1000, .01), (1000, .4), (1000, .97), (5, 0), (5, 1), (0, .5), (10**6, .3), (10**6, 1e-5)):
        show(tag + "binomial", lambda: r.binomial(k, p, n))
    for k, p in ((1, .1), (5, .5), (2.5, .3), (100, .9)): show(tag + "negbin", lambda: r.negative_binomial(k, p, n))
    for p in (0.01, 0.2, 0.333, 0.5, 0.9, 1): show(tag + "geom", lambda: r.geometric(p, n))
    show(tag + "multi", lambda: r.multinomial(20, [0.2, 0.3, 0.5], 1000)); show(tag + "multi1", lambda: r.multinomial(1000, [1 / 6] * 6))
    show(tag + "dir", lambda: r.dirichlet([1, 2, 3], 1000)); show(tag + "dir small", lambda: r.dirichlet([0.05, 0.02, 0.03], 1000)); show(tag + "dir1", lambda: r.dirichlet((0.5, 5)))
    # arrays
    show(tag + "aexp", lambda: r.exponential([1, 2, 3])); show(tag + "apois", lambda: r.poisson([[1.0, 20], [300, 0]])); show(tag + "apois size", lambda: r.poisson([1, 50], (3, 2)))
    show(tag + "abin", lambda: r.binomial([10, 200], [0.1, 0.5])); show(tag + "abin2", lambda: r.binomial(10, np.array([0.1, 0.5, .7]), size=(2, 3)))
    show(tag + "agamma", lambda: r.gamma(np.array([0.5, 1, 4]), 2)); show(tag + "abeta", lambda: r.beta([1, 2], [[3], [0.4]]))
    show(tag + "ageom", lambda: r.geometric([0.1, 0.9])); show(tag + "alog", lambda: r.lognormal([0, 1], 0.1))
    show(tag + "normal after", lambda: r.normal(0, 1, 5))
    # errors
    for name, f in {
        "e1": lambda: r.exponential(-1), "e2": lambda: r.exponential([1, -1]), "e3": lambda: r.poisson(-1), "e4": lambda: r.poisson([1, -1]), "e5": lambda: r.poisson(float("nan")),
        "e6": lambda: r.binomial(-1, .5), "e7": lambda: r.binomial(5, 1.5), "e8": lambda: r.binomial([5, -2], .5), "e9": lambda: r.binomial(5, [.5, 2]),
        "e10": lambda: r.gamma(-1), "e11": lambda: r.gamma(1, -1), "e12": lambda: r.beta(0, 1), "e13": lambda: r.beta(1, 0), "e14": lambda: r.chisquare(0), "e15": lambda: r.standard_t(0),
        "e16": lambda: r.f(0, 1), "e17": lambda: r.f(1, 0), "e18": lambda: r.pareto(0), "e19": lambda: r.weibull(-1), "e20": lambda: r.power(0), "e21": lambda: r.laplace(0, -1),
        "e22": lambda: r.lognormal(0, -1), "e23": lambda: r.rayleigh(-1), "e24": lambda: r.triangular(0, 2, 1), "e25": lambda: r.triangular(1, 0, 2), "e26": lambda: r.triangular(1, 1, 1),
        "e27": lambda: r.geometric(0), "e28": lambda: r.geometric(1.5), "e29": lambda: r.negative_binomial(0, .5), "e30": lambda: r.negative_binomial(1, 2), "e31": lambda: r.negative_binomial(1, 0),
        "e32": lambda: r.multinomial(5, [.9, .9]), "e33": lambda: r.multinomial(-5, [.5, .5]), "e34": lambda: r.multinomial(5, [-.5, .5]), "e35": lambda: r.dirichlet([0, 1]), "e36": lambda: r.dirichlet([-1, 1]),
        "e37": lambda: r.exponential([1, 2], 3), "e38": lambda: r.poisson(1e30), "e39": lambda: r.dirichlet([[1, 2]]), "e40": lambda: r.poisson(5, -1), "e41": lambda: r.beta([1, 2], [1, 2, 3]),
    }.items(): show(tag + name, f)
    show(tag + "end", lambda: r.exponential(1, 3))
for seed in (0, 42, 12345): both_g(np.random.default_rng(seed), "g ")
for seed in (0, 42, 12345): both_r(np.random.RandomState(seed), "r ")
np.random.seed(7)
show("m1", lambda: np.random.exponential(2, 3)); show("m2", lambda: np.random.poisson(3, 5)); show("m3", lambda: np.random.binomial(10, .5, 5)); show("m4", lambda: np.random.gamma(2)); show("m5", lambda: np.random.beta(1, 2, size=(2, 2)))
g = np.random.default_rng(3)
show("i1", lambda: g.integers([1, 5, 10])); show("i2", lambda: g.integers(0, [1, 5, 10])); show("i3", lambda: g.integers([0, -5], [[10], [1000]])); show("i4", lambda: g.integers([0, 1], 10, size=(3, 2)))
show("i5", lambda: g.integers([0, 1], [5, 6], endpoint=True, dtype=np.int8)); show("i6", lambda: g.integers([5, 1], [5, 6])); show("i7", lambda: g.integers(0, [10**12, 3], size=(4, 2))); show("i8", lambda: g.integers(0, [5, 6], size=3)); show("i9", lambda: g.integers(0, [500, 6], dtype=np.uint8)); show("i10", lambda: g.random(2))
np.random.seed(5)
show("j1", lambda: np.random.randint([1, 5, 10])); show("j2", lambda: np.random.randint(0, [1, 5, 10])); show("j3", lambda: np.random.randint([0, 1], 10, size=(3, 2))); show("j4", lambda: np.random.randint([5, 1], [5, 6])); show("j5", lambda: np.random.rand(2))
