import { useState, type ReactNode } from "react";
import { ClipboardCheck, Gauge, SlidersHorizontal } from "lucide-react";
import { CopyId, Empty, ErrorBox, Loading, Panel, useResource } from "../components/ui";
import { LoadChart, ProbabilityHistoryChart, ReadinessChart } from "../components/charts";
import { EndpointCard, Explanation, InjuryCard, InterpretationPanel, PredictionCard, ReadingGuide } from "../components/analysis/Analysis";
import { SET_TEXT, setKind } from "../components/analysis/interpret";
import { PlayerAvatar } from "../components/player/PlayerAvatar";
import { identityFor } from "../adapters/players";
import { human, num, pct } from "../lib/format";
import { AvailabilityChip } from "./SquadOverview";
import type { Profile } from "../types";

const STEPS = [
  { id: "an-what", label: "What is estimated?" },
  { id: "an-output", label: "What did the model output?" },
  { id: "an-why", label: "Why?" },
  { id: "an-injury", label: "Injury score" },
  { id: "an-reliability", label: "How reliable is the evidence?" },
  { id: "an-details", label: "Full details & limits" },
];

function Fact({ label, value, help }: { label: string; value: ReactNode; help: string }) {
  return (
    <div className="fact">
      <span>{label}</span>
      <strong className="tabular">{value}</strong>
      <small>{help}</small>
    </div>
  );
}

export function AthleteView({ id, date, onSandbox, onModelLab }: { id: string; date: string; onSandbox: () => void; onModelLab: () => void }) {
  const { data: p, error, loading, reload } = useResource<Profile>(`/athletes/${encodeURIComponent(id)}?as_of=${date}`);
  const [tab, setTab] = useState("history");
  if (error) return <ErrorBox error={error} retry={reload} />;
  if (loading || !p) return <Loading />;
  const who = identityFor(id);
  const pr = p.prediction;
  const last = [...p.history].reverse().find((h) => h.readiness != null);
  const load7 = p.history.slice(-7).reduce((a, h) => a + (h.load ?? 0), 0);
  const ml = p.match_load || {};
  return (
    <>
      <div className="athlete-header">
        <PlayerAvatar athleteId={id} size={56} />
        <div>
          <span className="eyebrow">
            {p.profile ? `${p.profile.team_name} · #${p.profile.shirt_number} · ${p.profile.position}${p.profile.sub_position ? ` (${p.profile.sub_position})` : ""}` : `Athlete ${id}`}
          </span>
          <h2>{who.label}</h2>
          <CopyId id={id} />
        </div>
        <button className="button primary" onClick={onSandbox}>
          <SlidersHorizontal size={16} aria-hidden="true" />
          Try a what-if
        </button>
      </div>
      <div className="fact-row">
        <Fact label="Availability" value={<AvailabilityChip value={p.availability} />} help="Status recorded yesterday" />
        <Fact label="Latest readiness" value={`${num(last?.readiness, 0)} / 10`} help={last ? `Self-reported on ${last.report_date}` : "No recent report"} />
        <Fact label="Usual readiness" value={`${num(p.baseline, 1)} / 10`} help="Personal average of the last 28 days" />
        <Fact label="Training load, 7 days" value={num(load7, 0)} help="Sum of effort × minutes (AU); missing days not counted" />
        <Fact label="Match minutes, 28 days" value={num(ml.minutes_last_28d, 0)} help={`${num(ml.matches_last_14d, 0)} matches in the last 14 days`} />
        <Fact label="Age" value={num(p.profile?.age, 1)} help={p.profile?.preferred_foot ? `${p.profile.preferred_foot}-footed` : ""} />
      </div>
      <div className="tabs" role="group" aria-label="Athlete views">
        <button aria-pressed={tab === "history"} className={tab === "history" ? "active" : ""} onClick={() => setTab("history")}>
          Athlete history
        </button>
        <button aria-pressed={tab === "analysis"} className={tab === "analysis" ? "active" : ""} onClick={() => setTab("analysis")}>
          AI analysis
        </button>
      </div>
      {tab === "analysis" ? (
        <>
          <ReadingGuide steps={STEPS} />
          <div className="two-col">
            <EndpointCard id="an-what" step={1} />
            <PredictionCard p={pr} id="an-output" step={2} plain />
          </div>
          <Explanation p={pr} id="an-why" step={3} />
          <InjuryCard s={p.injury_prediction} id="an-injury" step={4} explain />
          <div className="two-col">
            <Panel id="an-reliability" step={5} title="How reliable is this evidence?" sub="Data quality, uncertainty and cohort evidence">
              <ul className="evidence-list">
                <li>
                  <ClipboardCheck size={18} aria-hidden="true" />
                  <div>
                    <strong>Data behind this score</strong>
                    <p>
                      {pr.quality.baseline_observations} of the last 28 days reported · 7-day reporting {pct(pr.quality.wellness_adherence_7d)} · latest
                      report {num(pr.quality.last_report_age_days, 0)} day(s) old. A score needs 14 reports in 28 days, at least 5 in 7 days and a
                      report within 2 days. Reporting completeness is not the same as statistical confidence.
                    </p>
                  </div>
                </li>
                <li>
                  <Gauge size={18} aria-hidden="true" />
                  <div>
                    <strong>Uncertainty for this cutoff — {SET_TEXT[setKind(pr.conformal_set)].title}</strong>
                    <p>{SET_TEXT[setKind(pr.conformal_set)].body}</p>
                  </div>
                </li>
              </ul>
              <p className="caption">
                No per-player confidence percentage is computed. Team-level accuracy, calibration and coverage, including targets that were not
                met, are in Model lab.
              </p>
              <button className="button ghost small" onClick={onModelLab}>
                Open measured cohort evidence
              </button>
            </Panel>
            <InterpretationPanel p={pr} secondaryReason={p.secondary_endpoint.reason} id="an-details" step={6} />
          </div>
        </>
      ) : (
        <>
          <div className="two-col">
            <Panel title="Personal readiness history" sub="Self-reported readiness, 1–10 · dashed line: personal 28-day average">
              <ReadinessChart data={p.history} baseline={p.baseline} />
              <p className="caption">Gaps are days without a report. Higher is better.</p>
            </Panel>
            <div className="stack">
              <PredictionCard p={pr} />
              <InjuryCard s={p.injury_prediction} />
            </div>
          </div>
          <div className="two-col">
            <Panel title="Recorded training load" sub="Effort (RPE 0–10) × minutes per day, in arbitrary units (AU) · missing days stay missing">
              <LoadChart data={p.history} />
            </Panel>
            <Panel title="Score history" sub="Past cutoffs only · gaps are days without a score">
              <ProbabilityHistoryChart data={p.risk_history} />
              <p className="caption">Line: chance of a readiness dip in the following 3 days, as estimated each morning.</p>
            </Panel>
          </div>
          <div className="two-col">
            <Panel title="Injury and illness history" sub="Known before this cutoff · ongoing episodes hide their future return date">
              {p.injury_events?.length || p.illness_events?.length ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Started</th>
                        <th>What</th>
                        <th>
                          Days out<small className="th-help">Until return</small>
                        </th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(p.injury_events || []).map((e, i) => (
                        <tr key={`i${i}`}>
                          <td className="tabular">{e.onset}</td>
                          <td>
                            {human(e.body_area)} injury · {e.severity}
                          </td>
                          <td className="tabular">{num(e.days_missed, 0)}</td>
                          <td>{e.status}</td>
                        </tr>
                      ))}
                      {(p.illness_events || []).map((e, i) => (
                        <tr key={`l${i}`}>
                          <td className="tabular">{e.onset}</td>
                          <td>Illness · {e.symptoms}</td>
                          <td className="tabular">{num(e.days_ill, 0)}</td>
                          <td>{e.days_ill == null ? "ongoing" : "completed"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty title="No injuries or illness recorded before this date" />
              )}
            </Panel>
            <Panel title="Recent matches" sub="Most recent first · minutes played and role">
              {p.appearances?.length ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Role</th>
                        <th>Minutes</th>
                        <th>Goals / assists</th>
                      </tr>
                    </thead>
                    <tbody>
                      {p.appearances.map((a) => (
                        <tr key={a.date}>
                          <td className="tabular">{a.date}</td>
                          <td>{human(a.role)}</td>
                          <td className="tabular">{a.minutes}</td>
                          <td className="tabular">
                            {a.goals} / {a.assists}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty title="No matches yet">Pre-season or not selected.</Empty>
              )}
            </Panel>
          </div>
          {p.injury_reports.length > 0 && (
            <Panel title="Self-reported complaints" sub="The player's own reports of pain or discomfort; not medical diagnoses">
              <div className="report-list">
                {p.injury_reports
                  .slice(-12)
                  .reverse()
                  .map((r, i) => (
                    <div key={`${r.report_date}-${i}`}>
                      <span>{r.report_date}</span>
                      <code>{human(r.report)}</code>
                    </div>
                  ))}
              </div>
            </Panel>
          )}
        </>
      )}
    </>
  );
}
