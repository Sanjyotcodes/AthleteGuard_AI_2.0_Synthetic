// Staff tactical-draft types. Planning data only: never model features, never source records.

/** Staff-entered planning role families (not derived from any dataset field). */
export const ROLE_CODES = ["GK", "FB", "CB", "WB", "DM", "CM", "AM", "W", "ST"] as const;
export type RoleCode = (typeof ROLE_CODES)[number];
export const ROLE_NAMES: Record<RoleCode, string> = {
  GK: "Goalkeeper",
  FB: "Full-back",
  CB: "Centre-back",
  WB: "Wing-back",
  DM: "Defensive midfield",
  CM: "Central midfield",
  AM: "Attacking midfield",
  W: "Winger",
  ST: "Striker",
};

export type FormationId = "4-3-3" | "4-2-3-1" | "3-5-2";

/** A planned slot. x: 0 = left touchline → 1 = right (attacking direction "up");
 *  y: 0 = own goal line → 1 = opposition goal line. Tactical planning coordinates, not GPS. */
export interface Slot {
  id: string;
  label: string;
  role: RoleCode;
  x: number;
  y: number;
}

export interface LineupDraft {
  schema: 1;
  formation: FormationId;
  /** slotId -> athleteId or null (empty slot is valid). */
  slots: Record<string, string | null>;
  /** Ordered bench: the order is the staff order. */
  bench: string[];
  /** Athletes displaced by a formation change who still need a staff decision. */
  unplaced: string[];
  /** Staff-entered compatible planning roles per athlete. Missing = "position data not supplied". */
  roles: Record<string, RoleCode[]>;
}

export interface LineupState {
  draft: LineupDraft;
  past: LineupDraft[];
  /** Athlete IDs in the scoped roster (team + cutoff). Anything else is rejected. */
  roster: string[];
  message: string | null;
}

export type Location =
  | { kind: "slot"; slotId: string }
  | { kind: "bench"; index: number }
  | { kind: "unplaced"; index: number }
  | { kind: "pool" };

export type LineupAction =
  | { type: "load"; draft: LineupDraft; roster: string[] }
  | { type: "assign"; athleteId: string; slotId: string }
  | { type: "bench"; athleteId: string }
  | { type: "unassign"; athleteId: string }
  | { type: "swap"; a: string; b: string }
  | { type: "formation"; formation: FormationId }
  | { type: "roles"; athleteId: string; roles: RoleCode[] }
  | { type: "benchMove"; athleteId: string; delta: -1 | 1 }
  | { type: "undo" }
  | { type: "reset" }
  | { type: "clearMessage" };
