import { useEffect, useRef, useState } from "react";
import { JerseyMark } from "../player/PlayerAvatar";
import { identityFor } from "../../adapters/players";
import { ROLE_NAMES } from "../../features/lineup/types";
import type { LineupDraft, Slot } from "../../features/lineup/types";
import type { Prediction } from "../../types";
import { statusNames } from "../../lib/format";

// Regulation-proportion markings in metres (105 × 68), drawn attacking left → right.
export function PitchMarkings({ vertical }: { vertical: boolean }) {
  const stripes = Array.from({ length: 12 }, (_, i) => i);
  const L = 105;
  const W = 68;
  const c = W / 2;
  const arcDy = Math.sqrt(9.15 ** 2 - 5.5 ** 2);
  return (
    <svg
      className="pitch-svg"
      viewBox={vertical ? "-3 -3 74 111" : "-3 -3 111 74"}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <g transform={vertical ? "matrix(0,-1,1,0,0,105)" : undefined}>
        <rect x={-3} y={-3} width={L + 6} height={W + 6} fill="var(--turf)" />
        {stripes.map((i) => (
          <rect key={i} x={(i * L) / 12} y={0} width={L / 12} height={W} fill={i % 2 ? "var(--turf)" : "var(--turf-2)"} />
        ))}
        <g fill="none" stroke="var(--pitch-line)" strokeWidth={0.32} opacity={0.92}>
          <rect x={0} y={0} width={L} height={W} />
          <line x1={L / 2} y1={0} x2={L / 2} y2={W} />
          <circle cx={L / 2} cy={c} r={9.15} />
          {[0, 1].map((side) => {
            const s = (x: number) => (side ? L - x : x);
            return (
              <g key={side}>
                <path d={`M${s(0)},${c - 20.16} H${s(16.5)} V${c + 20.16} H${s(0)}`} />
                <path d={`M${s(0)},${c - 9.16} H${s(5.5)} V${c + 9.16} H${s(0)}`} />
                <path d={`M${s(16.5)},${c - arcDy} A9.15 9.15 0 0 ${side ? 0 : 1} ${s(16.5)},${c + arcDy}`} />
                <rect x={side ? L : -2} y={c - 3.66} width={2} height={7.32} strokeWidth={0.4} />
                <path d={`M${s(0)},1 A1 1 0 0 ${side ? 0 : 1} ${s(1)},0`} />
                <path d={`M${s(1)},${W} A1 1 0 0 ${side ? 0 : 1} ${s(0)},${W - 1}`} />
              </g>
            );
          })}
        </g>
        <g fill="var(--pitch-line)">
          <circle cx={L / 2} cy={c} r={0.4} />
          <circle cx={11} cy={c} r={0.35} />
          <circle cx={L - 11} cy={c} r={0.35} />
        </g>
      </g>
    </svg>
  );
}

/** Position (percent) of a normalized slot on screen. Planning coordinates only. */
export function slotPos(slot: Pick<Slot, "x" | "y">, vertical: boolean) {
  // 3m padding each side is included in the viewBox: map 0..1 into the inner pitch box.
  if (vertical) return { left: ((3 + slot.x * 68) / 74) * 100, top: ((3 + (1 - slot.y) * 105) / 111) * 100 };
  return { left: ((3 + slot.y * 105) / 111) * 100, top: ((3 + slot.x * 68) / 74) * 100 };
}

export function useNarrow(ref: React.RefObject<HTMLElement | null>, px = 620) {
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setNarrow(e.contentRect.width < px));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref, px]);
  return narrow;
}

export interface PitchProps {
  slots: Slot[];
  draft: LineupDraft;
  rows: Map<string, Prediction>;
  selectedSlot: string | null;
  placing: string | null;
  onSlot: (slotId: string) => void;
  onDropAthlete?: (athleteId: string, slotId: string) => void;
  readOnly?: boolean;
  compact?: boolean;
}

export function SlotToken({
  slot,
  athleteId,
  row,
  selected,
  placing,
  onClick,
  onDropAthlete,
  readOnly,
  style,
  tabIndex,
  hidden,
}: {
  slot: Slot;
  athleteId: string | null;
  row?: Prediction;
  selected: boolean;
  placing: boolean;
  onClick?: () => void;
  onDropAthlete?: (athleteId: string, slotId: string) => void;
  readOnly?: boolean;
  style?: React.CSSProperties;
  tabIndex?: number;
  hidden?: boolean;
}) {
  const [over, setOver] = useState(false);
  const p = athleteId ? identityFor(athleteId) : null;
  const label = p
    ? `${slot.label}: ${p.label}${row ? `, ${statusNames[row.status]}` : ""}${selected ? ", selected" : ""}`
    : `${slot.label} (${ROLE_NAMES[slot.role]}): empty slot${placing ? ", press to place selected player here" : ""}${selected ? ", selected" : ""}`;
  const cls = `slot-token ${athleteId ? "filled" : "empty"} ${selected ? "selected" : ""} ${placing ? "placing" : ""} ${over ? "drop-over" : ""}`;
  const body = (
    <>
      <span className="token-disc">
        {p ? <JerseyMark identity={p} size={30} /> : <span className="token-role">{slot.label}</span>}
        {row && <span className={`token-status ${row.status.toLowerCase()}`} aria-hidden="true" />}
      </span>
      <span className="token-label">
        {p ? (
          <>
            <b>{p.alias}</b>
            <small>{slot.label}</small>
          </>
        ) : (
          <small>{placing ? "Place here" : "Empty"}</small>
        )}
      </span>
    </>
  );
  if (readOnly)
    return (
      <span className={cls} style={style} title={label}>
        {body}
      </span>
    );
  return (
    <button
      type="button"
      className={cls}
      style={style}
      aria-label={label}
      aria-pressed={selected}
      tabIndex={tabIndex}
      aria-hidden={hidden || undefined}
      onClick={onClick}
      draggable={!!athleteId}
      onDragStart={(e) => athleteId && e.dataTransfer.setData("text/athlete-id", athleteId)}
      onDragOver={(e) => {
        if (onDropAthlete && e.dataTransfer.types.includes("text/athlete-id")) {
          e.preventDefault();
          setOver(true);
        }
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        setOver(false);
        const id = e.dataTransfer.getData("text/athlete-id");
        if (id && onDropAthlete) {
          e.preventDefault();
          onDropAthlete(id, slot.id);
        }
      }}
    >
      {body}
    </button>
  );
}

export function Pitch2D({ slots, draft, rows, selectedSlot, placing, onSlot, onDropAthlete, readOnly, compact }: PitchProps) {
  const ref = useRef<HTMLDivElement>(null);
  const narrow = useNarrow(ref);
  // Narrow interactive boards turn vertical for bigger touch targets; the compact preview stays horizontal.
  const vertical = narrow && !compact;
  return (
    <div ref={ref} className={`pitch-2d ${vertical ? "vertical" : "horizontal"} ${compact ? "compact" : ""}`}>
      <div className="pitch-surface" style={{ aspectRatio: vertical ? "74 / 111" : "111 / 74" }}>
        <PitchMarkings vertical={vertical} />
        <span className="attack-dir" aria-hidden="true">
          {vertical ? "Attacking ↑" : "Attacking →"}
        </span>
        {slots.map((s) => {
          const pos = slotPos(s, vertical);
          const id = draft.slots[s.id] ?? null;
          return (
            <SlotToken
              key={s.id}
              slot={s}
              athleteId={id}
              row={id ? rows.get(id) : undefined}
              selected={selectedSlot === s.id}
              placing={!!placing}
              onClick={() => onSlot(s.id)}
              onDropAthlete={onDropAthlete}
              readOnly={readOnly}
              style={{ left: `${pos.left}%`, top: `${pos.top}%` }}
            />
          );
        })}
      </div>
    </div>
  );
}
