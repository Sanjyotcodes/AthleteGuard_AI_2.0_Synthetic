// Browser-local draft storage, namespaced by team + cutoff + mode + schema version.
// Stores references/assignments only — never probabilities, statuses, outcomes or other health values.
import { FORMATIONS } from "./formations.ts";
import { emptyDraft } from "./reducer.ts";
import type { FormationId, LineupDraft, RoleCode } from "./types.ts";
import { ROLE_CODES } from "./types.ts";

export const SCHEMA_VERSION = 1;
export interface DraftScope {
  team: string;
  asOf: string;
  mode: string;
}
export const draftKey = (s: DraftScope) =>
  `athleteguard.lineup.v${SCHEMA_VERSION}|${s.team}|${s.asOf}|${s.mode}`;

/** Minimal Storage surface so tests can pass a fake or a throwing implementation. */
export interface KeyValueStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** Returns usable localStorage, or null when blocked/unavailable (private mode, denied site data…). */
export function browserStore(): KeyValueStore | null {
  try {
    const s = window.localStorage;
    const probe = "athleteguard.probe";
    s.setItem(probe, "1");
    s.removeItem(probe);
    return s;
  } catch {
    return null;
  }
}

export interface LoadResult {
  draft: LineupDraft;
  /** "saved" | "empty" | "recovered" (corrupt or partially invalid) | "unavailable" (no storage). */
  source: "saved" | "empty" | "recovered" | "unavailable";
  notice: string | null;
}

/** Validate an untrusted parsed value against the scoped roster. Never throws. */
export function sanitizeDraft(raw: unknown, roster: string[]): { draft: LineupDraft; dropped: number; valid: boolean } {
  if (!raw || typeof raw !== "object") return { draft: emptyDraft(), dropped: 0, valid: false };
  const r = raw as Record<string, unknown>;
  if (r.schema !== SCHEMA_VERSION || typeof r.formation !== "string" || !(r.formation in FORMATIONS))
    return { draft: emptyDraft(), dropped: 0, valid: false };
  const draft = emptyDraft(r.formation as FormationId);
  const inRoster = new Set(roster);
  const used = new Set<string>();
  let dropped = 0;
  const take = (v: unknown): string | null => {
    if (typeof v !== "string") {
      if (v != null) dropped++;
      return null;
    }
    if (!inRoster.has(v) || used.has(v)) {
      dropped++;
      return null;
    }
    used.add(v);
    return v;
  };
  const slots = (r.slots && typeof r.slots === "object" ? r.slots : {}) as Record<string, unknown>;
  for (const slotId of Object.keys(draft.slots)) draft.slots[slotId] = take(slots[slotId]);
  for (const k of Object.keys(slots)) if (!(k in draft.slots) && slots[k] != null) dropped++;
  const list = (v: unknown) => (Array.isArray(v) ? v : []);
  draft.bench = list(r.bench).map(take).filter((v): v is string => v != null);
  draft.unplaced = list(r.unplaced).map(take).filter((v): v is string => v != null);
  const roles = (r.roles && typeof r.roles === "object" ? r.roles : {}) as Record<string, unknown>;
  for (const [id, v] of Object.entries(roles)) {
    if (!inRoster.has(id)) {
      dropped++;
      continue;
    }
    const clean = ROLE_CODES.filter((c) => list(v).includes(c)) as RoleCode[];
    if (clean.length) draft.roles[id] = clean;
  }
  return { draft, dropped, valid: true };
}

export function loadDraft(store: KeyValueStore | null, scope: DraftScope, roster: string[]): LoadResult {
  if (!store)
    return {
      draft: emptyDraft(),
      source: "unavailable",
      notice: "Browser storage is unavailable, so this draft lasts only until the page is closed.",
    };
  let text: string | null = null;
  try {
    text = store.getItem(draftKey(scope));
  } catch {
    return { draft: emptyDraft(), source: "unavailable", notice: "Browser storage could not be read; working without saving." };
  }
  if (text == null) return { draft: emptyDraft(), source: "empty", notice: null };
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return { draft: emptyDraft(), source: "recovered", notice: "The saved draft for this team/date was unreadable and has been replaced with an empty draft." };
  }
  const { draft, dropped, valid } = sanitizeDraft(parsed, roster);
  if (!valid)
    return { draft, source: "recovered", notice: "The saved draft used an unknown format and has been replaced with an empty draft." };
  return {
    draft,
    source: dropped ? "recovered" : "saved",
    notice: dropped
      ? `${dropped} saved reference(s) were not in this team/date roster (or were duplicates) and were removed.`
      : null,
  };
}

export function saveDraft(store: KeyValueStore | null, scope: DraftScope, draft: LineupDraft): boolean {
  if (!store) return false;
  try {
    const payload = {
      schema: SCHEMA_VERSION,
      formation: draft.formation,
      slots: draft.slots,
      bench: draft.bench,
      unplaced: draft.unplaced,
      roles: draft.roles,
    };
    store.setItem(draftKey(scope), JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}
