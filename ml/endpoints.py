"""Offline future labels. Deliberately not imported by inference code."""
import numpy as np
import pandas as pd

def build_labels(calendar,features):
    outputs=[]
    for (athlete,season), f in features.groupby(['athlete_id','season']):
        c=calendar[(calendar.athlete_id==athlete)&(calendar.season==season)].set_index('report_date').readiness
        idx=pd.DatetimeIndex(f.as_of)
        future=np.column_stack([c.reindex(idx+pd.Timedelta(days=k)).to_numpy() for k in [1,2,3]])
        threshold=(f.readiness_mean_28d-f.readiness_std_28d).to_numpy()
        positive=(future<=threshold[:,None]).any(axis=1)
        observed=np.isfinite(future).sum(axis=1)
        label=np.where(positive,1,np.where(observed==3,0,np.nan))
        label[(f.readiness_count_28d<14)|(f.readiness_std_28d<=0)|f.readiness_std_28d.isna()]=np.nan
        result=f[['athlete_id','as_of']].copy();result['label']=label;result['future_observed_days']=observed;outputs.append(result)
    return pd.concat(outputs,ignore_index=True)
