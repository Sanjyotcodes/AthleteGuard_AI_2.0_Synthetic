import numpy as np
from mapie.classification import SplitConformalClassifier

def conformalize(calibrated,x,y):
    obj=SplitConformalClassifier(calibrated,confidence_level=0.9,conformity_score='lac',prefit=True,n_jobs=1,random_state=42)
    obj.conformalize(x,y)
    return obj

def class_sets(obj,x):
    _,sets=obj.predict_set(x)
    return np.asarray(sets,dtype=bool)[:,:,0]

def status(probability,labels,eligible,calibrated,alert,watch):
    if not eligible:return 'INSUFFICIENT_DATA'
    if calibrated and probability>=alert and labels==['decline']:return 'ALERT'
    if probability>=watch or labels!=['no_decline']:return 'WATCH'
    return 'ROUTINE'
