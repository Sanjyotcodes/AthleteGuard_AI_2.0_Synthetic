// Pure lineup tests. Run: npm run test:unit  (node --test, Node >= 22.6 type stripping)
import { test } from "node:test";
import assert from "node:assert/strict";
import { FORMATIONS, FORMATION_IDS } from "../src/features/lineup/formations.ts";
import {
  benchCandidates,
  draftProblems,
  emptyDraft,
  initialState,
  lineupReducer as R,
  locate,
  xiCount,
} from "../src/features/lineup/reducer.ts";
import { draftKey, loadDraft, saveDraft, sanitizeDraft } from "../src/features/lineup/storage.ts";
import type { KeyValueStore } from "../src/features/lineup/storage.ts";
import type { LineupState } from "../src/features/lineup/types.ts";

const roster = Array.from({ length: 14 }, (_, i) => `T01-p${String(i).padStart(2, "0")}`);
const [p0, p1, p2, p3, p4] = roster;
const fresh = (): LineupState => R(initialState(), { type: "load", draft: emptyDraft(), roster });
const ok = (s: LineupState) => assert.deepEqual(draftProblems(s.draft, roster), []);

class MemStore implements KeyValueStore {
  m = new Map<string, string>();
  getItem(k: string) {
    return this.m.has(k) ? this.m.get(k)! : null;
  }
  setItem(k: string, v: string) {
    this.m.set(k, v);
  }
  removeItem(k: string) {
    this.m.delete(k);
  }
}

test("every formation preset has 11 uniquely identified slots including one goalkeeper", () => {
  for (const f of FORMATION_IDS) {
    const slots = FORMATIONS[f];
    assert.equal(slots.length, 11, f);
    assert.equal(new Set(slots.map((s) => s.id)).size, 11, f);
    assert.equal(slots.filter((s) => s.role === "GK").length, 1, f);
    for (const s of slots) assert.ok(s.x >= 0 && s.x <= 1 && s.y >= 0 && s.y <= 1);
  }
});

test("empty draft is valid: eleven unassigned slots, no invented athletes", () => {
  const s = fresh();
  assert.equal(xiCount(s.draft), 0);
  assert.equal(Object.keys(s.draft.slots).length, 11);
  ok(s);
});

test("an athlete cannot be in two slots or both XI and bench", () => {
  let s = fresh();
  s = R(s, { type: "assign", athleteId: p0, slotId: "GK" });
  s = R(s, { type: "assign", athleteId: p0, slotId: "ST" });
  assert.equal(s.draft.slots.GK, null);
  assert.equal(s.draft.slots.ST, p0);
  s = R(s, { type: "bench", athleteId: p0 });
  assert.equal(s.draft.slots.ST, null);
  assert.deepEqual(s.draft.bench, [p0]);
  s = R(s, { type: "assign", athleteId: p0, slotId: "CM" });
  assert.deepEqual(s.draft.bench, []);
  ok(s);
});

test("duplicates and unknown IDs are rejected without changing state", () => {
  let s = fresh();
  s = R(s, { type: "bench", athleteId: p1 });
  const before = s.draft;
  s = R(s, { type: "bench", athleteId: p1 });
  assert.equal(s.draft, before);
  s = R(s, { type: "assign", athleteId: "TeamB-intruder", slotId: "GK" });
  assert.equal(s.draft, before);
  assert.match(s.message!, /not in this team\/date roster/);
  s = R(s, { type: "assign", athleteId: p1, slotId: "NOPE" });
  assert.equal(s.draft, before);
  assert.deepEqual(draftProblems({ ...emptyDraft(), bench: [p1, p1] }), [`duplicate placement ${p1}`]);
});

test("assigning onto an occupied slot swaps / substitutes / returns to pool explicitly", () => {
  let s = fresh();
  s = R(s, { type: "assign", athleteId: p0, slotId: "GK" });
  s = R(s, { type: "assign", athleteId: p1, slotId: "ST" });
  s = R(s, { type: "assign", athleteId: p1, slotId: "GK" }); // slot→slot = swap
  assert.equal(s.draft.slots.GK, p1);
  assert.equal(s.draft.slots.ST, p0);
  s = R(s, { type: "bench", athleteId: p2 });
  s = R(s, { type: "assign", athleteId: p2, slotId: "ST" }); // bench→slot = substitution
  assert.equal(s.draft.slots.ST, p2);
  assert.deepEqual(s.draft.bench, [p0]);
  s = R(s, { type: "assign", athleteId: p3, slotId: "ST" }); // pool→slot: occupant to pool
  assert.equal(locate(s.draft, p2).kind, "pool");
  ok(s);
});

test("swap preserves invariants and bench order; undo restores exactly", () => {
  let s = fresh();
  s = R(s, { type: "bench", athleteId: p0 });
  s = R(s, { type: "bench", athleteId: p1 });
  s = R(s, { type: "bench", athleteId: p2 });
  s = R(s, { type: "assign", athleteId: p3, slotId: "RB" });
  const snapshot = s.draft;
  s = R(s, { type: "swap", a: p3, b: p1 });
  assert.equal(s.draft.slots.RB, p1);
  assert.deepEqual(s.draft.bench, [p0, p3, p2]);
  ok(s);
  s = R(s, { type: "swap", a: p0, b: p2 });
  assert.deepEqual(s.draft.bench, [p2, p3, p0]);
  ok(s);
  s = R(s, { type: "undo" });
  s = R(s, { type: "undo" });
  assert.deepEqual(s.draft, snapshot);
  s = R(s, { type: "swap", a: p0, b: p0 });
  assert.deepEqual(s.draft, snapshot);
});

test("formation change keeps identical slot IDs and explicitly reconciles the rest", () => {
  let s = fresh();
  s = R(s, { type: "assign", athleteId: p0, slotId: "GK" });
  s = R(s, { type: "assign", athleteId: p1, slotId: "RCM" });
  s = R(s, { type: "assign", athleteId: p2, slotId: "LB" });
  s = R(s, { type: "bench", athleteId: p3 });
  s = R(s, { type: "formation", formation: "4-2-3-1" });
  assert.equal(s.draft.slots.GK, p0);
  assert.equal(s.draft.slots.LB, p2);
  assert.deepEqual(s.draft.unplaced, [p1]); // RCM does not exist in 4-2-3-1
  assert.deepEqual(s.draft.bench, [p3]);
  ok(s);
  s = R(s, { type: "formation", formation: "3-5-2" }); // LB not in 3-5-2
  assert.deepEqual(s.draft.unplaced, [p1, p2]);
  s = R(s, { type: "assign", athleteId: p1, slotId: "RCM" });
  assert.deepEqual(s.draft.unplaced, [p2]);
  ok(s);
  s = R(s, { type: "undo" });
  s = R(s, { type: "undo" });
  assert.equal(s.draft.formation, "4-2-3-1");
});

test("reset clears assignments, keeps staff roles, and is undoable", () => {
  let s = fresh();
  s = R(s, { type: "roles", athleteId: p0, roles: ["GK"] });
  s = R(s, { type: "assign", athleteId: p0, slotId: "GK" });
  s = R(s, { type: "reset" });
  assert.equal(xiCount(s.draft), 0);
  assert.deepEqual(s.draft.roles[p0], ["GK"]);
  s = R(s, { type: "undo" });
  assert.equal(s.draft.slots.GK, p0);
});

test("unknown position yields no invented position match", () => {
  let s = fresh();
  s = R(s, { type: "bench", athleteId: p0 });
  s = R(s, { type: "bench", athleteId: p1 });
  s = R(s, { type: "roles", athleteId: p1, roles: ["ST", "W"] });
  const all = benchCandidates(s.draft, "ST", false);
  assert.deepEqual(all, [
    { athleteId: p0, roleMatch: null }, // not supplied — never true
    { athleteId: p1, roleMatch: true },
  ]);
  assert.deepEqual(benchCandidates(s.draft, "ST", true).map((c) => c.athleteId), [p1]);
  assert.deepEqual(benchCandidates(s.draft, "GK", true), []);
  s = R(s, { type: "roles", athleteId: p1, roles: ["XX" as never] });
  assert.equal(s.draft.roles[p1], undefined);
});

test("storage isolates team / date / mode scopes", () => {
  const store = new MemStore();
  const a = { team: "T01", asOf: "2025-10-01", mode: "historical_replay" };
  const b = { team: "T01", asOf: "2025-10-02", mode: "historical_replay" };
  const c = { team: "TeamB", asOf: "2025-10-01", mode: "historical_replay" };
  let s = fresh();
  s = R(s, { type: "assign", athleteId: p4, slotId: "ST" });
  assert.ok(saveDraft(store, a, s.draft));
  assert.equal(new Set([draftKey(a), draftKey(b), draftKey(c)]).size, 3);
  assert.equal(loadDraft(store, a, roster).draft.slots.ST, p4);
  assert.equal(loadDraft(store, a, roster).source, "saved");
  assert.equal(loadDraft(store, b, roster).source, "empty");
  assert.equal(xiCount(loadDraft(store, c, roster).draft), 0);
  // stored payload has references only — no probabilities / statuses
  assert.doesNotMatch(store.getItem(draftKey(a))!, /probability|status|outcome/);
});

test("corrupt storage recovers to an empty draft with a notice", () => {
  const store = new MemStore();
  const scope = { team: "T01", asOf: "2025-10-01", mode: "historical_replay" };
  store.setItem(draftKey(scope), "{not json");
  const r = loadDraft(store, scope, roster);
  assert.equal(r.source, "recovered");
  assert.equal(xiCount(r.draft), 0);
  assert.ok(r.notice);
  store.setItem(draftKey(scope), JSON.stringify({ schema: 99, formation: "9-9-9" }));
  assert.equal(loadDraft(store, scope, roster).source, "recovered");
});

test("scoped roster validation drops other-team / stale / duplicate references", () => {
  const raw = {
    schema: 1,
    formation: "4-3-3",
    slots: { GK: p0, ST: "TeamB-other", CM: p0, BOGUS: p1 },
    bench: [p1, p1, "T01-left-squad"],
    unplaced: [42],
    roles: { [p1]: ["ST", "nonsense"], "TeamB-other": ["GK"] },
  };
  const { draft, dropped, valid } = sanitizeDraft(raw, roster);
  assert.ok(valid);
  assert.equal(draft.slots.GK, p0);
  assert.equal(draft.slots.ST, null);
  assert.equal(draft.slots.CM, null);
  assert.deepEqual(draft.bench, [p1]);
  assert.deepEqual(draft.unplaced, []);
  assert.deepEqual(draft.roles, { [p1]: ["ST"] });
  assert.equal(dropped, 7);
  assert.deepEqual(draftProblems(draft, roster), []);
});

test("unavailable or throwing storage never breaks the board", () => {
  const scope = { team: "T01", asOf: "2025-10-01", mode: "historical_replay" };
  assert.equal(loadDraft(null, scope, roster).source, "unavailable");
  assert.equal(saveDraft(null, scope, emptyDraft()), false);
  const throwing: KeyValueStore = {
    getItem() {
      throw new Error("SecurityError");
    },
    setItem() {
      throw new Error("QuotaExceeded");
    },
    removeItem() {},
  };
  assert.equal(loadDraft(throwing, scope, roster).source, "unavailable");
  assert.equal(saveDraft(throwing, scope, emptyDraft()), false);
});
