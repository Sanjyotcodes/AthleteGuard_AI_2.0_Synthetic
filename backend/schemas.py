from datetime import date
from typing import Literal
from pydantic import BaseModel,Field,ConfigDict

class SandboxInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    mode:Literal['sandbox']
    athlete_id:str=Field(min_length=1,max_length=100)
    context_as_of:date
    readiness:float=Field(ge=1,le=10)
    fatigue:float|None=Field(default=None,ge=1,le=5)
    sleep_quality:float|None=Field(default=None,ge=1,le=5)
    sleep_duration_hours:float|None=Field(default=None,ge=0,le=24)

class ReviewInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    acknowledged:bool=True
    note:str=Field(default='',max_length=2000)

class Quality(BaseModel):
    baseline_observations:int
    wellness_adherence_7d:float|None
    last_report_age_days:float|None

class Prediction(BaseModel):
    model_config=ConfigDict(extra='allow')
    athlete_id:str
    as_of:str
    mode:Literal['historical_replay','sandbox']
    endpoint:Literal['readiness_decline_3d']
    model_version:str|None
    probability:float|None=Field(ge=0,le=1)
    probability_kind:Literal['calibrated','uncalibrated','unavailable']
    conformal_set:list[Literal['decline','no_decline']]|None
    nominal_coverage:float|None
    status:Literal['ALERT','WATCH','INSUFFICIENT_DATA','ROUTINE','MODEL_UNAVAILABLE']
    quality:Quality
    reasons:list[str]
    explanation:dict|None
    limitations:list[str]

class ScenarioInput(BaseModel):
    """Training / match / sleep what-if on an in-memory copy of one athlete's past records (dataset mode)."""
    model_config=ConfigDict(extra='forbid')
    athlete_id:str=Field(min_length=1,max_length=100)
    as_of:date
    sleep_hours_change:float=Field(0,ge=-4,le=4)
    sleep_nights:int=Field(3,ge=1,le=7)
    training_load_multiplier:float=Field(1,ge=0,le=2)
    extra_match_minutes:int=Field(0,ge=0,le=120)
    extra_match_days_ago:int=Field(2,ge=1,le=6)
    rest_days:int=Field(0,ge=0,le=7)
    drop_reports_days:int=Field(0,ge=0,le=7)
