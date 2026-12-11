// OPTIONAL owner-supplied identity mapping (presentation only).
//
// Leave empty unless the project owner supplies cleaned, consented metadata. Keys are the unchanged
// anonymized source athlete IDs. Supplying an entry overrides the UI alias / avatar ONLY — it never
// changes stored IDs, predictions, source history or model features. Do not attempt to deanonymize IDs.
// photoAsset must be a local path under frontend/public (e.g. "/identity/a01.webp"); no remote URLs.
//
// Example entry (do not uncomment without a real, consented source):
//   "AG-SYN-000001": {
//     preferredName: "…", shirtNumber: 9, positions: ["ST"], photoAsset: "/identity/x.webp",
//     provenance: "Owner roster sheet, 2027-01-10",
//   },
import type { RoleCode } from "../features/lineup/types";

export interface IdentityOverride {
  displayName?: string;
  preferredName?: string;
  photoAsset?: string;
  shirtNumber?: number;
  /** Trusted supplied playing positions (otherwise positions are "not supplied"). */
  positions?: RoleCode[];
  /** Required: where this metadata came from. */
  provenance: string;
}
export const IDENTITY_OVERRIDES: Record<string, IdentityOverride> = {};
