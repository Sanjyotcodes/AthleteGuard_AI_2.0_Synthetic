"""Model building blocks for the synthetic experiments (reuses the shared ml/ package)."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.pipeline import Pipeline

from ml.train import pipeline as base_pipeline


class ClipToTrainRange(BaseEstimator, TransformerMixin):
    """Caps each input at the min/max seen in training (NaN stays NaN) so linear models do not extrapolate
    to unseen values (e.g. off-season days_since_last_match). Fitted on training rows only."""

    def fit(self, X, y=None):
        X = pd.DataFrame(X)
        self.feature_names_in_ = np.asarray(X.columns, dtype=object)
        self.lo_ = X.min(skipna=True).to_numpy(dtype=float)
        self.hi_ = X.max(skipna=True).to_numpy(dtype=float)
        return self

    def transform(self, X):
        df = pd.DataFrame(X, columns=self.feature_names_in_).astype(float)
        return df.clip(lower=self.lo_, upper=self.hi_, axis=1)

    def get_feature_names_out(self, input_features=None):
        return self.feature_names_in_

    def capped(self, row):
        """Names of features in a single row that fall outside the training range."""
        v = pd.Series(row, index=self.feature_names_in_).astype(float).to_numpy()
        out = (~np.isnan(v)) & ((v < self.lo_) | (v > self.hi_))
        return [str(f) for f in self.feature_names_in_[out]]


def synthetic_pipeline(model='logistic'):
    base = base_pipeline(model)
    return Pipeline([('clip', ClipToTrainRange())] + base.steps)
