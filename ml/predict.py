import pandas as pd
from ml.common import clean
from ml.feature_engineering import FEATURES,quality
from ml.uncertainty import class_sets,status
from ml.explain import explain

LIMITATIONS=['Decision-support research prototype; not a diagnosis, medical clearance or prescription.','Readiness is self-reported. Temporal/athlete dependence can invalidate nominal conformal coverage.','Routine monitoring does not establish that an athlete is healthy or safe.']

class Predictor:
    """Readiness scorer for a loaded bundle and manifest (see synth.train_bundle / synth.scoring)."""
    def __init__(self,bundle=None,manifest=None,error=None):
        self.bundle=bundle;self.manifest=manifest;self.error=error if bundle is None else None
        if bundle is None and error is None:self.error='model_artifact_missing'

    def predict_many(self,rows,mode='historical_replay',with_explanations=False):
        results=[];eligible=[]
        for _,row in rows.iterrows():
            q,reasons=quality(row)
            out={'athlete_id':row.athlete_id,'as_of':pd.Timestamp(row.as_of).isoformat(),'mode':mode,'endpoint':'readiness_decline_3d','model_version':self.manifest['model_version'] if self.manifest else None,'probability':None,'probability_kind':'unavailable','conformal_set':None,'nominal_coverage':self.manifest['nominal_coverage'] if self.manifest else None,'status':'INSUFFICIENT_DATA','quality':q,'reasons':reasons,'explanation':None,'limitations':LIMITATIONS,'thresholds':self.manifest['thresholds'] if self.manifest else None}
            if not reasons:
                if self.bundle:eligible.append(len(results))
                else:out.update(status='MODEL_UNAVAILABLE',reasons=[self.error])
            results.append(out)
        if eligible:
            x=rows.iloc[eligible][FEATURES];b=self.bundle
            is_calibrated=b.get('calibrated') is not None
            estimator=b['calibrated'] if is_calibrated else b['base']
            p=estimator.predict_proba(x)[:,1]
            try:sets=class_sets(b['conformal'],x) if is_calibrated and b.get('conformal') is not None else None
            except Exception:sets=None
            for n,i in enumerate(eligible):
                labels=[label for label,include in zip(['no_decline','decline'],sets[n]) if include] if sets is not None else None
                out=results[i];out.update(probability=float(p[n]),probability_kind='calibrated' if is_calibrated else 'uncalibrated',conformal_set=labels,status=status(float(p[n]),labels,True,is_calibrated,**b['thresholds']))
                if labels is None:out['reasons'].append('conformal_unavailable')
                elif len(labels)!=1:out['reasons'].append('ambiguous_conformal_set' if labels else 'empty_conformal_set')
                if not is_calibrated:out['reasons'].append('calibration_unavailable')
                if with_explanations:
                    try:out['explanation']=explain(b['base'],b['explainer'],x.iloc[[n]])
                    except Exception:out['reasons'].append('explanation_unavailable')
        return clean(results)
