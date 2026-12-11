import type { FormationId, Slot } from "./types.ts";

// Slot IDs are shared across formations where the planned position is the same (GK, RB, RCB…).
// A formation change keeps an assignment only when the identical slot ID exists in the new shape;
// everything else is handed back to staff to resolve. No suitability is inferred.
export const FORMATIONS: Record<FormationId, Slot[]> = {
  "4-3-3": [
    { id: "GK", label: "GK", role: "GK", x: 0.5, y: 0.06 },
    { id: "RB", label: "RB", role: "FB", x: 0.86, y: 0.25 },
    { id: "RCB", label: "RCB", role: "CB", x: 0.62, y: 0.19 },
    { id: "LCB", label: "LCB", role: "CB", x: 0.38, y: 0.19 },
    { id: "LB", label: "LB", role: "FB", x: 0.14, y: 0.25 },
    { id: "RCM", label: "RCM", role: "CM", x: 0.7, y: 0.45 },
    { id: "CM", label: "CM", role: "CM", x: 0.5, y: 0.38 },
    { id: "LCM", label: "LCM", role: "CM", x: 0.3, y: 0.45 },
    { id: "RW", label: "RW", role: "W", x: 0.84, y: 0.68 },
    { id: "ST", label: "ST", role: "ST", x: 0.5, y: 0.76 },
    { id: "LW", label: "LW", role: "W", x: 0.16, y: 0.68 },
  ],
  "4-2-3-1": [
    { id: "GK", label: "GK", role: "GK", x: 0.5, y: 0.06 },
    { id: "RB", label: "RB", role: "FB", x: 0.86, y: 0.25 },
    { id: "RCB", label: "RCB", role: "CB", x: 0.62, y: 0.19 },
    { id: "LCB", label: "LCB", role: "CB", x: 0.38, y: 0.19 },
    { id: "LB", label: "LB", role: "FB", x: 0.14, y: 0.25 },
    { id: "RDM", label: "RDM", role: "DM", x: 0.62, y: 0.37 },
    { id: "LDM", label: "LDM", role: "DM", x: 0.38, y: 0.37 },
    { id: "RW", label: "RW", role: "W", x: 0.82, y: 0.58 },
    { id: "CAM", label: "CAM", role: "AM", x: 0.5, y: 0.56 },
    { id: "LW", label: "LW", role: "W", x: 0.18, y: 0.58 },
    { id: "ST", label: "ST", role: "ST", x: 0.5, y: 0.77 },
  ],
  "3-5-2": [
    { id: "GK", label: "GK", role: "GK", x: 0.5, y: 0.06 },
    { id: "RCB", label: "RCB", role: "CB", x: 0.72, y: 0.2 },
    { id: "CCB", label: "CB", role: "CB", x: 0.5, y: 0.17 },
    { id: "LCB", label: "LCB", role: "CB", x: 0.28, y: 0.2 },
    { id: "RWB", label: "RWB", role: "WB", x: 0.9, y: 0.45 },
    { id: "RCM", label: "RCM", role: "CM", x: 0.68, y: 0.43 },
    { id: "CM", label: "CM", role: "CM", x: 0.5, y: 0.38 },
    { id: "LCM", label: "LCM", role: "CM", x: 0.32, y: 0.43 },
    { id: "LWB", label: "LWB", role: "WB", x: 0.1, y: 0.45 },
    { id: "RST", label: "RST", role: "ST", x: 0.62, y: 0.74 },
    { id: "LST", label: "LST", role: "ST", x: 0.38, y: 0.74 },
  ],
};
export const FORMATION_IDS = Object.keys(FORMATIONS) as FormationId[];
export const DEFAULT_FORMATION: FormationId = "4-3-3";

export function slotsFor(formation: FormationId): Slot[] {
  return FORMATIONS[formation];
}
export function slotById(formation: FormationId, id: string): Slot | undefined {
  return FORMATIONS[formation].find((s) => s.id === id);
}
