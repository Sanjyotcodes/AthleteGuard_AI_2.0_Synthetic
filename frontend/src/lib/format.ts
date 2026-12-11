import type { Status } from "../types";

export const statusNames: Record<Status, string> = {
  ALERT: "Alert",
  WATCH: "Watch",
  ROUTINE: "Routine monitoring",
  INSUFFICIENT_DATA: "Insufficient data",
  MODEL_UNAVAILABLE: "Model unavailable",
};
/** Null stays a dash — never coerced to zero. */
export const pct = (n: number | null | undefined, digits = 0) =>
  n == null ? "—" : `${(n * 100).toFixed(digits)}%`;
export const num = (n: number | null | undefined, digits = 2) =>
  n == null ? "—" : n.toFixed(digits);
export const short = (id: string) => (id.startsWith("AG-") ? id.split("-").pop() || id : id.split("-").slice(1, 2)[0]);
export const human = (s: string) => s.replaceAll("_", " ");
export const labelDate = (s: string) => s.slice(5);

/** One-line plain-language meaning of each readiness status, shown under status badges and counts. */
export const statusHelp: Record<Status, string> = {
  ALERT: "Highest priority: high and confident chance of a readiness dip",
  WATCH: "Worth a check-in: raised or uncertain chance of a dip",
  ROUTINE: "No raised signal today (not a medical clearance)",
  INSUFFICIENT_DATA: "Not enough recent wellness reports to score",
  MODEL_UNAVAILABLE: "The model could not run for this player",
};
export type InjuryStatus = "ELEVATED" | "TYPICAL" | "NOT_SCORED" | "MODEL_UNAVAILABLE";
export const injuryNames: Record<InjuryStatus, string> = {
  ELEVATED: "Elevated",
  TYPICAL: "Typical",
  NOT_SCORED: "Not scored",
  MODEL_UNAVAILABLE: "Model unavailable",
};
export const injuryHelp: Record<InjuryStatus, string> = {
  ELEVATED: "Score in the top 10% of the model's development period; a prompt to talk, not a prediction of injury",
  TYPICAL: "Score below that level (does not mean the athlete is safe)",
  NOT_SCORED: "Not scored: currently unavailable or too little history",
  MODEL_UNAVAILABLE: "The injury model could not run",
};
export const availabilityNames: Record<string, string> = { available: "Available", injured: "Injured", ill: "Ill", unknown: "Unknown" };
