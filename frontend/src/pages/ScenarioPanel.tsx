import { useEffect, useState } from "react";
import { FlaskConical, RotateCcw } from "lucide-react";
import { ErrorBox, Panel } from "../components/ui";
import { InjuryCard, PredictionCard } from "../components/analysis/Analysis";
import { identityFor } from "../adapters/players";
import { api } from "../services/api";
import { human, num } from "../lib/format";
import type { InjuryScore, Prediction } from "../types";

type ScenarioResult = {
  changes: string[];
  before: Prediction;
  after: Prediction;
  injury_before: InjuryScore;
  injury_after: InjuryScore;
  feature_changes: { feature: string; before: number | null; after: number | null }[];
  evidence_category: string;
  note: string;
};
interface Knobs {
  sleep_hours_change: number;
  sleep_nights: number;
  training_load_multiplier: number;
  extra_match_minutes: number;
  extra_match_days_ago: number;
  rest_days: number;
  drop_reports_days: number;
}
const NEUTRAL: Knobs = { sleep_hours_change: 0, sleep_nights: 3, training_load_multiplier: 1, extra_match_minutes: 0, extra_match_days_ago: 2, rest_days: 0, drop_reports_days: 0 };
const PRESETS: { label: string; values: Partial<Knobs> }[] = [
  { label: "Extra 90-minute match 2 days ago", values: { extra_match_minutes: 90, extra_match_days_ago: 2 } },
  { label: "Poor sleep: −2 h for 4 nights", values: { sleep_hours_change: -2, sleep_nights: 4 } },
  { label: "Lighter week: load ×0.6", values: { training_load_multiplier: 0.6 } },
  { label: "Missed wellness reports: 4 days", values: { drop_reports_days: 4 } },
];

function Knob({ label, help, k, min, max, step, v, set, unit = "" }: { label: string; help: string; k: keyof Knobs; min: number; max: number; step: number; v: Knobs; set: (k: Knobs) => void; unit?: string }) {
  return (
    <label className="knob">
      <span>
        {label}
        <b className="tabular">
          {v[k]}
          {unit}
        </b>
      </span>
      <input type="range" aria-label={label} min={min} max={max} step={step} value={v[k]} onChange={(e) => set({ ...v, [k]: Number(e.target.value) })} />
      <small>{help}</small>
    </label>
  );
}

/** Training / match / sleep what-if: edits an in-memory copy of past records, recomputes features and re-scores. */
export function ScenarioPanel({ athlete, date }: { athlete: string; date: string }) {
  const [knobs, setKnobs] = useState<Knobs>(NEUTRAL);
  const [result, setResult] = useState<ScenarioResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    setResult(null);
    setError("");
  }, [athlete, date]);
  const run = async (k: Knobs) => {
    setBusy(true);
    setError("");
    try {
      setResult(await api<ScenarioResult>("/scenario", { method: "POST", body: JSON.stringify({ athlete_id: athlete, as_of: date, ...k }) }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Panel
        title="2 · Try a training, match or sleep change"
        sub={`For ${identityFor(athlete).label}, before the ${date} cutoff. Edits a temporary copy of past records, recomputes every input and re-scores. Nothing is saved.`}
      >
        <div className="button-row">
          {PRESETS.map((p) => (
            <button
              key={p.label}
              className="button ghost small"
              onClick={() => {
                const k = { ...NEUTRAL, ...p.values };
                setKnobs(k);
                run(k);
              }}
            >
              {p.label}
            </button>
          ))}
        </div>
        <div className="knobs">
          <Knob label="Sleep change" unit=" h" help="Added to each reported night" k="sleep_hours_change" min={-4} max={4} step={0.5} v={knobs} set={setKnobs} />
          <Knob label="…for the last nights" help="How many nights to change" k="sleep_nights" min={1} max={7} step={1} v={knobs} set={setKnobs} />
          <Knob label="Training load ×" help="Multiplies the last 7 days of logged load" k="training_load_multiplier" min={0} max={2} step={0.1} v={knobs} set={setKnobs} />
          <Knob label="Extra match minutes" help="Adds one match (effort 7/10 assumed)" k="extra_match_minutes" min={0} max={120} step={15} v={knobs} set={setKnobs} />
          <Knob label="…played days ago" help="When that extra match happened" k="extra_match_days_ago" min={1} max={6} step={1} v={knobs} set={setKnobs} />
          <Knob label="Rest days" help="Removes sessions in the last N days" k="rest_days" min={0} max={7} step={1} v={knobs} set={setKnobs} />
          <Knob label="Missed reports" help="Removes wellness reports in the last N days" k="drop_reports_days" min={0} max={7} step={1} v={knobs} set={setKnobs} />
        </div>
        <div className="button-row">
          <button className="button primary" disabled={busy} onClick={() => run(knobs)}>
            <FlaskConical size={16} aria-hidden="true" /> {busy ? "Recomputing…" : "Run what-if"}
          </button>
          <button
            className="button ghost"
            onClick={() => {
              setKnobs(NEUTRAL);
              setResult(null);
            }}
          >
            <RotateCcw size={16} aria-hidden="true" /> Reset
          </button>
        </div>
        {error && <ErrorBox error={error} />}
      </Panel>
      {result && (
        <div className="scenario-result" aria-live="polite">
          <div className="notice" role="status">
            <strong>What changed</strong>
            <ul className="plain-list">
              {result.changes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <p>{result.note}</p>
          </div>
          <div className="two-col">
            <PredictionCard p={result.before} title="Readiness · before" />
            <PredictionCard p={result.after} title="Readiness · after" />
          </div>
          <div className="two-col">
            <InjuryCard s={result.injury_before} />
            <InjuryCard s={result.injury_after} />
          </div>
          <Panel title="Recomputed model inputs" sub="Every input that changed because of the edit">
            {result.feature_changes.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Input</th>
                      <th>Before</th>
                      <th>After</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.feature_changes.map((f) => (
                      <tr key={f.feature}>
                        <td>{human(f.feature)}</td>
                        <td className="tabular">{num(f.before, 2)}</td>
                        <td className="tabular">{num(f.after, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="caption">No model input changed.</p>
            )}
            <p className="caption">Evidence chain: {result.evidence_category}.</p>
          </Panel>
        </div>
      )}
    </>
  );
}
