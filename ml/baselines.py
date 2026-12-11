import numpy as np

def prevalence(y): return float(np.mean(y))
def latest_readiness_score(x): return -x['readiness_latest'].to_numpy()
def acwr_rule(x):
    ratio=x['acwr_coupled'].to_numpy()
    return np.where(np.isfinite(ratio),(ratio>1.5).astype(float),np.nan)
