from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator

def calibrate(model,x,y):
    calibrated=CalibratedClassifierCV(FrozenEstimator(model),method='sigmoid')
    return calibrated.fit(x,y)
