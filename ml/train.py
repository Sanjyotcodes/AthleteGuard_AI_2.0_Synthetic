"""Shared model pipeline used by synth.train_bundle. No held-out outcome labels enter training."""
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

def pipeline(name):
    model=LogisticRegression(C=.1,max_iter=2000,random_state=42) if name=='logistic' else XGBClassifier(n_estimators=100,max_depth=2,learning_rate=.04,subsample=.9,colsample_bytree=.9,reg_lambda=5,n_jobs=2,random_state=42,eval_metric='logloss',device='cpu')
    return Pipeline([('impute',SimpleImputer(strategy='median',add_indicator=True,keep_empty_features=True)),('scale',StandardScaler()),('model',model)])

def check_block(rows,name):
    if len(rows)<30 or rows.label.nunique()!=2 or rows.athlete_id.nunique()<3:raise ValueError(f'Unsupported {name} block; model remains unavailable')
