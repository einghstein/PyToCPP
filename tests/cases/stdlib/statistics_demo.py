import statistics

samples = [
    [1, 2, 3, 4, 5],
    [2, 4, 4, 4, 5, 5, 7, 9],
    [1.5, 2.5, 2.5, 100.0],
    [10, 10, 3, 3, 8],
]
for data in samples:
    print(data)
    print(" mean", statistics.mean(data), "fmean", statistics.fmean(data))
    print(" median", statistics.median(data), statistics.median_low(data), statistics.median_high(data))
    print(" mode", statistics.mode(data), statistics.multimode(data))
    print(f" stdev {statistics.stdev(data):.6f} pstdev {statistics.pstdev(data):.6f}")
    print(f" var {statistics.variance(data):.6f} pvar {statistics.pvariance(data):.6f}")
print(statistics.geometric_mean([1, 3, 9]).__round__(6), round(statistics.harmonic_mean([40, 60]), 6))
for bad in ([], [1]):
    try:
        statistics.stdev(bad)
    except statistics.StatisticsError:
        print("need two points, got", len(bad))
