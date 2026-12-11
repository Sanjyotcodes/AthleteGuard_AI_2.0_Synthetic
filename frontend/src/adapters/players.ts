// PlayerIdentity presentation adapter. athleteId is the stable key; everything else is presentation.
// Missing fields stay missing — nothing is generated from the ID except a neutral jersey pattern and
// a short fallback alias.
import { IDENTITY_OVERRIDES } from "./identity-overrides";
import type { RoleCode } from "../features/lineup/types";

export interface PlayerIdentity {
  athleteId: string;
  /** Short source-ID fragment shown as secondary metadata. */
  sourceShort: string;
  team: string;
  /** Versioned UI alias, e.g. "A01". Not a name, not a shirt number, no ordering meaning. */
  alias: string;
  displayName?: string;
  preferredName?: string;
  photoAsset?: string;
  shirtNumber?: number;
  positions?: RoleCode[];
  provenance: "ui-alias-fallback" | string;
  /** The label to show: preferred name > display name > "Player <alias>". */
  label: string;
  kit: Kit;
}
export interface Kit {
  base: string;
  trim: string;
  pattern: "solid" | "hoops" | "stripes" | "sash" | "halves";
}

// Neutral kit colours, deliberately distinct from the red/amber/green status palette.
const KIT_BASES = ["#2E4A7D", "#5B3A8C", "#1F6F78", "#3D4A55", "#4B4F9E", "#2F5D50", "#6B4E2E", "#26364A"];
const KIT_TRIMS = ["#F3F8EB", "#C8F05A", "#D9E2EC"];
const PATTERNS: Kit["pattern"][] = ["solid", "hoops", "stripes", "sash", "halves"];

/** FNV-1a 32-bit — deterministic, local, no network. */
export function hash(s: string) {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

const cache = new Map<string, PlayerIdentity>();

/** Roster supplied by the active dataset (/api/v1/dataset). Names, shirt numbers and playing roles come from the
 *  dataset itself (fictional in the synthetic demo; club-supplied with real data). */
export interface RosterEntry {
  athlete_id: string;
  name: string;
  team_id: string;
  team_name: string;
  position: string;
  sub_position?: string | null;
  role_codes?: RoleCode[];
  shirt_number?: number;
}
const ROSTER = new Map<string, RosterEntry>();
export function registerRoster(entries: RosterEntry[] | undefined) {
  if (!entries) return;
  ROSTER.clear();
  entries.forEach((e) => ROSTER.set(e.athlete_id, e));
  cache.clear();
}
export function rosterEntry(athleteId: string) {
  return ROSTER.get(athleteId);
}

function rosterIdentity(athleteId: string, r: RosterEntry): PlayerIdentity {
  const h = hash(athleteId);
  return {
    athleteId,
    sourceShort: athleteId.split("-").pop() || athleteId,
    team: r.team_name,
    alias: r.shirt_number != null ? String(r.shirt_number) : athleteId.slice(-3),
    displayName: r.name,
    shirtNumber: r.shirt_number,
    positions: r.role_codes,
    provenance: "dataset-roster",
    label: r.name,
    kit: {
      base: KIT_BASES[hash(r.team_id) % KIT_BASES.length],
      trim: KIT_TRIMS[(hash(r.team_id) >>> 4) % KIT_TRIMS.length],
      pattern: PATTERNS[(h >>> 8) % PATTERNS.length],
    },
  };
}

export function identityFor(athleteId: string): PlayerIdentity {
  const hit = cache.get(athleteId);
  if (hit) return hit;
  const r = ROSTER.get(athleteId);
  if (r) {
    const id = rosterIdentity(athleteId, r);
    cache.set(athleteId, id);
    return id;
  }
  const [team = "", sourceShort = athleteId] = athleteId.split("-");
  const alias = `${team.replace("Team", "").slice(0, 1) || "X"}·${sourceShort.slice(0, 4)}`;
  const o = IDENTITY_OVERRIDES[athleteId];
  const h = hash(athleteId);
  const id: PlayerIdentity = {
    athleteId,
    sourceShort,
    team,
    alias,
    displayName: o?.displayName,
    preferredName: o?.preferredName,
    photoAsset: o?.photoAsset,
    shirtNumber: o?.shirtNumber,
    positions: o?.positions,
    provenance: o ? o.provenance : "ui-alias-fallback",
    label: o?.preferredName || o?.displayName || `Player ${alias}`,
    kit: {
      base: KIT_BASES[h % KIT_BASES.length],
      trim: KIT_TRIMS[(h >>> 4) % KIT_TRIMS.length],
      pattern: PATTERNS[(h >>> 8) % PATTERNS.length],
    },
  };
  cache.set(athleteId, id);
  return id;
}

/** Search helper: matches source ID, alias, or supplied names. */
export function matchesQuery(athleteId: string, q: string) {
  if (!q) return true;
  const n = q.toLowerCase().trim();
  const p = identityFor(athleteId);
  return [athleteId, p.alias, p.label, p.preferredName ?? "", p.displayName ?? "", p.shirtNumber != null ? `#${p.shirtNumber}` : ""].some((v) =>
    v.toLowerCase().includes(n),
  );
}
