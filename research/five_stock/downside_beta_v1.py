"""Causal rolling downside beta for offline research, not a trading rule.

Inputs are calendar-aligned adjusted stock closes [day, stock] and a
benchmark close [day]. No missing prices are filled. Each estimate includes
observations through the corresponding close only.
"""
import numpy as np
import pandas as pd


def downside_beta(stock_close, benchmark_close, window=60, min_obs=15, variance_floor=1e-6):
    close = np.asarray(stock_close, dtype=float)
    index = np.asarray(benchmark_close, dtype=float)
    if close.ndim != 2 or index.shape != (close.shape[0],):
        raise ValueError("Expected aligned [day, stock] and [day] arrays")
    if not (2 <= min_obs <= window and np.isfinite(variance_floor) and variance_floor > 0):
        raise ValueError("Invalid window, minimum sample, or variance floor")
    sr = pd.DataFrame(np.where(np.isfinite(close) & (close > 0), close, np.nan))
    mr = pd.Series(np.where(np.isfinite(index) & (index > 0), index, np.nan))
    sr = sr.pct_change(fill_method=None)
    mr = mr.pct_change(fill_method=None)
    down = sr.where(mr < 0, np.nan, axis=0)
    paired = down.notna().mul(mr, axis=0).where(down.notna())
    n = paired.rolling(window, min_periods=min_obs).count()
    roll = paired.rolling(window, min_periods=min_obs)
    var = roll.var()
    cov = (paired * down).rolling(window, min_periods=min_obs).mean()
    cov -= roll.mean() * down.rolling(window, min_periods=min_obs).mean()
    return (cov * n / (n - 1) / var.where(var > variance_floor)).to_numpy()


def _check():
    rb = np.array([0., -.02, -.04, .05, -.01, -.03, .01, -.02, -.04])
    market = 100 * np.cumprod(1 + rb)
    stock = 100 * np.cumprod(1 + np.where(rb < 0, 2 * rb, -.3 * rb))
    input_ = np.column_stack([stock, stock])
    input_[3, 1] = np.nan
    args = dict(window=6, min_obs=3)
    result = downside_beta(input_, market, **args)
    np.testing.assert_allclose(result[:7], downside_beta(input_[:7], market[:7], **args),
                               atol=1e-12, rtol=0, equal_nan=True)
    assert np.isnan(result[3]).all()
    assert np.isnan(result[4, 1])
    np.testing.assert_allclose(result[7:, 0], 2.0, atol=1e-12, rtol=0)
    np.testing.assert_allclose(result[-1, 1], 2.0, atol=1e-12, rtol=0)
    assert np.isnan(downside_beta(input_, np.ones(len(market)), **args)).all()


if __name__ == "__main__":
    _check()
    print("downside beta checks passed")
