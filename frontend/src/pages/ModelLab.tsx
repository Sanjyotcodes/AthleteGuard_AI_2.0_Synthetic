import { useEffect, useState } from "react";
import { Activity, AlertTriangle, ChartNoAxesCombined, Shield, Target } from "lucide-react";
import { Empty, ErrorBox, Loading, Panel, Stat, useResource } from "../components/ui";
import { MetricChart, curveAxes, curveData } from "../components/charts";
import { ReadingGuide } from "../components/analysis/Analysis";
import { human, num, pct } from "../lib/format";
import type { InjuryMetric, Metric, Metrics } from "../types";

const STEPS = [
  { id: "ml-what", label: "What is measured, on whom?" },
  { id: "ml-output", label: "Headline measured results" },
  { id: "ml-targets", label: "Measured vs research targets" },
  { id: "ml-curves", label: "Calibration & ranking curves" },
  { id: "ml-details", label: "Full measured details" },
];

const GLOSSARY: [string, string][] = [
  ["AUROC", "How well scores rank athletes-days with a later decline above those without. 0.5 = no better than chance, 1.0 = perfect ranking. It is ranking discrimination, not accuracy."],
  ["Average precision (AP)", "Summarises the precision–recall curve. It depends on how common the event is: a no-skill ranker scores about the observed prevalence."],
  ["Brier score", "Mean squared error of the probabilities against observed outcomes. Lower is better."],
  ["Calibration slope", "Whether predicted probabilities are too extreme (<1) or too timid (>1) on new data. 1 is ideal."],
  ["Conformal coverage", "How often the observed outcome fell inside the outcome set. Nominal = design target; measured = what happened in this cohort."],
  ["Bootstrap interval", "Uncertainty of the cohort AUROC estimate from resampling athletes. It is not an interval for any individual player."],
];

type TargetRow = { name: string; measured: string; target: string; verdict: "met" | "not met" | "pending" | "context"; note: string };

function targetRows(m: Metric, data: Metrics): TargetRow[] {
  const t = data.targets as Record<string, number | number[]>;
  const slope = t.calibration_slope as number[] | undefined;
  const rows: TargetRow[] = [];
  const auroc = t.temporal_auroc as number | undefined;
  if (auroc != null)
    rows.push({
      name: "AUROC",
      measured: num(m.auroc, 3),
      target: `≥ ${auroc.toFixed(2)}`,
      verdict: m.auroc == null ? "pending" : m.auroc >= auroc ? "met" : "not met",
      note: `${m.n.toLocaleString()} scored observed-outcome rows · ${m.events.toLocaleString()} events · ${m.athletes} athletes`,
    });
  if (slope)
    rows.push({
      name: "Calibration slope",
      measured: num(m.calibration_slope),
      target: `${slope[0]}–${slope[1]}`,
      verdict: m.calibration_slope == null ? "pending" : m.calibration_slope >= slope[0] && m.calibration_slope <= slope[1] ? "met" : "not met",
      note: `Intercept ${num(m.calibration_intercept)} · ${m.calibration_bins.length} calibration bins`,
    });
  const cov = t.conformal_nominal_coverage as number | undefined;
  if (cov != null)
    rows.push({
      name: "Conformal coverage",
      measured: pct(m.uncertainty.observed_coverage, 1),
      target: `nominal ${pct(cov)}`,
      verdict: m.uncertainty.observed_coverage >= cov ? "met" : "not met",
      note: `Mean set size ${num(m.uncertainty.mean_set_size)} · both-outcome sets ${pct(m.uncertainty.both_fraction, 1)}: coverage is reached mostly by saying "both"`,
    });
  const sens = t.sensitivity as number | undefined;
  if (sens != null)
    rows.push({
      name: "Strict Alert sensitivity",
      measured: pct(m.sensitivity, 1),
      target: `≥ ${pct(sens)}`,
      verdict: m.sensitivity == null ? "pending" : m.sensitivity >= sens ? "met" : "not met",
      note: m.new_alert_episodes === 0 ? "No strict Alert episodes were issued in this cohort." : `${m.new_alert_episodes} new Alert episodes`,
    });
  const burden = t.alerts_per_athlete_week as number | undefined;
  if (burden != null)
    rows.push({
      name: "Alert burden / athlete-week",
      measured: num(m.alerts_per_athlete_week, 3),
      target: `≤ ${burden}`,
      verdict: m.new_alert_episodes === 0 ? "context" : m.alerts_per_athlete_week <= burden ? "met" : "not met",
      note: m.new_alert_episodes === 0 ? "Within limit only because zero strict Alerts were issued — not evidence of a useful policy." : "",
    });
  if (t.shap_top5_overlap != null)
    rows.push({
      name: "SHAP top-5 stability",
      measured: "—",
      target: `overlap ≥ ${t.shap_top5_overlap}`,
      verdict: "pending",
      note: "100-refit SHAP stability is listed under research still pending.",
    });
  if (t.maximum_cross_team_auroc_drop != null)
    rows.push({
      name: "Cross-team AUROC drop",
      measured: "—",
      target: `≤ ${t.maximum_cross_team_auroc_drop}`,
      verdict: "context",
      note: "Not returned as a single value; compare the temporal and external held-out cohorts with the selector.",
    });
  return rows;
}

export function ModelLab() {
  const { data, error, loading, reload } = useResource<Metrics>("/metrics");
  const [cohort, setCohort] = useState("");
  const [curve, setCurve] = useState("roc");
  useEffect(() => {
    if (data?.available && data.cohorts && !data.cohorts[cohort]) setCohort(Object.keys(data.cohorts)[0]);
  }, [data, cohort]);
  if (error) return <ErrorBox error={error} retry={reload} />;
  if (loading || !data) return <Loading />;
  if (!data.available) return <Empty title="Model evaluation unavailable">{data.reason}</Empty>;
  const m = data.cohorts[cohort];
  if (!m) return <Loading />;
  const boot = m.cluster_bootstrap as Metric["cluster_bootstrap"] & { method?: string; requested_replicates?: number; failed_replicates?: number };
  const pts = curveData(m, curve);
  const ax = curveAxes[curve];
  return (
    <>
      <div className="section-toolbar">
        <div>
          <span className="eyebrow">Measured · locked before testing</span>
          <p>
            Champion: {data.model_manifest.champion.toUpperCase()} · {data.model_version}
          </p>
        </div>
        <label>
          Held-out cohort
          <select value={cohort} onChange={(e) => setCohort(e.target.value)}>
            {Object.keys(data.cohorts).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
      </div>
      {data.source_type === "synthetic" && (
        <div className="notice amber">
          <AlertTriangle size={21} aria-hidden="true" />
          <div>
            <strong>These results are measured on simulated players</strong>
            <p>
              They show how the models behave on the demonstration dataset, not how accurate they would be with real athletes. With club data, the
              same training and testing steps run again on that data and this page shows those results instead.
            </p>
          </div>
        </div>
      )}
      <ReadingGuide steps={STEPS} />
      <Panel id="ml-what" step={1} title="What is measured, and on whom?" sub={`${cohort} · held out from all model fitting and threshold choice`}>
        <div className="denominators">
          <div><strong>{m.whole_population_rows.toLocaleString()}</strong><span>athlete-calendar days in cohort</span></div>
          <div><strong>{m.quality_eligible_rows.toLocaleString()}</strong><span>passed the data-quality gate</span></div>
          <div><strong>{m.n.toLocaleString()}</strong><span>scored with an observed outcome</span></div>
          <div><strong>{m.events.toLocaleString()}</strong><span>observed declines ({pct(m.prevalence, 1)} prevalence)</span></div>
          <div><strong>{m.athletes}</strong><span>athletes</span></div>
        </div>
        <p className="caption">
          Each score predicts a self-reported readiness decline in the next 3 days. Abstentions ({pct(m.abstention_rate, 1)}) and unknown outcomes
          ({m.unknown_outcome_scored_rows.toLocaleString()} scored rows) are excluded from the metrics and reported below; they are part of the result.
        </p>
      </Panel>
      <div className="stats four" id="ml-output" tabIndex={-1}>
        <Stat label="AUROC" value={num(m.auroc, 3)} note="Ranking skill: 0.5 = coin flip, 1.0 = perfect. Target ≥ 0.70" icon={<ChartNoAxesCombined size={19} aria-hidden="true" />} />
        <Stat label="Average precision" value={num(m.average_precision, 3)} note={`Hit rate among top-ranked days; a coin flip scores ≈ ${pct(m.prevalence, 0)}`} icon={<Target size={19} aria-hidden="true" />} />
        <Stat label="Brier score" value={num(m.brier, 3)} note="Average error of the percentages; lower is better" icon={<Activity size={19} aria-hidden="true" />} />
        <Stat label="Uncertainty-set coverage" value={pct(m.uncertainty.observed_coverage, 1)} note="How often the true outcome was inside the set; design target 90%" icon={<Shield size={19} aria-hidden="true" />} />
      </div>
      <div className="notice amber">
        <AlertTriangle size={21} aria-hidden="true" />
        <div>
          <strong>Research targets are not performance claims</strong>
          <p>
            {data.target_alert_policy_feasible_on_development
              ? "Development policy met the stated operating target."
              : "The strict Alert policy did not meet the development sensitivity / burden target."}{" "}
            Recorded results and uncertainty remain visible. No thresholds were changed after held-out testing.
          </p>
        </div>
      </div>
      <div className="two-col wide-left">
        <Panel id="ml-targets" step={3} title="Measured vs research targets" sub={`${cohort} · both values shown; verdict is a direct comparison`}>
          <div className="table-wrap">
            <table className="target-table">
              <thead>
                <tr>
                  <th>Measure</th>
                  <th>Measured</th>
                  <th>Target</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {targetRows(m, data).map((r) => (
                  <tr key={r.name}>
                    <td>
                      <strong>{r.name}</strong>
                      {r.note && <small className="reason">{r.note}</small>}
                    </td>
                    <td className="tabular">{r.measured}</td>
                    <td className="tabular">{r.target}</td>
                    <td>
                      <span className={`verdict ${r.verdict.replace(" ", "-")}`}>
                        {r.verdict === "met" ? "✓ Met" : r.verdict === "not met" ? "✕ Not met" : r.verdict === "pending" ? "… Pending" : "ⓘ Context"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel title="Glossary" sub="Short definitions; supplements the labels below">
          <dl className="glossary">
            {GLOSSARY.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </Panel>
      </div>
      <div className="two-col" id="ml-curves" tabIndex={-1}>
        <Panel title="Probability calibration" sub="X: mean predicted probability · Y: observed event fraction" step={4}>
          <MetricChart m={m} kind="calibration" />
          <div className="metric-inline">
            <span>Slope <b>{num(m.calibration_slope)}</b></span>
            <span>Intercept <b>{num(m.calibration_intercept)}</b></span>
            <span>Target slope <b>0.8–1.2</b></span>
          </div>
          <p className="caption">Dashed diagonal = perfect calibration. Points: {m.calibration_bins.map((b) => `n=${b.n}`).join(", ")}.</p>
        </Panel>
        <Panel
          title={curve === "roc" ? "ROC curve" : "Precision–recall curve"}
          sub={curve === "roc" ? "X: false positive rate · Y: true positive rate" : "X: recall · Y: precision"}
          action={
            <select aria-label="Metric curve" value={curve} onChange={(e) => setCurve(e.target.value)}>
              <option value="roc">ROC</option>
              <option value="pr">Precision–recall</option>
            </select>
          }
        >
          <MetricChart m={m} kind={curve} />
          <p className="caption">
            AUROC 95% athlete-cluster bootstrap interval:{" "}
            {m.cluster_bootstrap.auroc_95_interval?.map((v) => num(v, 3)).join(" – ") || "Unavailable"} ·{" "}
            {m.cluster_bootstrap.valid_replicates} valid replicates.
            {boot.method ? ` Method: ${boot.method}` : ""}
            {boot.requested_replicates != null ? ` (${boot.requested_replicates} requested, ${boot.failed_replicates ?? 0} failed).` : ""}{" "}
            {curve === "roc" ? "Dashed diagonal = chance ranking." : "Dashed line = observed prevalence (no-skill level)."}
          </p>
          <details className="data-table">
            <summary>All {pts.length} curve points as a table</summary>
            <div className="table-wrap tall">
              <table>
                <thead>
                  <tr>
                    <th>{ax.x}</th>
                    <th>{ax.y}</th>
                  </tr>
                </thead>
                <tbody>
                  {pts.map((d, i) => (
                    <tr key={i}>
                      <td className="tabular">{num(d[ax.xKey], 4)}</td>
                      <td className="tabular">{num(d[ax.yKey], 4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </Panel>
      </div>
      <div className="two-col" id="ml-details" tabIndex={-1}>
        <Panel title="Coverage & operational burden" sub="Denominators and abstentions are part of the result" step={5}>
          <dl className="facts">
            <div><dt>Observed-outcome scored rows</dt><dd>{m.n.toLocaleString()} / {m.athletes} athletes</dd></div>
            <div><dt>Events / scored outcomes</dt><dd>{m.events.toLocaleString()} / {m.n.toLocaleString()}</dd></div>
            <div><dt>All athlete-calendar days</dt><dd>{m.whole_population_rows.toLocaleString()}</dd></div>
            <div><dt>Quality-eligible days</dt><dd>{m.quality_eligible_rows.toLocaleString()}</dd></div>
            <div><dt>Abstention</dt><dd>{pct(m.abstention_rate, 1)} · {m.abstained_rows.toLocaleString()} days</dd></div>
            <div><dt>Unknown outcomes among scored</dt><dd>{m.unknown_outcome_scored_rows.toLocaleString()}</dd></div>
            <div><dt>Strict new Alert episodes</dt><dd>{m.new_alert_episodes}</dd></div>
            <div><dt>Alerts / eligible athlete-week</dt><dd>{num(m.alerts_per_athlete_week, 3)}</dd></div>
            <div><dt>Alert row sensitivity / precision</dt><dd>{pct(m.sensitivity, 1)} / {pct(m.precision, 1)}</dd></div>
            <div><dt>Mean conformal set size</dt><dd>{num(m.uncertainty.mean_set_size)}</dd></div>
            <div><dt>Both-outcome sets</dt><dd>{pct(m.uncertainty.both_fraction, 1)}</dd></div>
            <div><dt>Empty sets</dt><dd>{pct(m.uncertainty.empty_fraction, 1)}</dd></div>
            <div><dt>Alert row specificity</dt><dd>{pct(m.specificity, 1)}</dd></div>
            <div><dt>Log loss</dt><dd>{num(m.log_loss, 3)}</dd></div>
            <div><dt>Unknown-outcome days (all)</dt><dd>{m.unknown_outcome_rows.toLocaleString()}</dd></div>
          </dl>
        </Panel>
        <Panel title="Held-out baseline comparison" sub="Same eligible observed-outcome rows unless coverage is stated">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Comparator</th>
                  <th>Rows</th>
                  <th>AUROC</th>
                  <th>Brier</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(m.baselines)
                  .filter(([k]) => k !== "acwr_coupled_1_5" && k !== "locked_model_on_acwr_rows")
                  .map(([name, v]) => (
                    <tr key={name}>
                      <td>{human(name)}</td>
                      <td className="tabular">{v?.n ?? "—"}</td>
                      <td className="tabular">{num(v?.auroc, 3)}</td>
                      <td className="tabular">{num(v?.brier, 3)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <p className="caption">
            ACWR &gt; 1.5 is exploratory. Available on {pct(m.baselines.acwr_coupled_1_5?.coverage, 1)} of these rows; complete observed
            workload windows are required. Latest readiness is a ranking score with no probability calibration.
          </p>
        </Panel>
      </div>
      <Panel title="Development model comparison" sub="Development teams and dates only · two purged rolling-origin folds · test outcomes excluded">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th>Feature set</th>
                <th>Mean AUROC</th>
                <th>Mean AP</th>
                <th>Mean Brier</th>
              </tr>
            </thead>
            <tbody>
              {data.development.comparisons.map((r) => (
                <tr key={r.model + r.features}>
                  <td>{r.model.toUpperCase()}</td>
                  <td>{r.features}</td>
                  <td className="tabular">{num(r.mean_auroc, 3)}</td>
                  <td className="tabular">{num(r.mean_ap, 3)}</td>
                  <td className="tabular">{num(r.mean_brier, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      {data.missingness_stress && (
        <Panel title="Missing-report stress test" sub="Locked model · fixed original outcomes · no retraining">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Cohort</th>
                  <th>Reports removed</th>
                  <th>Scored outcomes</th>
                  <th>AUROC</th>
                  <th>Abstention</th>
                </tr>
              </thead>
              <tbody>
                {data.missingness_stress.scenarios.map((r) => (
                  <tr key={r.cohort + r.removal_fraction}>
                    <td>{r.cohort}</td>
                    <td className="tabular">{pct(r.removal_fraction)}</td>
                    <td className="tabular">{r.n}</td>
                    <td className="tabular">{num(r.auroc, 3)}</td>
                    <td className="tabular">{pct(r.abstention_rate, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="caption">
            Seed 42. Random wellness reports removed before recomputing history; workload sessions unchanged. Increased missingness changes the
            scored population, so AUROC alone is not a robustness measure.
          </p>
        </Panel>
      )}
      {data.injury && <InjuryLab data={data} />}
      <Panel title="Research still pending" sub="These experiments are not represented as completed results">
        <ul className="pending-list">
          {data.pending.map((p) => (
            <li key={p}>
              <span className="chip">Pending</span>
              {p}
            </li>
          ))}
        </ul>
      </Panel>
      <Panel title="Limits of the evidence">
        <ul className="plain-list">
          {data.limitations.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </Panel>
    </>
  );
}

function InjuryLab({ data }: { data: Metrics }) {
  const inj = data.injury!;
  const names = Object.keys(inj.cohorts);
  const [c, setC] = useState(names[0]);
  const m: InjuryMetric = inj.cohorts[c] || inj.cohorts[names[0]];
  const sens = Object.entries(inj.assumption_sensitivity || {});
  return (
    <>
      <Panel
        id="ml-injury"
        title="Injury model (7-day new injury)"
        sub={`${inj.model_version} · logistic regression · "Elevated" from ${pct(inj.manifest.threshold_elevated, 1)}`}
        action={
          <select aria-label="Injury held-out cohort" value={c} onChange={(e) => setC(e.target.value)}>
            {names.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        }
      >
        <div className="stats four">
          <Stat label="AUROC" value={num(m.auroc, 3)} note={`95% range ${m.cluster_bootstrap.auroc_95_interval?.map((v) => num(v, 2)).join("–") ?? "—"} · 0.5 = coin flip`} />
          <Stat label="Average precision" value={num(m.average_precision, 3)} note={`A coin flip scores ≈ ${pct(m.prevalence, 1)} (how often injuries start)`} />
          <Stat label="Flagged Elevated" value={pct(m.elevated_share, 0)} note="Share of player-days at or above the Elevated level" />
          <Stat label="Days before an injury that were flagged" value={pct(m.elevated_sensitivity, 0)} note={`Counted per player-day in the 7 days before an onset · ${pct(m.elevated_precision, 1)} of flagged days were followed by an injury`} />
        </div>
        <div className="two-col">
          <div>
            <MetricChart m={m as unknown as Metric} kind="roc" />
            <p className="caption">ROC curve on {m.n.toLocaleString()} player-days ({m.events} injury onsets, {m.athletes} players).</p>
          </div>
          <div>
            <MetricChart m={m as unknown as Metric} kind="calibration" />
            <p className="caption">Calibration: do predicted percentages match how often injuries actually started? Slope {num(m.calibration_slope)} (1 = ideal).</p>
          </div>
        </div>
      </Panel>
      {sens.length > 0 && (
        <Panel title="Is the injury signal stable?" sub="Same model and protocol, retrained on alternative simulated seasons">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Simulated season</th>
                  {names.map((n) => (
                    <th key={n}>
                      AUROC<small className="th-help">{n}</small>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Default assumptions (this dataset)</td>
                  {names.map((n) => (
                    <td key={n} className="tabular">
                      {num(inj.cohorts[n].auroc, 3)}
                    </td>
                  ))}
                </tr>
                {sens.map(([run, v]) => (
                  <tr key={run}>
                    <td>{human(run.replace("season_2025_26_", "")).replace("null injury", "All assumed injury links switched off").replace("strong injury", "Assumed links made stronger").replace("seed", "Other random seed ")}</td>
                    {names.map((n) => (
                      <td key={n} className="tabular">
                        {num(v[n]?.auroc, 3)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="caption">
            With every assumed link switched off the model drops to about 0.5 (chance), and on other random seasons it ranges from chance to modest.
            In the demonstration data the injury score therefore reflects the simulator's assumptions and is not reliable. Use it only as a prompt
            for a conversation. With real club injury records it would need to be retrained and re-tested.
          </p>
        </Panel>
      )}
    </>
  );
}
