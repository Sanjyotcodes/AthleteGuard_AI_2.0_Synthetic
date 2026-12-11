import numpy as np
import pandas as pd
import shap

def make_explainer(pipeline,background):
    transformed=pipeline[:-1].transform(background)
    model=pipeline[-1]
    if hasattr(model,'coef_'):return shap.LinearExplainer(model,transformed)
    return shap.TreeExplainer(model,data=transformed,model_output='raw')

def explain(pipeline,explainer,x):
    transformed=pipeline[:-1].transform(x)
    explanation=explainer(transformed)
    values=np.asarray(explanation.values)[0];base=float(np.asarray(explanation.base_values).reshape(-1)[0])
    model=pipeline[-1]
    raw=float(model.decision_function(transformed)[0]) if hasattr(model,'decision_function') else float(model.predict(transformed,output_margin=True)[0])
    if not np.isclose(base+values.sum(),raw,atol=2e-4):raise ValueError('SHAP reconstruction failed')
    names=pipeline[:-1].get_feature_names_out()
    items=[]
    for name,contribution in zip(names,values):
        original=str(name).replace('missingindicator_','')
        category='data_quality' if 'missingindicator' in name or 'count' in name or 'age' in name or 'missing' in name or 'observed' in name else 'potentially_modifiable' if 'latest' in name else 'historical'
        value=float(pd.isna(x.iloc[0][original])) if str(name).startswith('missingindicator_') and original in x else float(x.iloc[0][original]) if original in x else None
        items.append({'feature':str(name),'label':str(name).replace('_',' '),'value':value,'baseline':float(x.iloc[0].get(original.replace('_latest','_mean_28d'),np.nan)) if '_latest' in original and not str(name).startswith('missingindicator_') else None,'contribution':float(contribution),'category':category})
    return {'output_unit':'raw log-odds','base_value':base,'model_output':raw,'features':sorted(items,key=lambda a:abs(a['contribution']),reverse=True),'reconstruction_error':float(abs(base+values.sum()-raw)),'note':'Explains the fitted base model; calibration is a separate transformation. Associations are not causes.'}
