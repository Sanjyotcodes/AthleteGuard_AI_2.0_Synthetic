import numpy as np
import pandas as pd
import pytest
from ml.feature_engineering import build_features_as_of,feature_calendar,FEATURES,quality
from ml.endpoints import build_labels
from ml.preprocessing import aggregate_sessions
from ml.uncertainty import status

@pytest.fixture
def fixture_calendar():
    dates=pd.date_range('2020-01-01',periods=45)
    frames=[]
    for athlete in ['AG-SYN-000001','AG-SYN-000002']:
        frames.append(pd.DataFrame({'athlete_id':athlete,'team_id':'T01','season':2020,'report_date':dates,'available_at':dates+pd.Timedelta(days=1),'readiness':np.tile([6.,8.,7.],15),'fatigue_burden':2.,'sleep_quality':4.,'sleep_duration_hours':8.,'load':100.}))
    return pd.concat(frames,ignore_index=True)

def test_future_and_other_athlete_invariance(fixture_calendar):
    c=fixture_calendar;t='2020-02-01';before=build_features_as_of(c,'AG-SYN-000001',t)
    changed=c.copy();mask=(changed.report_date>=pd.Timestamp(t))|changed.athlete_id.eq('AG-SYN-000002')
    changed.loc[mask,['readiness','load','fatigue_burden']]=999
    after=build_features_as_of(changed,'AG-SYN-000001',t)
    pd.testing.assert_series_equal(before,after)

def test_hand_calendar_and_cutoff(fixture_calendar):
    c=fixture_calendar;t=pd.Timestamp('2020-02-01');r=build_features_as_of(c,'AG-SYN-000001',t)
    raw=c[(c.athlete_id=='AG-SYN-000001')&c.report_date.between(t-pd.Timedelta(days=28),t-pd.Timedelta(days=1))]
    assert r.readiness_mean_28d==pytest.approx(raw.readiness.mean())
    assert r.readiness_std_28d==pytest.approx(raw.readiness.std())
    assert r.load_sum_7d==700
    assert r.acwr_coupled==1
    assert r.readiness_count_28d==28

def test_missing_calendar_not_last_28_reports(fixture_calendar):
    c=fixture_calendar;c=c[~c.report_date.eq('2020-01-20')]
    r=build_features_as_of(c,'AG-SYN-000001','2020-02-01');assert r.readiness_count_28d==27

def test_future_availability_excluded(fixture_calendar):
    c=fixture_calendar.copy();c.loc[c.report_date.eq('2020-01-31'),'available_at']=pd.Timestamp('2020-02-05')
    r=build_features_as_of(c,'AG-SYN-000001','2020-02-01');assert r.readiness_age==2

def test_unknown_followup_not_negative(fixture_calendar):
    c=fixture_calendar.copy();t=pd.Timestamp('2020-02-01')
    c.loc[c.report_date>t,'readiness']=np.nan
    f=feature_calendar(c);labels=build_labels(c,f)
    assert labels[labels.as_of.eq(t)].label.isna().all()
    c.loc[c.report_date.eq(t+pd.Timedelta(days=2)),'readiness']=1
    labels=build_labels(c,feature_calendar(c));assert labels[labels.as_of.eq(t)].label.eq(1).all()

def test_zero_variance_and_cold_start(fixture_calendar):
    c=fixture_calendar.copy();c.readiness=7
    r=build_features_as_of(c,'AG-SYN-000001','2020-02-01');assert 'baseline_variance_unavailable' in quality(r)[1]
    r=build_features_as_of(c,'AG-SYN-000001','2020-01-04');assert 'insufficient_history' in quality(r)[1]

def test_sessions_zero_missing_multiple():
    s=pd.DataFrame({'athlete_id':['A']*4,'report_date':pd.to_datetime(['2020-01-01','2020-01-01','2020-01-02','2020-01-03']),'rpe':[2,3,0,np.nan],'duration':[10,20,0,30]})
    r=aggregate_sessions(s);assert r.load.tolist()[:2]==[80,0];assert np.isnan(r.load.iloc[2])

def test_zero_denominator_and_duplicate_rejection(fixture_calendar):
    c=fixture_calendar.copy();c.load=0
    assert np.isnan(build_features_as_of(c,'AG-SYN-000001','2020-02-01').acwr_coupled)
    with pytest.raises(ValueError):feature_calendar(pd.concat([c,c.iloc[[0]]]))

def test_batch_online_parity(fixture_calendar):
    f=feature_calendar(fixture_calendar);r=f[(f.athlete_id=='AG-SYN-000001')&f.as_of.eq('2020-02-01')].iloc[0]
    online=build_features_as_of(fixture_calendar,'AG-SYN-000001','2020-02-01')
    np.testing.assert_allclose(r[FEATURES].to_numpy(float),online[FEATURES].to_numpy(float),equal_nan=True)

@pytest.mark.parametrize('p,labels,eligible,calibrated,expected',[(.8,['decline'],True,True,'ALERT'),(.8,['decline'],False,True,'INSUFFICIENT_DATA'),(.8,['decline'],True,False,'WATCH'),(.1,['no_decline'],True,True,'ROUTINE'),(.1,None,True,True,'WATCH'),(.1,[],True,True,'WATCH'),(.1,['no_decline','decline'],True,True,'WATCH')])
def test_policy(p,labels,eligible,calibrated,expected):assert status(p,labels,eligible,calibrated,.8,.4)==expected
