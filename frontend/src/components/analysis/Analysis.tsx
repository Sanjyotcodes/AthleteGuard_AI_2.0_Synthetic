import { useState } from "react";
import { BookOpen, Info, Shield, Target } from "lucide-react";
import { Badge, Empty, Panel } from "../ui";
import { human, injuryHelp, injuryNames, num, pct, statusHelp } from "../../lib/format";
import type { InjuryStatus } from "../../lib/format";
import type { InjuryScore, Prediction } from "../../types";
import { SET_TEXT, describeDrivers, describeProbability, describeStatus, setKind } from "./interpret";

/** Reading order used on the AI-analysis tab and Model lab. Anchor links only — no extra steps to reach data. */
export function ReadingGuide({ steps }: { steps: { id: string; label: string }[] }) {
  return (
    <nav className="reading-guide" aria-label="Suggested reading order">
      <span className="eyebrow">Reading order</span>
      <ol>
        {steps.map((s, i) => (
          <li key={s.id}>
            <a
              href={`#${s.id}`}
              onClick={(e) => {
                // Hash routing is in use, so scroll manually instead of changing location.hash.
                e.preventDefault();
                const el = document.getElementById(s.id);
                el?.scrollIntoView({ block: "start" });
                el?.focus({ preventScroll: true });
              }}
            >
              <span className="step-num">{i + 1}</span>
              {s.label}
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function EndpointCard({ id, step }: { id?: string; step?: number }) {
  return (
    <Panel id={id} step={step} title="What is being estimated?" sub="One endpoint: 3-day readiness decline" className="endpoint-card">
      <div className="endpoint-timeline" aria-hidden="true">
        <span className="tl-base">t−28 … t−1<br />fixed personal baseline</span>
        <span className="tl-cut">t<br />morning cutoff</span>
        <span className="tl-hz">t+1 · t+2 · t+3<br />observed readiness</span>
      </div>
      <p>
        <strong>Event:</strong> at least one <em>self-reported</em> readiness report in the next three days
        falls at least one standard deviation below the athlete’s fixed 28-day personal baseline.
      </p>
      <p className="caption">
        Readiness is a self-reported proxy, not a physiological or medical measurement. This is not an injury
        probability, a diagnosis, or a clearance decision.
      </p>
    </Panel>
  );
}

export function ConformalSetDisplay({ p }: { p: Prediction }) {
  const kind = setKind(p.conformal_set);
  const t = SET_TEXT[kind];
  return (
    <div className="set-card">
      <div className="set-label">
        <Shield size={18} aria-hidden="true" />
        <strong>Conformal outcome set</strong>
        <span>{pct(p.nominal_coverage)} nominal</span>
      </div>
      <div className="set-options">
        {p.conformal_set === null ? (
          <span className="set-chip off">Unavailable</span>
        ) : p.conformal_set.length === 0 ? (
          <span className="set-chip off">Empty set · review required</span>
        ) : (
          (["no_decline", "decline"] as const).map((x) => (
            <span key={x} className={`set-chip ${p.conformal_set!.includes(x) ? "on" : "off"}`}>
              {p.conformal_set!.includes(x) ? "✓ " : "✕ "}
              {x === "decline" ? "Decline" : "No decline"}
              <span className="sr-only">{p.conformal_set!.includes(x) ? " (in set)" : " (not in set)"}</span>
            </span>
          ))
        )}
      </div>
      <p className="set-plain">
        <strong>{t.title}.</strong> {t.body}
      </p>
      <p>
        A classification set, not a personal confidence interval. Both outcomes means uncertainty.
        {p.nominal_coverage != null &&
          ` ${pct(p.nominal_coverage)} is the design target across a cohort; measured cohort coverage is in Model lab.`}
      </p>
    </div>
  );
}

export function PredictionCard({
  p,
  title = "Readiness decline · next 3 days",
  id,
  step,
  plain = false,
}: {
  p: Prediction;
  title?: string;
  id?: string;
  step?: number;
  /** Show the plain-language summary block (AI analysis tab). */
  plain?: boolean;
}) {
  return (
    <Panel
      id={id}
      step={step}
      title={title}
      sub={p.mode === "sandbox" ? "Isolated sandbox inference" : "Historical morning cutoff"}
      className="prediction-panel"
    >
      <div className="prediction-head">
        <div>
          <span className="probability">{pct(p.probability, 1)}</span>
          <p>{human(p.probability_kind)} probability</p>
          <small className="number-help">
            {p.probability == null
              ? "No score: " + (p.reasons.map(human).join(", ") || "unavailable")
              : `Estimated chance that this player's readiness drops below their usual range at least once in the next 3 days (about ${Math.round(
                  p.probability * 100,
                )} in 100 similar situations).`}
          </small>
        </div>
        <div className="badge-stack">
          <Badge status={p.status} />
          <small className="number-help">{statusHelp[p.status]}</small>
        </div>
      </div>
      {plain && (
        <div className="plain-block">
          <p>{describeProbability(p)}</p>
          <p>{describeStatus(p)}</p>
          <p className="caption">
            Cutoff {p.as_of.slice(0, 10)} · mode {human(p.mode)} · model {p.model_version ?? "unavailable"}
          </p>
        </div>
      )}
      <ConformalSetDisplay p={p} />
      {p.reasons.length > 0 && (
        <div className="reason-list">
          {p.reasons.map((r) => (
            <span key={r}>
              <Info size={14} aria-hidden="true" />
              {human(r)}
            </span>
          ))}
        </div>
      )}
      <div className="quality-grid">
        <div>
          <strong>{p.quality.baseline_observations}/28</strong>
          <span>Baseline reports</span>
        </div>
        <div>
          <strong>{pct(p.quality.wellness_adherence_7d)}</strong>
          <span>7-day reporting</span>
        </div>
        <div>
          <strong>{num(p.quality.last_report_age_days, 0)} d</strong>
          <span>Report age</span>
        </div>
      </div>
    </Panel>
  );
}

export function Explanation({
  p,
  id,
  step,
  title = "What influenced the model?",
  sub,
}: {
  p: Prediction;
  id?: string;
  step?: number;
  title?: string;
  sub?: string;
}) {
  const [all, setAll] = useState(false);
  const exp = p.explanation;
  if (!exp)
    return (
      <Panel id={id} step={step} title="Why this prediction?">
        <Empty title="Explanation unavailable">
          {p.probability == null
            ? "A valid score is required before explaining the model."
            : "No valid SHAP explanation could be generated."}
        </Empty>
      </Panel>
    );
  const drivers = all ? exp.features : exp.features.slice(0, 10);
  const max = Math.max(...drivers.map((d) => Math.abs(d.contribution)), 0.001);
  const summary = describeDrivers(p);
  return (
    <Panel
      id={id}
      step={step}
      title={title}
      sub={sub ?? `Actual SHAP contributions · ${exp.output_unit}`}
      action={<span className="chip">Base model</span>}
    >
      {summary && (
        <p className="plain-block single">
          <BookOpen size={16} aria-hidden="true" /> {summary}
        </p>
      )}
      <div className="shap-legend">
        <span>
          <i className="swatch negative" aria-hidden="true" />◀ Lower model output
        </span>
        <span className="zero-label">0 = no contribution</span>
        <span>
          Higher model output ▶<i className="swatch positive" aria-hidden="true" />
        </span>
      </div>
      <div className="shap-list">
        {drivers.map((d) => (
          <div className="shap-row" key={d.feature}>
            <div className="shap-label">
              <strong>{d.label}</strong>
              <small>
                Value {num(d.value)}
                {d.baseline != null ? ` · baseline ${num(d.baseline)}` : ""} · {human(d.category)}
              </small>
            </div>
            <div className="shap-track" aria-hidden="true">
              <span className="zero" />
              <i
                className={d.contribution >= 0 ? "positive" : "negative"}
                style={{
                  width: `${(Math.abs(d.contribution) / max) * 48}%`,
                  left: d.contribution >= 0 ? "50%" : `${50 - (Math.abs(d.contribution) / max) * 48}%`,
                }}
              />
            </div>
            <span className="shap-value">
              {d.contribution > 0 ? "+" : ""}
              {num(d.contribution, 3)}
            </span>
          </div>
        ))}
      </div>
      <div className="shap-equation">
        Base {num(exp.base_value, 3)} + all feature contributions = model output {num(exp.model_output, 3)} log-odds
      </div>
      <p className="caption">
        {exp.note} {all ? `All ${exp.features.length} shown` : "Top 10 shown"}; the reconstruction uses every feature.
      </p>
      {exp.features.length > 10 && (
        <button className="button ghost small" onClick={() => setAll((v) => !v)} aria-expanded={all}>
          {all ? "Show top 10 only" : `Show all ${exp.features.length} contributions`}
        </button>
      )}
    </Panel>
  );
}

export function InterpretationPanel({
  p,
  secondaryReason,
  id,
  step,
}: {
  p: Prediction;
  secondaryReason: string;
  id?: string;
  step?: number;
}) {
  return (
    <Panel id={id} step={step} title="Interpretation & limits" sub="Readiness endpoint only">
      <div className="method-note">
        <Target size={25} aria-hidden="true" />
        <h3>Future observed readiness</h3>
        <p>
          At least one readiness report in the next three days falls one standard deviation below this athlete’s
          fixed 28-day baseline.
        </p>
        <p>
          Review reporting gaps, the observed history and model uncertainty together. Model drivers are
          associations, not instructions to change training.
        </p>
      </div>
      <div className="notice">
        <strong>Injury-onset score</strong>
        <p>{secondaryReason}</p>
      </div>
      <p className="caption">
        Alert threshold {pct(p.thresholds?.alert)} · Watch threshold {pct(p.thresholds?.watch)}. Alert also requires a
        calibrated score and a singleton decline set.
      </p>
    </Panel>
  );
}

/** Experimental 7-day injury-onset score with plain-language captions and its exact model breakdown. */
export function InjuryCard({ s, id, step, explain = false }: { s?: InjuryScore; id?: string; step?: number; explain?: boolean }) {
  if (!s) return null;
  const st = s.status as InjuryStatus;
  return (
    <>
      <Panel id={id} step={step} title="New injury · next 7 days" sub="Experimental score · separate from readiness" className="prediction-panel">
        <div className="prediction-head">
          <div>
            <span className="probability">{pct(s.probability, 1)}</span>
            <p>{human(s.probability_kind)} probability</p>
            <small className="number-help">
              {s.probability == null
                ? "No score: " + (s.reasons.map(human).join(", ") || "unavailable")
                : `Estimated chance that a new injury starts within the next 7 days. Squad typical is about ${pct(s.typical_probability, 1)}.`}
            </small>
          </div>
          <div className="badge-stack">
            <span className={`injury-chip ${st.toLowerCase()}`}>{injuryNames[st]}</span>
            <small className="number-help">{injuryHelp[st]}</small>
          </div>
        </div>
        {s.threshold_elevated != null && (
          <p className="caption">
            "Elevated" starts at {pct(s.threshold_elevated, 1)}: the top 10% of scores in the model's development period. In testing this
            score was unreliable (see Model lab → Injury model): use it only as a prompt for a conversation.
          </p>
        )}
        {!!s.capped_features?.length && (
          <div className="notice amber">
            <p>Outside the range seen in training, capped at its limits: {s.capped_features.map(human).join(", ")}.</p>
          </div>
        )}
        <ul className="plain-list">
          {s.limitations.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </Panel>
      {explain && s.explanation && (
        <Explanation
          p={{ ...(s as unknown as Prediction), explanation: s.explanation }}
          title="What influenced the injury score?"
          sub={`Exact logistic-regression breakdown · ${s.explanation.output_unit}`}
        />
      )}
    </>
  );
}
