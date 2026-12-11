"""One pure, calendar-day, past-only feature builder for offline and HTTP paths."""
import numpy as np
import pandas as pd

WELLNESS = ['readiness','fatigue_burden','sleep_quality','sleep_duration_hours']
FEATURES = [f'{c}_{stat}_{w}d' for c in WELLNESS for w in [3,7,28] for stat in ['mean','std','count']] + [f'{c}_latest' for c in WELLNESS] + [f'{c}_z' for c in WELLNESS] + ['readiness_age','load_sum_7d','load_sum_28d','load_observed_7d','load_observed_28d','acwr_coupled','acwr_uncoupled','load_missing']
POPULATION_FEATURES = [f'{c}_latest' for c in WELLNESS] + ['readiness_age','load_sum_7d','load_sum_28d','load_observed_7d','load_observed_28d','load_missing']

def feature_calendar(calendar):
    frames=[]
    for (athlete,season), group in calendar.groupby(['athlete_id','season'],sort=True):
        g=group.sort_values('report_date').set_index('report_date')
        if g.index.duplicated().any(): raise ValueError('Duplicate athlete-day')
        idx=pd.date_range(g.index.min(),g.index.max(),freq='D');g=g.reindex(idx)
        out=pd.DataFrame(index=idx)
        for col in WELLNESS:
            past=g[col].shift(1)
            for window in [3,7,28]:
                roll=past.rolling(window,min_periods=1)
                for stat in ['mean','std','count']: out[f'{col}_{stat}_{window}d']=getattr(roll,stat)()
            # Last observed value is explicit, accompanied by report age; no interpolation.
            out[f'{col}_latest']=past.ffill()
            sd=out[f'{col}_std_28d'].replace(0,np.nan)
            out[f'{col}_z']=(out[f'{col}_latest']-out[f'{col}_mean_28d'])/sd
        observed_date=pd.Series(idx,index=idx).where(g.readiness.notna()).shift(1).ffill()
        out['readiness_age']=(pd.Series(idx,index=idx)-observed_date).dt.days
        load=g.load.shift(1)
        for w in [7,28]:
            out[f'load_sum_{w}d']=load.rolling(w,min_periods=1).sum()
            out[f'load_observed_{w}d']=load.rolling(w,min_periods=1).count().fillna(0)
        # Ratios require all calendar days observed: absent sessions are never assumed rest.
        weekly=load.rolling(7,min_periods=7).mean();monthly=load.rolling(28,min_periods=28).mean()
        previous=load.shift(7).rolling(28,min_periods=28).mean()
        out['acwr_coupled']=weekly/monthly.where(monthly>0)
        out['acwr_uncoupled']=weekly/previous.where(previous>0)
        out['load_missing']=load.isna().astype(float)
        out['athlete_id']=athlete;out['season']=int(season);out['team_id']=athlete.split('-')[0]
        out['as_of']=idx
        out['eligible']=(out.readiness_count_28d>=14)&(out.readiness_count_7d>=5)&(out.readiness_age<=2)&(out.readiness_std_28d>0)
        frames.append(out.reset_index(drop=True))
    return pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=FEATURES+['athlete_id','season','team_id','as_of','eligible'])

def build_features_as_of(calendar,athlete_id,as_of):
    t=pd.Timestamp(as_of).tz_localize(None).normalize()
    g=calendar[(calendar.athlete_id==athlete_id)&(calendar.report_date<t)&(calendar.report_date.dt.year==t.year)].copy()
    if 'available_at' in g:
        g=g[g.available_at.isna() | (g.available_at<=t)]
    # Only past rows enter the common builder. Add empty cutoff row.
    row={c:np.nan for c in WELLNESS+['load']};row.update(athlete_id=athlete_id,team_id=athlete_id.split('-')[0],season=t.year,report_date=t)
    g=pd.concat([g,pd.DataFrame([row])],ignore_index=True)
    return feature_calendar(g).iloc[-1]

def quality(row):
    count=int(row.get('readiness_count_28d',0) or 0) if pd.notna(row.get('readiness_count_28d')) else 0
    n7=int(row.get('readiness_count_7d',0) or 0) if pd.notna(row.get('readiness_count_7d')) else 0
    age=row.get('readiness_age');reasons=[]
    if count<14:reasons.append('insufficient_history')
    if n7<5:reasons.append('low_reporting_adherence')
    if pd.isna(age) or age>2:reasons.append('stale_or_missing_report')
    if pd.isna(row.get('readiness_std_28d')) or row.get('readiness_std_28d',0)<=0:reasons.append('baseline_variance_unavailable')
    return {'baseline_observations':count,'wellness_adherence_7d':n7/7,'last_report_age_days':age},reasons
