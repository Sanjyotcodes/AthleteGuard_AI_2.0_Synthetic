// Pure staff-draft reducer. No React, no API, no ML code: references (IDs) only, never health values.
import { DEFAULT_FORMATION, FORMATIONS, slotById } from "./formations.ts";
import type {
  FormationId,
  LineupAction,
  LineupDraft,
  LineupState,
  Location,
  RoleCode,
} from "./types.ts";
import { ROLE_CODES } from "./types.ts";

const UNDO_LIMIT = 50;

export function emptyDraft(formation: FormationId = DEFAULT_FORMATION): LineupDraft {
  return {
    schema: 1,
    formation,
    slots: Object.fromEntries(FORMATIONS[formation].map((s) => [s.id, null])),
    bench: [],
    unplaced: [],
    roles: {},
  };
}

export function initialState(roster: string[] = []): LineupState {
  return { draft: emptyDraft(), past: [], roster, message: null };
}

export function locate(draft: LineupDraft, id: string): Location {
  for (const [slotId, occupant] of Object.entries(draft.slots))
    if (occupant === id) return { kind: "slot", slotId };
  const b = draft.bench.indexOf(id);
  if (b >= 0) return { kind: "bench", index: b };
  const u = draft.unplaced.indexOf(id);
  if (u >= 0) return { kind: "unplaced", index: u };
  return { kind: "pool" };
}

function clone(d: LineupDraft): LineupDraft {
  return {
    schema: 1,
    formation: d.formation,
    slots: { ...d.slots },
    bench: [...d.bench],
    unplaced: [...d.unplaced],
    roles: Object.fromEntries(Object.entries(d.roles).map(([k, v]) => [k, [...v]])),
  };
}

/** Remove an athlete from wherever they are (returns the location they left). */
function detach(d: LineupDraft, id: string): Location {
  const loc = locate(d, id);
  if (loc.kind === "slot") d.slots[loc.slotId] = null;
  if (loc.kind === "bench") d.bench.splice(loc.index, 1);
  if (loc.kind === "unplaced") d.unplaced.splice(loc.index, 1);
  return loc;
}

/** Put an athlete into a location that was just vacated. */
function place(d: LineupDraft, id: string, loc: Location) {
  if (loc.kind === "slot") d.slots[loc.slotId] = id;
  if (loc.kind === "bench") d.bench.splice(Math.min(loc.index, d.bench.length), 0, id);
  if (loc.kind === "unplaced") d.unplaced.splice(Math.min(loc.index, d.unplaced.length), 0, id);
}

/** Invariant check used by tests and by storage validation. Returns human-readable problems. */
export function draftProblems(d: LineupDraft, roster?: string[]): string[] {
  const problems: string[] = [];
  const shape = FORMATIONS[d.formation];
  if (!shape) return [`unknown formation ${String(d.formation)}`];
  const ids = shape.map((s) => s.id);
  if (Object.keys(d.slots).length !== ids.length || ids.some((i) => !(i in d.slots)))
    problems.push("slot keys do not match formation");
  const seen = new Set<string>();
  const all = [
    ...Object.values(d.slots).filter((v): v is string => v != null),
    ...d.bench,
    ...d.unplaced,
  ];
  for (const id of all) {
    if (seen.has(id)) problems.push(`duplicate placement ${id}`);
    seen.add(id);
    if (roster && !roster.includes(id)) problems.push(`not in scoped roster ${id}`);
  }
  return problems;
}

function commit(state: LineupState, next: LineupDraft, message: string | null): LineupState {
  return {
    ...state,
    draft: next,
    past: [...state.past, state.draft].slice(-UNDO_LIMIT),
    message,
  };
}
function reject(state: LineupState, message: string): LineupState {
  return { ...state, message };
}

export function lineupReducer(state: LineupState, action: LineupAction): LineupState {
  const known = (id: string) => state.roster.includes(id);
  switch (action.type) {
    case "load":
      return { draft: clone(action.draft), past: [], roster: [...action.roster], message: null };
    case "clearMessage":
      return { ...state, message: null };
    case "undo": {
      if (!state.past.length) return reject(state, "Nothing to undo.");
      const prev = state.past[state.past.length - 1];
      return { ...state, draft: prev, past: state.past.slice(0, -1), message: "Last draft action undone." };
    }
    case "reset":
      return commit(
        state,
        { ...emptyDraft(state.draft.formation), roles: clone(state.draft).roles },
        "Draft reset: all slots and bench cleared (staff planning roles kept). Undo is available.",
      );
    case "assign": {
      const { athleteId, slotId } = action;
      if (!known(athleteId)) return reject(state, "That athlete is not in this team/date roster.");
      if (!slotById(state.draft.formation, slotId)) return reject(state, "That slot is not part of this formation.");
      const occupant = state.draft.slots[slotId];
      if (occupant === athleteId) return reject(state, "Already in that slot.");
      const d = clone(state.draft);
      if (occupant) d.slots[slotId] = null;
      const from = detach(d, athleteId);
      d.slots[slotId] = athleteId;
      if (occupant) place(d, occupant, from);
      const msg = !occupant
        ? `Assigned to ${slotId}.`
        : from.kind === "pool"
          ? `Assigned to ${slotId}; previous occupant returned to the squad pool.`
          : from.kind === "bench"
            ? `Substituted into ${slotId}; previous occupant moved to the bench.`
            : `Swapped with the player in ${slotId}.`;
      return commit(state, d, msg);
    }
    case "bench": {
      if (!known(action.athleteId)) return reject(state, "That athlete is not in this team/date roster.");
      const loc = locate(state.draft, action.athleteId);
      if (loc.kind === "bench") return reject(state, "Already on the bench.");
      const d = clone(state.draft);
      detach(d, action.athleteId);
      d.bench.push(action.athleteId);
      return commit(state, d, "Moved to the bench.");
    }
    case "unassign": {
      if (locate(state.draft, action.athleteId).kind === "pool") return reject(state, "Already in the squad pool.");
      const d = clone(state.draft);
      detach(d, action.athleteId);
      return commit(state, d, "Returned to the squad pool.");
    }
    case "swap": {
      const { a, b } = action;
      if (a === b) return reject(state, "Choose two different players to swap.");
      if (!known(a) || !known(b)) return reject(state, "Both athletes must be in this team/date roster.");
      const la = locate(state.draft, a);
      const lb = locate(state.draft, b);
      if (la.kind === "pool" && lb.kind === "pool") return reject(state, "Neither player is placed yet.");
      const d = clone(state.draft);
      // Vacate both first (bench/unplaced indices are captured before splicing).
      const order = [
        [a, la],
        [b, lb],
      ] as const;
      for (const [id] of order) detach(d, id);
      // Re-insert in index order so list positions stay stable.
      const targets: [string, Location][] = [
        [a, lb],
        [b, la],
      ];
      targets.sort((x, y) => idx(x[1]) - idx(y[1]));
      for (const [id, loc] of targets) place(d, id, loc);
      return commit(state, d, "Players swapped.");
    }
    case "formation": {
      if (!FORMATIONS[action.formation]) return reject(state, "Unknown formation.");
      if (action.formation === state.draft.formation) return reject(state, "Formation already selected.");
      const d = clone(state.draft);
      const next = emptyDraft(action.formation);
      const displaced: string[] = [];
      for (const [slotId, occupant] of Object.entries(d.slots)) {
        if (!occupant) continue;
        if (slotId in next.slots) next.slots[slotId] = occupant;
        else displaced.push(occupant);
      }
      next.bench = d.bench;
      next.unplaced = [...d.unplaced, ...displaced];
      next.roles = d.roles;
      return commit(
        state,
        next,
        displaced.length
          ? `Formation ${action.formation}: ${displaced.length} player(s) need a new slot — choose one for each, or bench them.`
          : `Formation ${action.formation}: every assignment kept its identical slot.`,
      );
    }
    case "roles": {
      if (!known(action.athleteId)) return reject(state, "That athlete is not in this team/date roster.");
      const clean = ROLE_CODES.filter((r) => action.roles.includes(r)) as RoleCode[];
      const d = clone(state.draft);
      if (clean.length) d.roles[action.athleteId] = clean;
      else delete d.roles[action.athleteId];
      return commit(state, d, "Staff planning roles updated.");
    }
    case "benchMove": {
      const i = state.draft.bench.indexOf(action.athleteId);
      const j = i + action.delta;
      if (i < 0 || j < 0 || j >= state.draft.bench.length) return reject(state, "Cannot move further.");
      const d = clone(state.draft);
      [d.bench[i], d.bench[j]] = [d.bench[j], d.bench[i]];
      return commit(state, d, "Bench order updated.");
    }
  }
}

function idx(l: Location) {
  return l.kind === "bench" || l.kind === "unplaced" ? l.index : -1;
}

/** Bench candidates for a slot: staff (bench) order, role match only from staff-entered roles. */
export function benchCandidates(
  draft: LineupDraft,
  slotRole: RoleCode,
  roleMatchedOnly: boolean,
): { athleteId: string; roleMatch: boolean | null }[] {
  return draft.bench
    .map((athleteId) => {
      const roles = draft.roles[athleteId];
      return { athleteId, roleMatch: roles ? roles.includes(slotRole) : null };
    })
    .filter((c) => !roleMatchedOnly || c.roleMatch === true);
}

export function xiCount(d: LineupDraft) {
  return Object.values(d.slots).filter(Boolean).length;
}
