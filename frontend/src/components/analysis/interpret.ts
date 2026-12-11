// Deterministic plain-language helpers. They ONLY restate values returned by the API — no recalculation,
// no new thresholds, no clinical interpretation, no optimistic copy.
import { human, num, pct, statusNames } from "../../lib/format";
import type { Prediction } from "../../types";

export type SetKind = "unavailable" | "empty" | "decline" | "no_decline" | "both";
export function setKind(set: string[] | null): SetKind {
  if (set === null) return "unavailable";
  if (set.length === 0) return "empty";
  if (set.length >= 2) return "both";
  return set[0] === "decline" ? "decline" : "no_decline";
}
export const SET_TEXT: Record<SetKind, { title: string; body: string }> = {
  unavailable: {
    title: "No set available",
    body: "No classification set was produced for this cutoff (for example, the athlete was not scored).",
  },
  empty: {
    title: "Empty set",
    body: "Neither outcome met the conformal criterion. This is unusual and needs human review; it is not a 'safe' result.",
  },
  decline: {
    title: "Singleton: decline",
    body: "Only the 'decline' outcome is in the set at the nominal level.",
  },
  no_decline: {
    title: "Singleton: no decline",
    body: "Only the 'no decline' outcome is in the set at the nominal level. This does not mean the athlete is healthy or cleared.",
  },
  both: {
    title: "Both outcomes",
    body: "At the nominal level the predictor cannot exclude either outcome. That is uncertainty, not a signal in either direction.",
  },
};

export function describeProbability(p: Prediction): string {
  if (p.probability == null)
    return `No probability was returned for this cutoff${
      p.reasons.length ? ` (reported reason: ${p.reasons.map(human).join(", ")})` : ""
    }. The missing value is shown as a dash, never as zero.`;
  return `${pct(p.probability, 1)} is the ${human(p.probability_kind)} probability that at least one readiness report in the next 3 days falls at least one standard deviation below this athlete's fixed 28-day baseline. It is not an injury probability.`;
}

export function describeStatus(p: Prediction): string {
  const t = p.thresholds;
  return `"${statusNames[p.status]}" is assigned by the locked server policy${
    t ? ` (Watch threshold ${pct(t.watch, 1)}, Alert threshold ${pct(t.alert, 1)}; Alert also requires a calibrated score and a singleton decline set)` : ""
  }${p.reasons.length ? `. Reported reasons: ${p.reasons.map(human).join(", ")}` : ""}.`;
}

export function describeDrivers(p: Prediction): string | null {
  const e = p.explanation;
  if (!e || !e.features.length) return null;
  const up = [...e.features].filter((d) => d.contribution > 0).sort((a, b) => b.contribution - a.contribution)[0];
  const down = [...e.features].filter((d) => d.contribution < 0).sort((a, b) => a.contribution - b.contribution)[0];
  const parts = [];
  if (up) parts.push(`largest upward push: ${up.label} (+${num(up.contribution, 3)})`);
  if (down) parts.push(`largest downward push: ${down.label} (${num(down.contribution, 3)})`);
  return `Across all ${e.features.length} features, the ${parts.join("; ")} — in ${e.output_unit}. The base value ${num(
    e.base_value,
    3,
  )} plus every contribution equals the model output ${num(e.model_output, 3)}; calibration is applied afterwards, so these are not percentage-point changes.`;
}
