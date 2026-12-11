import pandas as pd
import numpy as np

def aggregate_sessions(sessions):
    s = sessions.copy()
    s['load'] = s.rpe * s.duration
    s['component_missing'] = s[['rpe', 'duration']].isna().any(axis=1)
    g = s.groupby(['athlete_id', 'report_date'], sort=True)
    out = g.agg(session_count=('load', 'size'), incomplete=('component_missing', 'any'))
    out['load'] = g['load'].sum(min_count=1)
    out.loc[out.incomplete, 'load'] = np.nan
    return out.reset_index()

def make_athlete_calendar(wellness, daily):
    merged = wellness.merge(daily, on=['athlete_id','report_date'], how='outer', validate='one_to_one')
    merged['team_id'] = merged.athlete_id.str.split('-').str[0]
    merged['season'] = merged.report_date.dt.year
    frames = []
    for (athlete, season), g in merged.groupby(['athlete_id','season']):
        idx = pd.date_range(g.report_date.min(), g.report_date.max(), freq='D')
        g = g.set_index('report_date').reindex(idx).rename_axis('report_date').reset_index()
        g['athlete_id'] = athlete; g['team_id'] = athlete.split('-')[0]; g['season'] = season
        g['wellness_observed'] = g.readiness.notna()
        # Date-only source: conservatively available the following midnight.
        g['available_at'] = g.report_date + pd.Timedelta(days=1)
        frames.append(g)
    out = pd.concat(frames, ignore_index=True)
    assert not out.duplicated(['athlete_id','report_date']).any()
    return out
