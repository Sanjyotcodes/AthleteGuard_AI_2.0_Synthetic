import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Eye } from "lucide-react";
import { Empty, ErrorBox, Panel } from "../components/ui";
import { InjuryCard, PredictionCard } from "../components/analysis/Analysis";
import { identityFor } from "../adapters/players";
import { api } from "../services/api";
import { human, num, short, statusNames } from "../lib/format";
import type { Squad } from "../types";

type Outcome = {
  outcome: boolean | null;
  observations: { date: string; readiness: number | null }[];
  anchor_threshold: number | null;
  lead_time_days: number | null;
  note: string;
  injury_outcome?: boolean | null;
  injury_onsets?: { date: string; body_area: string; severity: string }[];
};

export function ReplayView({
  squad,
  date,
  setDate,
  dates,
}: {
  squad: Squad;
  date: string;
  setDate: (d: string) => void;
  dates: string[];
}) {
  const [selected, setSelected] = useState("");
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const row = squad.rows.find((r) => r.athlete_id === selected) || squad.rows[0];
  const idx = dates.indexOf(date);
  useEffect(() => {
    setOutcome(null);
    setError("");
  }, [date, selected]);
  return (
    <>
      <div className="replay-toolbar">
        <div>
          <span className="eyebrow">Frozen model · historical replay</span>
          <h2>{date}</h2>
        </div>
        <div className="button-row">
          <button className="button ghost" disabled={idx <= 0} onClick={() => setDate(dates[idx - 1])}>
            <ChevronLeft size={17} aria-hidden="true" />
            Previous day
          </button>
          <button className="button ghost" disabled={idx < 0 || idx >= dates.length - 1} onClick={() => setDate(dates[idx + 1])}>
            Next day
            <ChevronRight size={17} aria-hidden="true" />
          </button>
        </div>
        <span className="chip">{human(squad.cohort)}</span>
      </div>
      <div className="two-col">
        <Panel title="Select a snapshot" sub="Only information available at the morning cutoff">
          <label>
            Athlete
            <select value={row?.athlete_id || ""} onChange={(e) => setSelected(e.target.value)}>
              {squad.rows.map((r) => (
                <option key={r.athlete_id} value={r.athlete_id}>
                  {identityFor(r.athlete_id).label} · #{identityFor(r.athlete_id).shirtNumber ?? short(r.athlete_id)} · {statusNames[r.status]}
                </option>
              ))}
            </select>
          </label>
          {row && (
            <>
              <dl className="facts">
                <div>
                  <dt>Snapshot</dt>
                  <dd className="mono">{row.snapshot_id}</dd>
                </div>
                <div>
                  <dt>Model version</dt>
                  <dd className="mono">{row.model_version || "Unavailable"}</dd>
                </div>
                <div>
                  <dt>Outcome horizons</dt>
                  <dd>Readiness: next 3 days · Injury: next 7 days</dd>
                </div>
              </dl>
              <div className="notice">
                <Eye size={19} aria-hidden="true" />
                <p>Future observations remain hidden until you explicitly reveal them. They never feed back into scoring.</p>
              </div>
              <button
                className="button primary"
                disabled={busy || !!outcome}
                onClick={async () => {
                  setBusy(true);
                  setError("");
                  try {
                    setOutcome(
                      await api(
                        `/replay/outcome?athlete_id=${encodeURIComponent(row.athlete_id)}&as_of=${date}&snapshot_id=${row.snapshot_id}`,
                      ),
                    );
                  } catch (e) {
                    setError((e as Error).message);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <Eye size={17} aria-hidden="true" />
                {busy ? "Loading observations…" : outcome ? "Outcome revealed" : "Reveal observed outcome"}
              </button>
            </>
          )}
        </Panel>
        {row ? (
          <div className="stack">
            <PredictionCard p={row} />
            <InjuryCard s={row.injury} />
          </div>
        ) : (
          <Empty title="No roster at this cutoff" />
        )}
      </div>
      {error && <ErrorBox error={error} />}
      {outcome && (
        <Panel
          title={outcome.outcome === null ? "Outcome unknown" : outcome.outcome ? "Observed decline" : "No observed decline"}
          sub="Recorded future observations · explicitly revealed"
        >
          <div className="outcome-days">
            {outcome.observations.map((x) => (
              <div key={x.date}>
                <span>{x.date}</span>
                <strong>{num(x.readiness, 1)}</strong>
                <small>{x.readiness == null ? "Not reported" : "Readiness / 10"}</small>
              </div>
            ))}
          </div>
          {outcome.injury_outcome !== undefined && (
            <div className="notice">
              <strong>
                Injury in the next 7 days:{" "}
                {outcome.injury_outcome === null ? "unknown (already unavailable, or beyond the data)" : outcome.injury_outcome ? "yes" : "no"}
              </strong>
              {!!outcome.injury_onsets?.length && (
                <p>{outcome.injury_onsets.map((o) => `${o.date}: ${human(o.body_area)} (${o.severity})`).join(" · ")}</p>
              )}
            </div>
          )}
          <p className="caption">
            Dip threshold (usual readiness minus one standard deviation): {num(outcome.anchor_threshold)}.{" "}
            {outcome.lead_time_days != null ? `First observed crossing: ${outcome.lead_time_days} day(s) after cutoff.` : ""}{" "}
            {outcome.note}
          </p>
        </Panel>
      )}
    </>
  );
}
