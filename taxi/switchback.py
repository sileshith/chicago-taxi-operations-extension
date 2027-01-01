"""Design helpers for a PROPOSED switchback pilot: assignment, sample size, A/A check."""
from math import ceil
import numpy as np
from taxi.paired import paired_t, t_quantile

def assign(n_blocks, seed):
    """Randomize within same-weekday pairs one week apart. Returns [day] with 1 = treatment.

    Each block is 14 days. For each weekday a fair coin decides which of the two
    weeks receives treatment, so every weekday is balanced by construction.
    """
    coin = np.random.default_rng(seed).integers(0, 2, (n_blocks, 7))
    return np.concatenate([np.concatenate([c, 1 - c]) for c in coin])

def pair_differences(daily, arm):
    """Treatment minus control for each same-weekday pair."""
    n = len(arm) // 14
    y, a = np.asarray(daily)[:n * 14].reshape(n, 2, 7), np.asarray(arm)[:n * 14].reshape(n, 2, 7)
    return np.where(a[:, 0] == 1, y[:, 0] - y[:, 1], y[:, 1] - y[:, 0]).ravel()

def estimate(daily, arm, alpha=0.05):
    return paired_t(pair_differences(daily, arm), alpha)

def adjusted_sd(pair_diff, covariate_diff):
    """Residual SD after removing a pre-assignment covariate."""
    x, y = covariate_diff - covariate_diff.mean(), pair_diff - pair_diff.mean()
    slope = (x @ y) / (x @ x)
    return float(np.sqrt(((y - slope * x) ** 2).sum() / (len(y) - 2)))

def pairs_needed(sd_pair_difference, effect, alpha=0.05, power=0.80):
    """Two-sided paired t sample size, iterated for the t quantile."""
    if effect <= 0:
        raise ValueError('effect must be positive')
    n = 10
    for _ in range(100):
        new = max(3, ceil(((t_quantile(1 - alpha / 2, n - 1) + t_quantile(power, n - 1)) * sd_pair_difference / effect) ** 2))
        if new == n:
            break
        n = max(new, n - 1) if new < n else new
    return n

def aa_rejection_rate(daily, runs, seed, alpha=0.05):
    """Share of random schedules that look 'significant' when both arms are the same policy."""
    n = len(daily) // 14
    seeds = np.random.default_rng(seed).integers(0, 2 ** 31, runs)
    return float(np.mean([estimate(daily, assign(n, s), alpha)['p'] < alpha for s in seeds]))
