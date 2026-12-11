import React, { useEffect, useRef, useState } from "react";
import { FlaskConical, SlidersHorizontal } from "lucide-react";
import { ErrorBox, Panel } from "../components/ui";
import { Explanation, InjuryCard, PredictionCard } from "../components/analysis/Analysis";
import { ScenarioPanel } from "./ScenarioPanel";
import { identityFor } from "../adapters/players";
import { api } from "../services/api";
import { human, short, statusNames } from "../lib/format";
import type { InjuryScore, Prediction } from "../types";

type SandboxResult = { before: Prediction; after: Prediction; injury_before?: InjuryScore; injury_after?: InjuryScore; persisted: boolean; note: string };

export function CheckinView({ rows, date, selected }: { rows: Prediction[]; date: string; selected: string }) {
  const [athlete, setAthlete] = useState(
    rows.some((r) => r.athlete_id === selected) ? selected : rows[0]?.athlete_id || "",
  );
  const [readiness, setReadiness] = useState("");
  const [fatigue, setFatigue] = useState("");
  const [sleep, setSleep] = useState("");
  const [hours, setHours] = useState("");
  const [result, setResult] = useState<SandboxResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [persist, setPersist] = useState(false);
  const requestVersion = useRef(0);
  useEffect(() => {
    requestVersion.current++;
    setResult(null);
    setError("");
    setBusy(false);
  }, [date, athlete]);
  useEffect(() => {
    setAthlete((current) => (rows.some((r) => r.athlete_id === current) ? current : rows[0]?.athlete_id || ""));
  }, [rows]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const version = ++requestVersion.current;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const body = {
        mode: "sandbox",
        athlete_id: athlete,
        context_as_of: date,
        readiness: Number(readiness),
        fatigue: fatigue ? Number(fatigue) : null,
        sleep_quality: sleep ? Number(sleep) : null,
        sleep_duration_hours: hours ? Number(hours) : null,
      };
      const r = await api<SandboxResult>(persist ? "/check-ins" : "/simulate", {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (version === requestVersion.current) setResult(r);
    } catch (e) {
      if (version === requestVersion.current) setError((e as Error).message);
    } finally {
      if (version === requestVersion.current) setBusy(false);
    }
  };
  return (
    <>
      <div className="sandbox-banner">
        <FlaskConical size={22} aria-hidden="true" />
        <div>
          <strong>Isolated sandbox</strong>
          <p>Works on a copy of the player's past records. Nothing you enter here changes the stored history or the model.</p>
        </div>
      </div>
      <div className="two-col">
        <Panel title="1 · Try a wellness check-in" sub={`Enter the answers a player might give on ${date}; the scores are recomputed with the same models`}>
          <form onSubmit={submit} className="checkin-form">
            <label>
              Athlete
              <select value={athlete} onChange={(e) => setAthlete(e.target.value)} required>
                <option value="" disabled>
                  Select an athlete
                </option>
                {rows.map((r) => (
                  <option key={r.athlete_id} value={r.athlete_id}>
                    {identityFor(r.athlete_id).label} · #{identityFor(r.athlete_id).shirtNumber ?? short(r.athlete_id)} · {statusNames[r.status]}
                  </option>
                ))}
              </select>
            </label>
            <div className="form-grid">
              <label>
                Readiness to train <small>1 = not ready · 10 = most ready</small>
                <input type="number" min="1" max="10" step="0.1" required value={readiness} onChange={(e) => setReadiness(e.target.value)} placeholder="1–10" />
              </label>
              <label>
                Freshness / source fatigue <small>1 = very tired · 5 = very fresh</small>
                <input type="number" min="1" max="5" step="0.1" value={fatigue} onChange={(e) => setFatigue(e.target.value)} placeholder="Optional · 1–5" />
              </label>
              <label>
                Sleep quality <small>1 = insomnia · 5 = excellent</small>
                <input type="number" min="1" max="5" step="0.1" value={sleep} onChange={(e) => setSleep(e.target.value)} placeholder="Optional · 1–5" />
              </label>
              <label>
                Sleep duration <small>Hours · 0–24</small>
                <input type="number" min="0" max="24" step="0.5" value={hours} onChange={(e) => setHours(e.target.value)} placeholder="Optional hours" />
              </label>
            </div>
            <label className="checkbox">
              <input type="checkbox" checked={persist} onChange={(e) => setPersist(e.target.checked)} />
              <span>Save a current sandbox check-in</span>
            </label>
            <p className="caption">
              {persist
                ? "Recorded with the actual submission time. A copy of historical context shifts to today; inference uses the next-morning cutoff."
                : "Ephemeral what-if: replace the previous-day report in a copy and recompute the same model. Unspecified optional fields remain as recorded."}
            </p>
            <div className="button-row">
              <button className="button primary" disabled={busy || !athlete} type="submit">
                <FlaskConical size={17} aria-hidden="true" />
                {busy ? "Computing…" : persist ? "Save & score check-in" : "Run what-if"}
              </button>
              <button
                className="button ghost"
                type="button"
                onClick={() => {
                  requestVersion.current++;
                  setBusy(false);
                  setReadiness("");
                  setFatigue("");
                  setSleep("");
                  setHours("");
                  setResult(null);
                  setError("");
                }}
              >
                Clear inputs
              </button>
            </div>
          </form>
        </Panel>
        <Panel title="How to read the result" sub="A sensitivity example, not an intervention forecast">
          <div className="method-note">
            <SlidersHorizontal size={28} aria-hidden="true" />
            <h3>Same model. Different inputs.</h3>
            <p>The server rebuilds personal features and reporting quality, then uses the locked model, calibrator and conformal predictor.</p>
            <p>If history is insufficient, no probability is returned. Inputs outside the development ranges are flagged.</p>
            <p>Both scores are shown: the 3-day readiness dip and the experimental 7-day injury score. They are separate models.</p>
          </div>
        </Panel>
      </div>
      {error && <ErrorBox error={error} />}
      {result && (
        <>
          <div className="notice" role="status">
            <strong>{result.persisted ? "Sandbox check-in saved" : "What-if complete"}</strong>
            <p>{result.note}</p>
            {!!result.after.out_of_distribution_features?.length && (
              <p>Outside training ranges: {result.after.out_of_distribution_features.map(human).join(", ")}</p>
            )}
          </div>
          <div className="two-col">
            <PredictionCard p={result.before} title="Before: recorded history" />
            <PredictionCard p={result.after} title="After: with this check-in" />
          </div>
          {result.injury_before && result.injury_after && (
            <div className="two-col">
              <InjuryCard s={result.injury_before} />
              <InjuryCard s={result.injury_after} />
            </div>
          )}
          <Explanation p={result.after} />
        </>
      )}
      {athlete && <ScenarioPanel athlete={athlete} date={date} />}
    </>
  );
}
