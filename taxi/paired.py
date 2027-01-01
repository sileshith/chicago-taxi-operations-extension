"""Paired, week-blocked inference on simulated daily outcomes."""
from functools import lru_cache
from math import exp, lgamma, log, sqrt
import numpy as np

def _t_sf(t, df):
    """Upper-tail Student t probability by Simpson integration (no SciPy dependency)."""
    if t < 0:
        return 1 - _t_sf(-t, df)
    c = exp(lgamma((df + 1) / 2) - lgamma(df / 2)) / sqrt(df * np.pi)
    x = np.linspace(0, t, 4001)
    y = c * (1 + x * x / df) ** (-(df + 1) / 2)
    area = (x[1] - x[0]) / 3 * (y[0] + y[-1] + 4 * y[1:-1:2].sum() + 2 * y[2:-1:2].sum()) if t > 0 else 0.0
    return max(0.0, 0.5 - area)

@lru_cache(maxsize=4096)
def t_quantile(p, df):
    lo, hi = 0.0, 200.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _t_sf(mid, df) > 1 - p else (lo, mid)
    return (lo + hi) / 2

def paired_t(diff, alpha=0.05):
    d = np.asarray(diff, float)
    n = len(d)
    if n < 2:
        raise ValueError('need at least two pairs')
    mean, se = float(d.mean()), float(d.std(ddof=1) / sqrt(n))
    half = t_quantile(1 - alpha / 2, n - 1) * se
    p = 2 * _t_sf(abs(mean) / se, n - 1) if se > 0 else (1.0 if mean == 0 else 0.0)
    return {'n': n, 'estimate': mean, 'se': se, 'ci': [mean - half, mean + half], 'p': float(min(1, p))}

def week_blocks(n_days):
    """Consecutive 7-day blocks; a trailing partial week joins the last block."""
    return np.minimum(np.arange(n_days) // 7, max(1, n_days // 7) - 1)

def block_rates(num, den, blocks):
    k = blocks.max() + 1
    return np.bincount(blocks, num, k) / np.bincount(blocks, den, k)

def compare(control, treatment, num, den, alpha=0.05, draws=5000, seed=0, scale=100.0):
    """Compare a ratio metric. Inputs are [replication, day, metric] with common requests.

    Replications are averaged first: more seeds shrink Monte Carlo noise but do not
    create more independent evidence. The week is the unit for the interval.
    """
    c, t = control.sum(axis=0), treatment.sum(axis=0)
    blocks = week_blocks(c.shape[0])
    diff = scale * (block_rates(t[:, num], t[:, den], blocks) - block_rates(c[:, num], c[:, den], blocks))
    result = paired_t(diff, alpha)
    overall_c, overall_t = (scale * x[:, num].sum() / x[:, den].sum() for x in (c, t))
    per_rep = scale * (treatment[:, :, num].sum(1) / treatment[:, :, den].sum(1)
                       - control[:, :, num].sum(1) / control[:, :, den].sum(1))
    idx = np.random.default_rng(seed).integers(0, len(diff), (draws, len(diff)))
    boot = diff[idx].mean(axis=1)
    result.update({'control': float(overall_c), 'treatment': float(overall_t),
                   'pooled_difference': float(overall_t - overall_c),
                   'bootstrap_ci': [float(q) for q in np.quantile(boot, [alpha / 2, 1 - alpha / 2])],
                   'monte_carlo_se': float(per_rep.std(ddof=1) / sqrt(len(per_rep))) if len(per_rep) > 1 else None,
                   'weekly_differences': [float(x) for x in diff]})
    return result

def holm(pvalues):
    order = np.argsort(pvalues)
    out, running = np.empty(len(pvalues)), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        out[i] = running
    return out.tolist()

def decide(primary, guardrails, minimum_effect):
    lo, hi = primary['ci']
    if not all(g['pass'] for g in guardrails.values()):
        return 'HOLD: a guardrail failed'
    if lo >= minimum_effect:
        return 'SUPPORTS PILOT: simulated gain exceeds the minimum meaningful effect'
    if hi < minimum_effect:
        return 'HOLD: simulated gain is smaller than the minimum meaningful effect'
    return 'INCONCLUSIVE: interval includes the minimum meaningful effect'
