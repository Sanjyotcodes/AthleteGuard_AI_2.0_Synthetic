export type Status =
  | "ALERT"
  | "WATCH"
  | "ROUTINE"
  | "INSUFFICIENT_DATA"
  | "MODEL_UNAVAILABLE";
export interface Driver {
  feature: string;
  label: string;
  value: number | null;
  baseline: number | null;
  contribution: number;
  category: string;
}
export interface Prediction {
  athlete_id: string;
  as_of: string;
  mode: string;
  endpoint: string;
  model_version: string | null;
  probability: number | null;
  probability_kind: string;
  conformal_set: string[] | null;
  nominal_coverage: number | null;
  status: Status;
  quality: {
    baseline_observations: number;
    wellness_adherence_7d: number | null;
    last_report_age_days: number | null;
  };
  reasons: string[];
  explanation: {
    output_unit: string;
    base_value: number;
    model_output: number;
    features: Driver[];
    note: string;
  } | null;
  limitations: string[];
  snapshot_id: string;
  readiness_latest?: number | null;
  readiness_baseline?: number | null;
  load_7d?: number | null;
  thresholds: { alert: number; watch: number } | null;
  out_of_distribution_features?: string[];
  // Dataset-mode extras (fictional roster in the synthetic demo; club roster with real data).
  player_name?: string;
  position?: string;
  shirt_number?: number;
  availability?: string;
  minutes_last_28d?: number | null;
  prior_injury_count?: number | null;
  injury?: InjuryScore;
}
export interface InjuryScore {
  endpoint: string;
  probability: number | null;
  probability_kind: string;
  status: "ELEVATED" | "TYPICAL" | "NOT_SCORED" | "MODEL_UNAVAILABLE";
  model_version: string | null;
  reasons: string[];
  capped_features: string[];
  threshold_elevated: number | null;
  typical_probability: number | null;
  limitations: string[];
  explanation?: Prediction["explanation"];
}
export interface Squad {
  team_id: string;
  as_of: string;
  mode: string;
  cohort: string;
  rows: Prediction[];
  counts: Record<Status, number>;
  trend: { report_date: string; readiness: number | null; reports: number }[];
  model_version: string | null;
  team_name?: string;
  injury_counts?: Record<string, number>;
  availability_counts?: Record<string, number>;
  source_type?: string;
}
export interface Dataset {
  source: string;
  url: string;
  doi: string;
  license: string;
  attribution: string;
  sha256: string;
  teams: string[];
  min_date: string;
  max_date: string;
  default_as_of: string;
  counts: Record<string, number>;
  available_dates: Record<string, string[]>;
  dictionary: string;
  protocol: string;
  audit: {
    missing_fraction: Record<string, number>;
    cohorts: Record<string, string | number>[];
    duplicates: string;
    membership: string;
  };
  injury_model: { enabled: boolean; reason: string };
  // Dataset-mode fields
  name?: string;
  label?: string;
  source_type?: string;
  season_label?: string;
  team_names?: Record<string, string>;
  roster?: import("./adapters/players").RosterEntry[];
  warmup_until?: string;
  timeline?: [string, string];
  quality?: {
    integrity_pass: number;
    integrity_total: number;
    fidelity_within_tolerance: number;
    fidelity_total: number;
    flagged: { domain: string; stat: string; real: number; synthetic: number; yardstick: number }[];
    events: Record<string, unknown>;
  } | null;
  sources?: { id: string; name: string; status: string; license?: string | null; citation?: string; domain_shift?: string; reason?: string; url?: string }[];
  assumptions?: { id: string; link: string }[];
  data_contract?: Record<string, { required: string[]; optional: string[]; file_optional?: boolean }>;
  dictionary_rows?: { field: string; table: string; dtype: string; unit: string; domain: string; provenance: string; method: string; model_role: string; limitations: string }[];
  protocol_json?: Record<string, unknown>;
  generation?: Record<string, unknown>;
}
export interface History {
  report_date: string;
  readiness: number | null;
  fatigue: number | null;
  sleep_quality: number | null;
  sleep_duration_hours: number | null;
  load: number | null;
  session_count: number | null;
}
export interface Profile {
  athlete_id: string;
  team_id: string;
  as_of: string;
  history: History[];
  injury_reports: { report_date: string; report: string }[];
  prediction: Prediction;
  risk_history: { as_of: string; probability: number | null; status: Status }[];
  baseline: number | null;
  secondary_endpoint: { available: boolean; reason: string };
  profile?: { name: string; team_name: string; position: string; sub_position?: string | null; shirt_number?: number; age?: number; preferred_foot?: string; height_cm?: number };
  availability?: string;
  injury_prediction?: InjuryScore;
  injury_events?: { onset: string; body_area: string; severity: string; days_missed: number | null; games_missed: number | null; return_date: string | null; status: string }[];
  illness_events?: { onset: string; days_ill: number | null; symptoms: string }[];
  appearances?: { date: string; role: string; minutes: number; goals: number; assists: number }[];
  match_load?: Record<string, number | null>;
}
export interface Alert extends Prediction {
  alert_id: string;
  queue_reasons?: string[];
  episode_start?: string;
  review: { acknowledged: boolean; note: string; updated_at: string } | null;
}
export interface Metric {
  n: number;
  events: number;
  prevalence: number;
  auroc: number | null;
  average_precision: number | null;
  brier: number | null;
  log_loss: number | null;
  calibration_slope: number | null;
  calibration_intercept: number | null;
  athletes: number;
  whole_population_rows: number;
  quality_eligible_rows: number;
  abstained_rows: number;
  abstention_rate: number;
  unknown_outcome_rows: number;
  unknown_outcome_scored_rows: number;
  sensitivity: number | null;
  specificity: number | null;
  precision: number | null;
  alerts_per_athlete_week: number;
  new_alert_episodes: number;
  calibration_bins: { predicted: number; observed: number; n: number }[];
  roc: { fpr: number; tpr: number }[];
  pr: { recall: number; precision: number }[];
  uncertainty: {
    nominal_coverage: number;
    observed_coverage: number;
    mean_set_size: number;
    both_fraction: number;
    empty_fraction: number;
  };
  cluster_bootstrap: { auroc_95_interval: number[]; valid_replicates: number };
  baselines: Record<
    string,
    {
      n?: number;
      auroc?: number | null;
      brier?: number | null;
      coverage?: number;
      reason?: string;
      kind?: string;
    }
  >;
}
export interface InjuryMetric {
  n: number;
  events: number;
  prevalence: number;
  auroc: number | null;
  average_precision: number | null;
  brier: number | null;
  calibration_slope: number | null;
  calibration_bins: { predicted: number; observed: number; n: number }[];
  roc: { fpr: number; tpr: number }[];
  pr: { recall: number; precision: number }[];
  athletes: number;
  elevated_share: number;
  elevated_sensitivity: number | null;
  elevated_precision: number | null;
  cluster_bootstrap: { auroc_95_interval: number[] | null; valid_replicates: number };
}
export interface Metrics {
  source_type?: string;
  injury?: {
    model_version: string;
    manifest: { threshold_elevated: number; elevated_quantile: number };
    cohorts: Record<string, InjuryMetric>;
    assumption_sensitivity: Record<string, Record<string, { auroc: number; prevalence: number; n: number }>>;
  };
  missingness_stress?: {
    scenarios: {
      cohort: string;
      removal_fraction: number;
      n: number;
      auroc: number | null;
      abstention_rate: number;
    }[];
  } | null;
  available: boolean;
  reason?: string;
  model_version: string;
  cohorts: Record<string, Metric>;
  pending: string[];
  limitations: string[];
  targets: Record<string, number | number[]>;
  target_alert_policy_feasible_on_development: boolean;
  model_manifest: {
    champion: string;
    thresholds: { alert: number; watch: number };
    bundle_sha256: string;
  };
  development: {
    comparisons: {
      model: string;
      features: string;
      mean_auroc: number;
      mean_ap: number;
      mean_brier: number;
    }[];
    policy_target_feasible: boolean;
    blocks: Record<
      string,
      {
        n: number;
        athletes: number;
        events: number;
        start: string;
        end: string;
      }
    >;
  };
}
