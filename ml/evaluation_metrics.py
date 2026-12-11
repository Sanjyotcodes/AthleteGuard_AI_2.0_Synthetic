import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss, log_loss, confusion_matrix, roc_curve, precision_recall_curve
from sklearn.linear_model import LogisticRegression

def probability_metrics(y,p):
    y=np.asarray(y,dtype=int);p=np.asarray(p,dtype=float)
    if len(y)==0:return {'n':0,'reason':'no_observed_eligible_outcomes'}
    both=len(np.unique(y))==2
    result={'n':len(y),'events':int(y.sum()),'prevalence':float(y.mean()),'auroc':float(roc_auc_score(y,p)) if both else None,'average_precision':float(average_precision_score(y,p)) if both else None,'brier':float(brier_score_loss(y,p)),'log_loss':float(log_loss(y,p,labels=[0,1])),'metric_reason':None if both else 'one_class_cohort'}
    bins=[]
    for lo in np.linspace(0,.9,10):
        mask=(p>=lo)&(p<lo+.1 if lo<.9 else p<=1)
        if mask.any():bins.append({'predicted':float(p[mask].mean()),'observed':float(y[mask].mean()),'n':int(mask.sum())})
    result['calibration_bins']=bins
    result['calibration_slope']=None;result['calibration_intercept']=None
    if both and np.std(p)>1e-8:
        logit=np.log(np.clip(p,1e-6,1-1e-6)/np.clip(1-p,1e-6,1))[:,None]
        reg=LogisticRegression(C=1e6,max_iter=2000).fit(logit,y)
        result.update(calibration_slope=float(reg.coef_[0,0]),calibration_intercept=float(reg.intercept_[0]))
    if both:
        fpr,tpr,_=roc_curve(y,p);precision,recall,_=precision_recall_curve(y,p)
        pick=lambda n:np.unique(np.linspace(0,n-1,min(n,60),dtype=int))
        result['roc']=[{'fpr':float(fpr[i]),'tpr':float(tpr[i])} for i in pick(len(fpr))]
        result['pr']=[{'recall':float(recall[i]),'precision':float(precision[i])} for i in pick(len(precision))]
    else:result.update(roc=[],pr=[])
    return result

def decisions_metrics(rows,y,alert):
    y=np.asarray(y,dtype=int);alert=np.asarray(alert,dtype=bool)
    tn,fp,fn,tp=confusion_matrix(y,alert,labels=[0,1]).ravel()
    s=rows[['athlete_id','as_of']].copy();s['alert']=alert;s=s.sort_values(['athlete_id','as_of'])
    prev=s.groupby('athlete_id').alert.shift().eq(True)
    consecutive=s.groupby('athlete_id').as_of.diff().dt.days.eq(1)
    episodes=int((s.alert&~(prev&consecutive)).sum())
    return {'confusion_matrix':[[int(tn),int(fp)],[int(fn),int(tp)]],'sensitivity':float(tp/(tp+fn)) if tp+fn else None,'specificity':float(tn/(tn+fp)) if tn+fp else None,'precision':float(tp/(tp+fp)) if tp+fp else None,'daily_alert_rate':float(alert.mean()) if len(alert) else None,'new_alert_episodes':episodes,'alerts_per_athlete_week':episodes/(len(rows)/7) if len(rows) else None,'burden_denominator':'Scored eligible athlete-calendar days / 7; unobserved-label days included when supplied'}

def cluster_bootstrap(rows,y,p,repeats=100):
    ids=rows.athlete_id.unique();rng=np.random.default_rng(42);vals=[];failed=0
    if len(ids)<3:return {'reason':'fewer_than_three_athletes','valid_replicates':0}
    groups={a:np.flatnonzero(rows.athlete_id.to_numpy()==a) for a in ids}
    y=np.asarray(y);p=np.asarray(p)
    for _ in range(repeats):
        idx=np.concatenate([groups[a] for a in rng.choice(ids,len(ids),replace=True)])
        if len(np.unique(y[idx]))<2:failed+=1;continue
        vals.append(roc_auc_score(y[idx],p[idx]))
    return {'method':'athlete-cluster percentile bootstrap, all rows retained per sampled athlete','requested_replicates':repeats,'valid_replicates':len(vals),'failed_replicates':failed,'auroc_95_interval':np.percentile(vals,[2.5,97.5]).tolist() if vals else None}
