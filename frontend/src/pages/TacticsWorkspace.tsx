import React, { Component, Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowLeftRight,
  ArrowUp,
  Box,
  Columns2,
  Expand,
  Hand,
  Info,
  Lock,
  Maximize2,
  Minimize2,
  RotateCcw,
  RotateCw,
  Shirt,
  Undo2,
  UserRound,
  X,
  ZoomIn,
  ZoomOut,
  Crosshair,
  MoveVertical,
} from "lucide-react";
import { Badge, CopyId, Empty } from "../components/ui";
import { PlayerAvatar, PlayerName } from "../components/player/PlayerAvatar";
import { Pitch2D, SlotToken } from "../components/pitch/Pitch2D";
import { initialView, prefersReducedMotion, webglAvailable, writeViewPref } from "../components/pitch/capability";
import type { PitchView } from "../components/pitch/capability";
import type { CameraApi } from "../components/pitch/Pitch3D";
import { identityFor, matchesQuery } from "../adapters/players";
import { FORMATION_IDS, slotById, slotsFor } from "../features/lineup/formations";
import { benchCandidates, locate, xiCount } from "../features/lineup/reducer";
import { useLineup } from "../features/lineup/useLineup";
import { ROLE_CODES, ROLE_NAMES } from "../features/lineup/types";
import type { FormationId, LineupAction, LineupDraft, RoleCode } from "../features/lineup/types";
import { human, num, pct, short } from "../lib/format";
import type { Prediction, Squad } from "../types";

const Pitch3D = lazy(() => import("../components/pitch/Pitch3D"));

class Boundary3D extends Component<{ onError: () => void; children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.onError();
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

type Selection = { kind: "slot"; slotId: string } | { kind: "athlete"; athleteId: string } | null;

const byAlias = (a: string, b: string) =>
  (identityFor(a).shirtNumber ?? 999) - (identityFor(b).shirtNumber ?? 999) ||
  identityFor(a).alias.localeCompare(identityFor(b).alias, undefined, { numeric: true }) ||
  a.localeCompare(b);

function reportAge(r?: Prediction) {
  const d = r?.quality.last_report_age_days;
  return d == null ? "report age unknown" : `latest report ${num(d, 0)} d old`;
}
function ProbabilityText({ r }: { r?: Prediction }) {
  if (!r) return <span className="muted">No scoped record</span>;
  if (r.probability == null)
    return (
      <span>
        — <small className="reason">{human(r.reasons[0] || "unavailable")}</small>
      </span>
    );
  return (
    <span className="tabular">
      {pct(r.probability, 1)} <small className="muted">{human(r.probability_kind)}</small>
    </span>
  );
}

/** Staff-entered planning roles — explicitly not derived from data. */
function RoleEditor({ athleteId, roles, dispatch }: { athleteId: string; roles?: RoleCode[]; dispatch: (a: LineupAction) => void }) {
  const supplied = identityFor(athleteId).positions;
  return (
    <fieldset className="role-editor">
      <legend>
        Staff planning roles <small>(entered by staff; not from the dataset)</small>
      </legend>
      {supplied && <p className="caption">Supplied profile positions: {supplied.join(", ")}</p>}
      <div className="role-chips">
        {ROLE_CODES.map((r) => {
          const on = !!roles?.includes(r);
          return (
            <label key={r} className={`role-chip ${on ? "on" : ""}`} title={ROLE_NAMES[r]}>
              <input
                type="checkbox"
                checked={on}
                onChange={() =>
                  dispatch({
                    type: "roles",
                    athleteId,
                    roles: on ? (roles || []).filter((x) => x !== r) : [...(roles || []), r],
                  })
                }
              />
              {r}
              <span className="sr-only"> {ROLE_NAMES[r]}</span>
            </label>
          );
        })}
      </div>
      {!roles?.length && <p className="caption">Position data not supplied.</p>}
    </fieldset>
  );
}

function PlayerFacts({ athleteId, row, draft }: { athleteId: string; row?: Prediction; draft: LineupDraft }) {
  const loc = locate(draft, athleteId);
  const where =
    loc.kind === "slot"
      ? `Planned slot ${slotById(draft.formation, loc.slotId)?.label} · ${ROLE_NAMES[slotById(draft.formation, loc.slotId)!.role]}`
      : loc.kind === "bench"
        ? `Bench #${loc.index + 1}`
        : loc.kind === "unplaced"
          ? "Needs a slot after formation change"
          : "Squad pool (not in draft)";
  return (
    <dl className="facts compact">
      <div>
        <dt>Planning role</dt>
        <dd>{where} <span className="chip small">Staff draft</span></dd>
      </div>
      <div>
        <dt>Monitoring status</dt>
        <dd>{row ? <Badge status={row.status} /> : "—"}</dd>
      </div>
      <div>
        <dt>3-day readiness decline</dt>
        <dd>
          <ProbabilityText r={row} />
        </dd>
      </div>
      <div>
        <dt>Latest actual readiness</dt>
        <dd className="tabular">{num(row?.readiness_latest, 1)} / 10 · baseline {num(row?.readiness_baseline, 2)}</dd>
      </div>
      <div>
        <dt>7-day reporting</dt>
        <dd className="tabular">{pct(row?.quality.wellness_adherence_7d)} · {reportAge(row)}</dd>
      </div>
      <div>
        <dt>Cutoff · mode</dt>
        <dd>{row ? `${row.as_of.slice(0, 10)} · ${human(row.mode)}` : "—"}</dd>
      </div>
    </dl>
  );
}

function Compare({ ids, rows, draft, onClose }: { ids: string[]; rows: Map<string, Prediction>; draft: LineupDraft; onClose: () => void }) {
  const [a, b] = ids;
  const fields: [string, (r: Prediction | undefined, id: string) => React.ReactNode][] = [
    ["Player ID", (_, id) => <span className="mono">{short(id)}</span>],
    ["Draft location", (_, id) => {
      const l = locate(draft, id);
      return l.kind === "slot" ? `Slot ${l.slotId}` : l.kind === "bench" ? `Bench #${l.index + 1}` : l.kind === "unplaced" ? "Needs slot" : "Pool";
    }],
    ["Staff planning roles", (_, id) => draft.roles[id]?.join(", ") || "Position data not supplied"],
    ["Monitoring status", (r) => (r ? <Badge status={r.status} /> : "—")],
    ["3-day decline probability", (r) => <ProbabilityText r={r} />],
    ["Conformal set", (r) => (r?.conformal_set == null ? "Unavailable" : r.conformal_set.length ? r.conformal_set.map(human).join(" + ") : "Empty")],
    ["Latest readiness / 10", (r) => num(r?.readiness_latest, 1)],
    ["Personal baseline", (r) => num(r?.readiness_baseline, 2)],
    ["7-day load (RPE × min)", (r) => num(r?.load_7d, 0)],
    ["7-day reporting", (r) => pct(r?.quality.wellness_adherence_7d)],
    ["Baseline reports / 28", (r) => r?.quality.baseline_observations ?? "—"],
    ["Report age (days)", (r) => num(r?.quality.last_report_age_days, 0)],
    ["Reasons", (r) => (r?.reasons.length ? r.reasons.map(human).join(", ") : "—")],
  ];
  return (
    <section className="panel compare-panel" aria-labelledby="compare-title">
      <div className="panel-head">
        <div>
          <h2 id="compare-title">
            <Columns2 size={18} aria-hidden="true" /> Side-by-side comparison
          </h2>
          <p>Existing values at the same cutoff ({rows.get(a)?.as_of.slice(0, 10) ?? "—"}). Lower predicted decline does not mean safe to play.</p>
        </div>
        <button className="icon-button" aria-label="Close comparison" onClick={onClose}>
          <X size={18} aria-hidden="true" />
        </button>
      </div>
      {!b ? (
        <p className="caption">Choose a second player with a “Compare” button.</p>
      ) : (
        <div className="table-wrap">
          <table className="compare-table">
            <thead>
              <tr>
                <th scope="col">Field</th>
                {[a, b].map((id) => (
                  <th scope="col" key={id}>
                    <span className="compare-head">
                      <PlayerAvatar athleteId={id} size={26} />
                      {identityFor(id).label}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {fields.map(([label, f]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{f(rows.get(a), a)}</td>
                  <td>{f(rows.get(b), b)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ResetDialog({ open, onCancel, onConfirm }: { open: boolean; onCancel: () => void; onConfirm: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      opener.current = document.activeElement;
      d.showModal?.();
    } else if (!open && d.open) {
      d.close();
      (opener.current as HTMLElement | null)?.focus?.();
    }
  }, [open]);
  return (
    <dialog ref={ref} className="confirm-dialog" aria-labelledby="reset-title" onCancel={(e) => { e.preventDefault(); onCancel(); }}>
      <h2 id="reset-title">Reset this draft?</h2>
      <p>All eleven slots, the bench and pending placements will be cleared for this team and cutoff. Staff planning roles are kept. You can undo afterwards.</p>
      <div className="button-row">
        <button className="button ghost" onClick={onCancel} autoFocus>
          Keep draft
        </button>
        <button className="button danger" onClick={onConfirm}>
          Reset draft
        </button>
      </div>
    </dialog>
  );
}

export function TacticsWorkspace({ squad, team, date, onProfile }: { squad: Squad; team: string; date: string; onProfile: (id: string) => void }) {
  const roster = useMemo(() => squad.rows.map((r) => r.athlete_id), [squad]);
  const rows = useMemo(() => new Map(squad.rows.map((r) => [r.athlete_id, r])), [squad]);
  const scope = useMemo(() => ({ team, asOf: date, mode: squad.mode }), [team, date, squad.mode]);
  const { ready, state, dispatch, persistent, load } = useLineup(scope, roster);
  const draft = state.draft;
  const slots = slotsFor(draft.formation);
  const [sel, setSel] = useState<Selection>(null);
  const [placing, setPlacing] = useState<string | null>(null);
  const [compare, setCompare] = useState<string[]>([]);
  const [confirmReset, setConfirmReset] = useState(false);
  const [roleOnly, setRoleOnly] = useState(false);
  const [poolQuery, setPoolQuery] = useState("");
  const [moveTarget, setMoveTarget] = useState("");
  const init = useMemo(() => initialView(), []);
  const [view, setView] = useState<PitchView>(init.view);
  const [viewNote, setViewNote] = useState<string | null>(init.reason);
  const [canWebgl] = useState(() => webglAvailable());
  const reduced = useMemo(() => prefersReducedMotion(), []);
  const coarse = useMemo(() => typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches, []);
  const [gestures, setGestures] = useState(!coarse);
  const [expanded, setExpanded] = useState(false);
  const boardRef = useRef<HTMLDivElement>(null);
  const cameraRef = useRef<CameraApi>(null);

  // Clean slate on team/date change: never carry another scope's selection.
  useEffect(() => {
    setSel(null);
    setPlacing(null);
    setCompare([]);
  }, [team, date]);
  // Drop selections that the reducer removed (e.g. undo).
  useEffect(() => {
    setCompare((c) => c.filter((id) => roster.includes(id)));
  }, [roster]);

  // Auto-dismiss the action message (it is also announced via aria-live; dismissible manually).
  useEffect(() => {
    if (!state.message) return;
    const t = setTimeout(() => dispatch({ type: "clearMessage" }), 4500);
    return () => clearTimeout(t);
  }, [state.message, state.draft, dispatch]);
  const act = (a: LineupAction) => {
    dispatch(a);
  };
  const selectSlot = (slotId: string) => {
    if (placing) {
      act({ type: "assign", athleteId: placing, slotId });
      setPlacing(null);
      setSel({ kind: "slot", slotId });
      return;
    }
    // Camera focus is an explicit control (crosshair button) so selection never moves the view unexpectedly.
    setSel((s) => (s?.kind === "slot" && s.slotId === slotId ? null : { kind: "slot", slotId }));
  };
  const selectAthlete = (athleteId: string) => {
    const loc = locate(draft, athleteId);
    if (loc.kind === "slot") {
      setSel({ kind: "slot", slotId: loc.slotId });
      setPlacing(null);
      return;
    }
    setSel({ kind: "athlete", athleteId });
    setPlacing(athleteId);
  };
  const addCompare = (id: string) => setCompare((c) => (c.includes(id) ? c : [...c, id].slice(-2)));
  const switchView = (v: PitchView) => {
    setView(v);
    writeViewPref(v);
    setViewNote(null);
  };
  // Escape: cancel placing / clear selection / leave CSS-expanded mode.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || confirmReset) return;
      if (placing) setPlacing(null);
      else if (expanded && !document.fullscreenElement) setExpanded(false);
      else setSel(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [placing, expanded, confirmReset]);
  useEffect(() => {
    const onFs = () => setExpanded(document.fullscreenElement === boardRef.current);
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);
  const toggleExpand = async () => {
    const el = boardRef.current;
    if (!el) return;
    if (expanded) {
      if (document.fullscreenElement) await document.exitFullscreen().catch(() => {});
      setExpanded(false);
      return;
    }
    if (el.requestFullscreen) {
      try {
        await el.requestFullscreen();
        return;
      } catch {
        /* fall through to CSS expansion */
      }
    }
    setExpanded(true);
  };

  if (!roster.length)
    return (
      <Empty title="No roster at this cutoff">
        Choose a date with recorded team activity. An empty tactics board is never filled from another team or date.
      </Empty>
    );
  if (!ready) return <div className="loading" role="status">Loading this team/date draft…</div>;

  const inXi = new Set(Object.values(draft.slots).filter(Boolean) as string[]);
  const pool = roster.filter((id) => locate(draft, id).kind === "pool").sort(byAlias).filter((id) => matchesQuery(id, poolQuery));
  const selSlot = sel?.kind === "slot" ? slotById(draft.formation, sel.slotId) : undefined;
  const selAthlete = sel?.kind === "athlete" ? sel.athleteId : selSlot ? draft.slots[selSlot.id] : null;
  const filled = xiCount(draft);

  const playerActions = (id: string) => {
    const loc = locate(draft, id);
    return (
      <div className="drawer-actions">
        {loc.kind !== "slot" && (
          <button className="button primary small" onClick={() => setPlacing(id)} aria-pressed={placing === id}>
            <Hand size={15} aria-hidden="true" /> {placing === id ? "Choose a slot on the pitch…" : "Place on pitch"}
          </button>
        )}
        <label className="inline-select">
          {loc.kind === "slot" ? "Move / swap to slot" : "Assign to slot"}
          <select
            value={moveTarget}
            onChange={(e) => {
              const slotId = e.target.value;
              setMoveTarget("");
              if (!slotId) return;
              act({ type: "assign", athleteId: id, slotId });
              setPlacing(null);
              setSel({ kind: "slot", slotId });
            }}
          >
            <option value="">Choose…</option>
            {slots
              .filter((s) => !(loc.kind === "slot" && loc.slotId === s.id))
              .map((s) => {
                const occ = draft.slots[s.id];
                return (
                  <option key={s.id} value={s.id}>
                    {s.label} · {ROLE_NAMES[s.role]}
                    {occ ? ` (swap with ${identityFor(occ).label})` : " (empty)"}
                  </option>
                );
              })}
          </select>
        </label>
        {loc.kind !== "bench" && (
          <button className="button ghost small" onClick={() => act({ type: "bench", athleteId: id })}>
            <Shirt size={15} aria-hidden="true" /> Move to bench
          </button>
        )}
        {loc.kind !== "pool" && (
          <button
            className="button ghost small"
            onClick={() => {
              act({ type: "unassign", athleteId: id });
              setPlacing(null);
            }}
          >
            Return to pool
          </button>
        )}
        <button className="button ghost small" onClick={() => addCompare(id)}>
          <Columns2 size={15} aria-hidden="true" /> Compare
        </button>
        <button className="button ghost small" onClick={() => onProfile(id)}>
          <UserRound size={15} aria-hidden="true" /> Open profile
        </button>
      </div>
    );
  };

  const drawer = (
    <aside className="tactics-drawer" aria-label="Selected slot or player" aria-live="polite">
      {!sel ? (
        <div className="drawer-empty">
          <Info size={22} aria-hidden="true" />
          <h3>Select a slot or a player</h3>
          <p>
            Tap a slot on the pitch, or a player in the bench / squad pool, then choose a slot. Everything also works from the XI list
            and the slot menus below — no dragging required.
          </p>
        </div>
      ) : selAthlete ? (
        <div className="drawer-body">
          <div className="drawer-head">
            <PlayerAvatar athleteId={selAthlete} size={48} />
            <div>
              <h3>{identityFor(selAthlete).label}</h3>
              <CopyId id={selAthlete} />
            </div>
            <button className="icon-button" aria-label="Close selection" onClick={() => { setSel(null); setPlacing(null); }}>
              <X size={18} aria-hidden="true" />
            </button>
          </div>
          <PlayerFacts athleteId={selAthlete} row={rows.get(selAthlete)} draft={draft} />
          <p className="caption">
            Probability of a self-reported readiness decline in the next 3 days — not injury risk, fitness, selection suitability or
            clearance.
          </p>
          {playerActions(selAthlete)}
          <RoleEditor athleteId={selAthlete} roles={draft.roles[selAthlete]} dispatch={act} />
          {selSlot && (
            <section className="alternatives" aria-labelledby="alt-title">
              <div className="alt-head">
                <h4 id="alt-title">Bench alternatives for {selSlot.label}</h4>
                <label className="checkbox small">
                  <input type="checkbox" checked={roleOnly} onChange={(e) => setRoleOnly(e.target.checked)} />
                  <span>Only staff-marked {selSlot.role}</span>
                </label>
              </div>
              {(() => {
                const cands = benchCandidates(draft, selSlot.role, roleOnly);
                if (!draft.bench.length) return <p className="caption">No bench players yet. Move players to the bench to compare alternatives.</p>;
                if (!cands.length) return <p className="caption">No bench player has the staff-marked role {selSlot.role}. Position data is only what staff enter.</p>;
                return (
                  <ul className="candidate-list">
                    {cands.map((c) => {
                      const r = rows.get(c.athleteId);
                      return (
                        <li key={c.athleteId}>
                          <PlayerAvatar athleteId={c.athleteId} size={26} />
                          <div className="candidate-main">
                            <strong>{identityFor(c.athleteId).label}</strong>
                            <small>
                              Listed because: on bench #{draft.bench.indexOf(c.athleteId) + 1}
                              {c.roleMatch === true ? ` · staff-marked ${selSlot.role}` : c.roleMatch === false ? ` · staff roles ${draft.roles[c.athleteId]?.join(", ")}` : " · position data not supplied"}
                            </small>
                            <small>
                              {r ? <Badge status={r.status} /> : null} <ProbabilityText r={r} /> · {reportAge(r)}
                            </small>
                          </div>
                          <div className="candidate-actions">
                            <button className="button ghost small" onClick={() => act({ type: "assign", athleteId: c.athleteId, slotId: selSlot.id })}>
                              <ArrowLeftRight size={14} aria-hidden="true" /> Swap in
                            </button>
                            <button className="button ghost small" onClick={() => { addCompare(selAthlete); addCompare(c.athleteId); }}>
                              Compare
                            </button>
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                );
              })()}
              <p className="caption">Order = staff bench order. Monitoring status is shown as context only; no one is ranked, recommended or excluded by risk.</p>
            </section>
          )}
        </div>
      ) : selSlot ? (
        <div className="drawer-body">
          <div className="drawer-head">
            <span className="slot-badge">{selSlot.label}</span>
            <div>
              <h3>Empty slot · {ROLE_NAMES[selSlot.role]}</h3>
              <p className="caption">Planning slot in {draft.formation}. Choose any eligible roster member.</p>
            </div>
            <button className="icon-button" aria-label="Close selection" onClick={() => setSel(null)}>
              <X size={18} aria-hidden="true" />
            </button>
          </div>
          <label className="checkbox small">
            <input type="checkbox" checked={roleOnly} onChange={(e) => setRoleOnly(e.target.checked)} />
            <span>Only players staff-marked {selSlot.role}</span>
          </label>
          <ul className="candidate-list">
            {[...draft.bench, ...draft.unplaced, ...roster.filter((id) => locate(draft, id).kind === "pool").sort(byAlias)]
              .filter((id) => !roleOnly || draft.roles[id]?.includes(selSlot.role))
              .map((id) => {
                const r = rows.get(id);
                const l = locate(draft, id);
                const roles = draft.roles[id];
                return (
                  <li key={id}>
                    <PlayerAvatar athleteId={id} size={26} />
                    <div className="candidate-main">
                      <strong>{identityFor(id).label}</strong>
                      <small>
                        {l.kind === "bench" ? `Bench #${l.index + 1}` : l.kind === "unplaced" ? "Needs slot" : "Squad pool"} ·{" "}
                        {roles ? `staff roles ${roles.join(", ")}` : "position data not supplied"}
                      </small>
                      <small>
                        {r ? <Badge status={r.status} /> : null} <ProbabilityText r={r} />
                      </small>
                    </div>
                    <div className="candidate-actions">
                      <button className="button ghost small" onClick={() => act({ type: "assign", athleteId: id, slotId: selSlot.id })}>
                        Assign
                      </button>
                    </div>
                  </li>
                );
              })}
          </ul>
        </div>
      ) : null}
    </aside>
  );

  return (
    <div className="tactics">
      <div className="draft-strip">
        <span className="chip draft">Staff draft</span>
        <span className="chip local">{persistent ? "Local draft · this browser only" : "Unsaved · storage unavailable"}</span>
        <span>
          {team.replace("Team", "Team ")} · cutoff {date} · {human(squad.mode)}
        </span>
        <span className="xi-count" aria-live="polite">
          <b>{filled}</b>/11 slots planned · <b>{draft.bench.length}</b> bench
          {draft.unplaced.length ? ` · ${draft.unplaced.length} need a slot` : ""}
        </span>
      </div>
      {load?.notice && (
        <div className="notice amber" role="status">
          <Info size={18} aria-hidden="true" />
          <p>{load.notice}</p>
        </div>
      )}
      <div ref={boardRef} className={`board ${expanded ? "expanded" : ""}`}>
        <div className="board-toolbar" role="toolbar" aria-label="Tactics board controls">
          <label className="inline-select">
            Formation
            <select
              value={draft.formation}
              onChange={(e) => {
                act({ type: "formation", formation: e.target.value as FormationId });
                setSel(null);
              }}
            >
              {FORMATION_IDS.map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </label>
          <div className="segmented" role="group" aria-label="Pitch view">
            <button aria-pressed={view === "2d"} onClick={() => switchView("2d")}>
              2D
            </button>
            <button
              aria-pressed={view === "3d"}
              disabled={!canWebgl}
              title={canWebgl ? "3D tactics view" : "WebGL unavailable in this browser"}
              onClick={() => switchView("3d")}
            >
              <Box size={14} aria-hidden="true" /> 3D
            </button>
          </div>
          <button className="button ghost small" onClick={() => act({ type: "undo" })} disabled={!state.past.length}>
            <Undo2 size={15} aria-hidden="true" /> Undo
          </button>
          <button className="button ghost small" onClick={() => setConfirmReset(true)}>
            <RotateCcw size={15} aria-hidden="true" /> Reset draft
          </button>
          <button className="button ghost small" onClick={toggleExpand} aria-pressed={expanded}>
            {expanded ? <Minimize2 size={15} aria-hidden="true" /> : <Maximize2 size={15} aria-hidden="true" />}
            {expanded ? "Exit expanded" : "Expand board"}
          </button>
        </div>
        {viewNote && (
          <p className="view-note">
            <Info size={15} aria-hidden="true" /> {viewNote}
          </p>
        )}
        {placing && (
          <div className="placing-banner" role="status">
            <Hand size={16} aria-hidden="true" /> Placing <b>{identityFor(placing).label}</b> — choose a slot on the pitch or in the XI list.
            <button className="button ghost small" onClick={() => setPlacing(null)}>
              Cancel (Esc)
            </button>
          </div>
        )}
        <div className="board-grid">
          <div className="pitch-col">
            {view === "3d" && canWebgl ? (
              <Boundary3D
                onError={() => {
                  setView("2d");
                  setViewNote("The 3D view failed to start, so the 2D board is shown. All controls still work.");
                }}
              >
                <Suspense fallback={<div className="pitch-loading" role="status">Loading 3D pitch… the XI list below is already usable.</div>}>
                  <div className="pitch3d-shell">
                    <Pitch3D
                      slots={slots}
                      draft={draft}
                      rows={rows}
                      selectedSlot={sel?.kind === "slot" ? sel.slotId : null}
                      placing={placing}
                      onSlot={selectSlot}
                      reduced={reduced}
                      gesturesEnabled={gestures}
                      cameraRef={cameraRef}
                      onContextLost={() => {
                        setView("2d");
                        setViewNote("The graphics context was lost, so the board switched to 2D. Your draft is unchanged.");
                      }}
                    />
                    <div className="camera-bar" role="group" aria-label="3D camera">
                      <button className="icon-button" aria-label="Zoom in" onClick={() => cameraRef.current?.zoom(0.8)}><ZoomIn size={17} aria-hidden="true" /></button>
                      <button className="icon-button" aria-label="Zoom out" onClick={() => cameraRef.current?.zoom(1.25)}><ZoomOut size={17} aria-hidden="true" /></button>
                      <button className="icon-button" aria-label="Rotate left" onClick={() => cameraRef.current?.rotate(-0.35)}><RotateCcw size={17} aria-hidden="true" /></button>
                      <button className="icon-button" aria-label="Rotate right" onClick={() => cameraRef.current?.rotate(0.35)}><RotateCw size={17} aria-hidden="true" /></button>
                      <button className="icon-button" aria-label="Tilt view" onClick={() => cameraRef.current?.tilt(0.25)}><MoveVertical size={17} aria-hidden="true" /></button>
                      <button className="icon-button" aria-label="Focus selected slot" disabled={sel?.kind !== "slot"} onClick={() => sel?.kind === "slot" && cameraRef.current?.focus(sel.slotId)}><Crosshair size={17} aria-hidden="true" /></button>
                      <button className="icon-button" aria-label="Reset camera" onClick={() => cameraRef.current?.reset()}><Expand size={17} aria-hidden="true" /></button>
                      <button
                        className="icon-button"
                        aria-label={gestures ? "Lock camera gestures (allow page scroll)" : "Unlock camera gestures"}
                        aria-pressed={!gestures}
                        onClick={() => setGestures((g) => !g)}
                      >
                        <Lock size={17} aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                </Suspense>
              </Boundary3D>
            ) : (
              <Pitch2D
                slots={slots}
                draft={draft}
                rows={rows}
                selectedSlot={sel?.kind === "slot" ? sel.slotId : null}
                placing={placing}
                onSlot={selectSlot}
                onDropAthlete={(athleteId, slotId) => {
                  act({ type: "assign", athleteId, slotId });
                  setPlacing(null);
                }}
              />
            )}
            <p className="caption pitch-caption">
              Schematic planning board. Positions are tactical planning coordinates, not GPS or observed match positions. Jerseys are
              illustrative avatars.
            </p>
          </div>
          {drawer}
        </div>
      </div>
      {state.message && (
        <div className="toast" role="status" aria-live="polite">
          {state.message}
          <button className="icon-button" aria-label="Dismiss message" onClick={() => act({ type: "clearMessage" })}>
            <X size={15} aria-hidden="true" />
          </button>
        </div>
      )}
      {draft.unplaced.length > 0 && (
        <section className="panel reconcile" aria-labelledby="reconcile-title">
          <div className="panel-head">
            <div>
              <h2 id="reconcile-title">Resolve after formation change</h2>
              <p>These planned slots do not exist in {draft.formation}. Choose a slot or bench each player — nothing was reassigned automatically.</p>
            </div>
          </div>
          <ul className="match-sheet">
            {draft.unplaced.map((id) => (
              <li key={id} className="sheet-card">
                <PlayerAvatar athleteId={id} size={32} />
                <PlayerName athleteId={id} compact />
                {playerActions(id)}
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="sheet-grid">
        <section className="panel" aria-labelledby="xi-title">
          <div className="panel-head">
            <div>
              <h2 id="xi-title">Proposed XI · staff draft</h2>
              <p>Synchronized list of all 11 planned slots — the keyboard / screen-reader view of the pitch.</p>
            </div>
          </div>
          <div className="table-wrap">
            <table className="xi-table">
              <thead>
                <tr>
                  <th>Slot</th>
                  <th>Player</th>
                  <th>Monitoring</th>
                  <th>3-day decline</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {slots.map((s) => {
                  const id = draft.slots[s.id];
                  const r = id ? rows.get(id) : undefined;
                  return (
                    <tr key={s.id} className={sel?.kind === "slot" && sel.slotId === s.id ? "selected-row" : ""}>
                      <td>
                        <SlotToken slot={s} athleteId={null} selected={false} placing={false} readOnly style={{ position: "static" }} />
                        <span className="sr-only">{ROLE_NAMES[s.role]}</span>
                      </td>
                      <td>{id ? <PlayerName athleteId={id} /> : <span className="muted">Unassigned</span>}</td>
                      <td>{r ? <Badge status={r.status} /> : "—"}</td>
                      <td>{id ? <ProbabilityText r={r} /> : "—"}</td>
                      <td>
                        <button
                          className={`button small ${placing ? "primary" : "ghost"}`}
                          onClick={() => selectSlot(s.id)}
                          aria-label={placing ? `Place ${identityFor(placing).label} in ${s.label}` : `Select slot ${s.label}`}
                        >
                          {placing ? "Place here" : id ? "Details" : "Fill slot"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {filled === 0 && <p className="caption">No XI drafted yet. Eleven empty slots are a valid state; nothing is auto-selected.</p>}
        </section>
        <section
          className="panel bench"
          aria-labelledby="bench-title"
          onDragOver={(e) => e.dataTransfer.types.includes("text/athlete-id") && e.preventDefault()}
          onDrop={(e) => {
            const id = e.dataTransfer.getData("text/athlete-id");
            if (id) act({ type: "bench", athleteId: id });
          }}
        >
          <div className="panel-head">
            <div>
              <h2 id="bench-title">Bench</h2>
              <p>Staff order (top = first). In roster ≠ score available ≠ match eligibility.</p>
            </div>
          </div>
          {draft.bench.length ? (
            <ol className="match-sheet">
              {draft.bench.map((id, i) => {
                const r = rows.get(id);
                const active = sel?.kind === "athlete" && sel.athleteId === id;
                return (
                  <li key={id} className={`sheet-card ${active ? "active" : ""}`} draggable onDragStart={(e) => e.dataTransfer.setData("text/athlete-id", id)}>
                    <span className="sheet-num">{i + 1}</span>
                    <button className="sheet-main" onClick={() => selectAthlete(id)} aria-pressed={active}>
                      <PlayerAvatar athleteId={id} size={30} />
                      <span>
                        <strong>{identityFor(id).label}</strong>
                        <small>
                          {draft.roles[id]?.join(", ") || "Position data not supplied"} · {reportAge(r)}
                        </small>
                      </span>
                    </button>
                    {r && <Badge status={r.status} />}
                    <span className="sheet-order">
                      <button className="icon-button small" aria-label={`Move ${identityFor(id).label} up the bench`} disabled={i === 0} onClick={() => act({ type: "benchMove", athleteId: id, delta: -1 })}>
                        <ArrowUp size={14} aria-hidden="true" />
                      </button>
                      <button className="icon-button small" aria-label={`Move ${identityFor(id).label} down the bench`} disabled={i === draft.bench.length - 1} onClick={() => act({ type: "benchMove", athleteId: id, delta: 1 })}>
                        <ArrowDown size={14} aria-hidden="true" />
                      </button>
                    </span>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="caption">Bench is empty. Use “Move to bench” on any player.</p>
          )}
        </section>
      </div>
      <section
        className="panel"
        aria-labelledby="pool-title"
        onDragOver={(e) => e.dataTransfer.types.includes("text/athlete-id") && e.preventDefault()}
        onDrop={(e) => {
          const id = e.dataTransfer.getData("text/athlete-id");
          if (id && locate(draft, id).kind !== "pool") act({ type: "unassign", athleteId: id });
        }}
      >
        <div className="panel-head">
          <div>
            <h2 id="pool-title">Squad pool</h2>
            <p>
              Every roster member at this cutoff not yet in the draft ({pool.length} shown). Sorted by shirt number — never by risk. All statuses
              remain selectable.
            </p>
          </div>
          <label className="search">
            <input aria-label="Search squad pool" placeholder="Search name, #number or ID" value={poolQuery} onChange={(e) => setPoolQuery(e.target.value)} />
          </label>
        </div>
        {pool.length ? (
          <ul className="pool-grid">
            {pool.map((id) => {
              const r = rows.get(id);
              const active = sel?.kind === "athlete" && sel.athleteId === id;
              return (
                <li key={id}>
                  <button
                    className={`player-card ${active ? "active" : ""}`}
                    onClick={() => selectAthlete(id)}
                    aria-pressed={active}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData("text/athlete-id", id)}
                  >
                    <PlayerAvatar athleteId={id} size={36} />
                    <span className="player-card-text">
                      <strong>{identityFor(id).label}</strong>
                      <small className="mono">{short(id)}</small>
                      {r && <Badge status={r.status} />}
                      <small>
                        <ProbabilityText r={r} />
                      </small>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="caption">{poolQuery ? "No pool players match." : `All ${roster.length} roster members are placed in the draft.`}</p>
        )}
        {roster.length < 11 && (
          <p className="notice amber">
            Only {roster.length} roster members have records at this cutoff, so at most {roster.length} slots can be filled. Players are never
            borrowed from another team or date.
          </p>
        )}
      </section>
      {compare.length > 0 && <Compare ids={compare} rows={rows} draft={draft} onClose={() => setCompare([])} />}
      <div className="context-strip pending-note">
        <Info size={18} aria-hidden="true" />
        <span>
          <b>Best-XI optimization and health-based substitute recommendations are pending.</b> They need validated role / performance and
          availability inputs plus mentor-approved criteria. This board supports staff discussion; it does not select, rank or clear players.
          Drafts are stored only in this browser (team · cutoff · mode), contain references only, and are never used as model inputs.
        </span>
      </div>
      <ResetDialog
        open={confirmReset}
        onCancel={() => setConfirmReset(false)}
        onConfirm={() => {
          act({ type: "reset" });
          setConfirmReset(false);
          setSel(null);
          setPlacing(null);
        }}
      />
    </div>
  );
}

/** Read-only overview card: the saved draft for this scope, linking to the full board. */
export function TacticsPreview({ squad, team, date, onOpen }: { squad: Squad; team: string; date: string; onOpen: () => void }) {
  const roster = useMemo(() => squad.rows.map((r) => r.athlete_id), [squad]);
  const rows = useMemo(() => new Map(squad.rows.map((r) => [r.athlete_id, r])), [squad]);
  const scope = useMemo(() => ({ team, asOf: date, mode: squad.mode }), [team, date, squad.mode]);
  const { ready, state } = useLineup(scope, roster);
  const d = state.draft;
  return (
    <section className="panel tactics-preview" aria-labelledby="tp-title">
      <div className="panel-head">
        <div>
          <h2 id="tp-title">Tactics board</h2>
          <p>
            Staff draft for this cutoff · {ready ? `${xiCount(d)}/11 slots planned · ${d.bench.length} bench · ${d.formation}` : "loading…"}
          </p>
        </div>
        <button className="button primary small" onClick={onOpen}>
          Open tactics board
        </button>
      </div>
      <div className="preview-grid">
        <Pitch2D slots={slotsFor(d.formation)} draft={d} rows={rows} selectedSlot={null} placing={null} onSlot={() => {}} readOnly compact />
        <p className="caption">
          Interactive 2D / 3D planning board with bench, comparison and undo. Planning coordinates only; never auto-filled from model scores.
        </p>
      </div>
    </section>
  );
}
