// Lazy-loaded 3D tactics pitch. Schematic only: procedural turf, low-poly pawns, no remote assets.
// Semantic state (assignments, selection) comes from the same lineup reducer as the 2D board.
import { useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import type { Ref } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { identityFor } from "../../adapters/players";
import { statusNames } from "../../lib/format";
import { color } from "../../design/tokens";
import type { LineupDraft, Slot } from "../../features/lineup/types";
import type { Prediction } from "../../types";

const L = 105;
const W = 68;
export const worldOf = (s: Pick<Slot, "x" | "y">) => new THREE.Vector3((s.y - 0.5) * L, 0, (s.x - 0.5) * W);
const HOME_POS = new THREE.Vector3(0, 66, 74);
const HOME_TARGET = new THREE.Vector3(0, 0, 2);

export interface CameraApi {
  reset(): void;
  zoom(factor: number): void;
  rotate(rad: number): void;
  tilt(rad: number): void;
  focus(slotId: string | null): void;
}

// ---------- shared resources (created once, reused by every token) ----------
let shared: ReturnType<typeof makeShared> | null = null;
function makeShared() {
  const turf = makeTurfTexture();
  return {
    turf,
    ground: new THREE.PlaneGeometry(L + 8, W + 8),
    base: new THREE.CylinderGeometry(1.7, 1.8, 0.3, 28),
    body: new THREE.CylinderGeometry(0.95, 1.3, 2.6, 18),
    shoulders: new THREE.CapsuleGeometry(0.62, 1.5, 4, 10),
    head: new THREE.SphereGeometry(0.72, 18, 12),
    ring: new THREE.RingGeometry(2.05, 2.55, 40),
    emptyRing: new THREE.RingGeometry(1.35, 1.75, 36),
    post: new THREE.CylinderGeometry(0.12, 0.12, 2.44, 8),
    bar: new THREE.CylinderGeometry(0.12, 0.12, 7.32, 8),
    mats: {
      ground: new THREE.MeshStandardMaterial({ map: turf, roughness: 0.95 }),
      baseWhite: new THREE.MeshStandardMaterial({ color: "#F3F8EB", roughness: 0.6 }),
      head: new THREE.MeshStandardMaterial({ color: "#D9E2EC", roughness: 0.55 }),
      ring: new THREE.MeshBasicMaterial({ color: color.lime, side: THREE.DoubleSide }),
      hover: new THREE.MeshBasicMaterial({ color: "#FFFFFF", side: THREE.DoubleSide, transparent: true, opacity: 0.7 }),
      empty: new THREE.MeshBasicMaterial({ color: "#F3F8EB", side: THREE.DoubleSide, transparent: true, opacity: 0.75 }),
      emptyPlacing: new THREE.MeshBasicMaterial({ color: color.lime, side: THREE.DoubleSide }),
      goal: new THREE.MeshStandardMaterial({ color: "#FFFFFF", roughness: 0.4 }),
      net: new THREE.MeshBasicMaterial({ color: "#FFFFFF", wireframe: true, transparent: true, opacity: 0.35 }),
    },
    kit: new Map<string, THREE.MeshStandardMaterial>(),
  };
}
function res() {
  return (shared ??= makeShared());
}
function kitMaterial(hex: string) {
  const r = res();
  let m = r.kit.get(hex);
  if (!m) r.kit.set(hex, (m = new THREE.MeshStandardMaterial({ color: hex, roughness: 0.7 })));
  return m;
}
/** Dispose GPU resources when the last 3D board unmounts (e.g. switching to 2D). */
function disposeShared() {
  if (!shared) return;
  const s = shared;
  shared = null;
  s.turf.dispose();
  [s.ground, s.base, s.body, s.shoulders, s.head, s.ring, s.emptyRing, s.post, s.bar].forEach((g) => g.dispose());
  Object.values(s.mats).forEach((m) => m.dispose());
  s.kit.forEach((m) => m.dispose());
}

function makeTurfTexture() {
  const px = 18; // pixels per metre
  const pad = 4;
  const c = document.createElement("canvas");
  c.width = (L + pad * 2) * px;
  c.height = (W + pad * 2) * px;
  const g = c.getContext("2d")!;
  g.fillStyle = color.turf;
  g.fillRect(0, 0, c.width, c.height);
  for (let i = 0; i < 12; i++) {
    g.fillStyle = i % 2 ? color.turf : color.turf2;
    g.fillRect((pad + (i * L) / 12) * px, pad * px, (L / 12) * px, W * px);
  }
  g.strokeStyle = color.line;
  g.lineWidth = 0.22 * px;
  const X = (m: number) => (pad + m) * px;
  const Y = (m: number) => (pad + m) * px;
  const cy = W / 2;
  g.strokeRect(X(0), Y(0), L * px, W * px);
  g.beginPath();
  g.moveTo(X(L / 2), Y(0));
  g.lineTo(X(L / 2), Y(W));
  g.stroke();
  g.beginPath();
  g.arc(X(L / 2), Y(cy), 9.15 * px, 0, Math.PI * 2);
  g.stroke();
  const ang = Math.acos(5.5 / 9.15);
  for (const side of [0, 1]) {
    const s = (m: number) => (side ? L - m : m);
    const dir = side ? -1 : 1;
    g.strokeRect(Math.min(X(s(0)), X(s(16.5))), Y(cy - 20.16), 16.5 * px, 40.32 * px);
    g.strokeRect(Math.min(X(s(0)), X(s(5.5))), Y(cy - 9.16), 5.5 * px, 18.32 * px);
    g.beginPath();
    if (dir > 0) g.arc(X(11), Y(cy), 9.15 * px, -ang, ang);
    else g.arc(X(L - 11), Y(cy), 9.15 * px, Math.PI - ang, Math.PI + ang);
    g.stroke();
    g.fillStyle = color.line;
    g.beginPath();
    g.arc(X(s(11)), Y(cy), 0.3 * px, 0, Math.PI * 2);
    g.fill();
  }
  g.beginPath();
  g.arc(X(L / 2), Y(cy), 0.35 * px, 0, Math.PI * 2);
  g.fill();
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

// ---------- scene pieces ----------
function Goal({ side }: { side: 0 | 1 }) {
  const r = res();
  const x = side ? L / 2 : -L / 2;
  const back = side ? 1.6 : -1.6;
  return (
    <group position={[x, 0, 0]}>
      <mesh geometry={r.post} material={r.mats.goal} position={[0, 1.22, -3.66]} />
      <mesh geometry={r.post} material={r.mats.goal} position={[0, 1.22, 3.66]} />
      <mesh geometry={r.bar} material={r.mats.goal} position={[0, 2.44, 0]} rotation={[Math.PI / 2, 0, 0]} />
      <mesh material={r.mats.net} position={[back / 2, 1.22, 0]}>
        <boxGeometry args={[1.6, 2.44, 7.32, 2, 4, 8]} />
      </mesh>
    </group>
  );
}

function Token({
  slot,
  athleteId,
  selected,
  hovered,
  placing,
  onSelect,
  onHover,
}: {
  slot: Slot;
  athleteId: string | null;
  selected: boolean;
  hovered: boolean;
  placing: boolean;
  onSelect: (id: string) => void;
  onHover: (id: string | null) => void;
}) {
  const r = res();
  const p = worldOf(slot);
  const click = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    if (e.delta > 6) return; // was an orbit drag, not a click
    onSelect(slot.id);
  };
  const handlers = {
    onClick: click,
    onPointerOver: (e: ThreeEvent<PointerEvent>) => {
      e.stopPropagation();
      onHover(slot.id);
    },
    onPointerOut: () => onHover(null),
  };
  const ringY = 0.06;
  if (!athleteId)
    return (
      <group position={p}>
        <mesh
          geometry={r.emptyRing}
          material={placing ? r.mats.emptyPlacing : r.mats.empty}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[0, ringY, 0]}
          {...handlers}
        />
        {/* invisible larger hit area */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, ringY, 0]} visible={false} {...handlers}>
          <circleGeometry args={[2.6, 16]} />
        </mesh>
        {(selected || hovered) && (
          <mesh geometry={r.ring} material={selected ? r.mats.ring : r.mats.hover} rotation={[-Math.PI / 2, 0, 0]} position={[0, ringY + 0.01, 0]} />
        )}
      </group>
    );
  const kit = identityFor(athleteId).kit;
  const lift = selected ? 0.5 : hovered ? 0.25 : 0;
  return (
    <group position={p}>
      {(selected || hovered) && (
        <mesh geometry={r.ring} material={selected ? r.mats.ring : r.mats.hover} rotation={[-Math.PI / 2, 0, 0]} position={[0, ringY, 0]} />
      )}
      <group position={[0, lift, 0]} {...handlers}>
        <mesh geometry={r.base} material={r.mats.baseWhite} position={[0, 0.15, 0]} />
        <mesh geometry={r.body} material={kitMaterial(kit.base)} position={[0, 1.6, 0]} />
        <mesh geometry={r.shoulders} material={kitMaterial(kit.base)} position={[0, 2.75, 0]} rotation={[0, 0, Math.PI / 2]} />
        <mesh geometry={r.head} material={r.mats.head} position={[0, 3.75, 0]} />
      </group>
    </group>
  );
}

function Controls({ apiRef, reduced, gesturesEnabled }: { apiRef: Ref<CameraApi>; reduced: boolean; gesturesEnabled: boolean }) {
  const { camera, gl, invalidate } = useThree();
  const ctl = useRef<OrbitControls | null>(null);
  const raf = useRef(0);
  useEffect(() => {
    const c = new OrbitControls(camera, gl.domElement);
    c.enablePan = false;
    c.enableDamping = false; // damping needs a continuous frame loop
    c.minDistance = 28;
    c.maxDistance = 150;
    c.minPolarAngle = 0.08;
    c.maxPolarAngle = 1.22;
    c.zoomToCursor = false;
    c.target.copy(HOME_TARGET);
    c.update();
    const onChange = () => invalidate();
    c.addEventListener("change", onChange);
    ctl.current = c;
    return () => {
      cancelAnimationFrame(raf.current);
      c.removeEventListener("change", onChange);
      c.dispose();
    };
  }, [camera, gl, invalidate]);
  useEffect(() => {
    const c = ctl.current;
    if (!c) return;
    c.enabled = gesturesEnabled;
    // When gestures are off, give vertical swipes back to the page so mobile scrolling keeps working.
    gl.domElement.style.touchAction = gesturesEnabled ? "none" : "pan-y";
  }, [gesturesEnabled, gl]);
  const move = (pos: THREE.Vector3, target: THREE.Vector3) => {
    const c = ctl.current;
    if (!c) return;
    cancelAnimationFrame(raf.current);
    if (reduced) {
      camera.position.copy(pos);
      c.target.copy(target);
      c.update();
      invalidate();
      return;
    }
    const p0 = camera.position.clone();
    const t0 = c.target.clone();
    const start = performance.now();
    const step = (now: number) => {
      const k = Math.min(1, (now - start) / 420);
      const e = 1 - Math.pow(1 - k, 3);
      camera.position.lerpVectors(p0, pos, e);
      c.target.lerpVectors(t0, target, e);
      c.update();
      invalidate();
      if (k < 1) raf.current = requestAnimationFrame(step);
    };
    raf.current = requestAnimationFrame(step);
  };
  useImperativeHandle(apiRef, () => ({
    reset: () => move(HOME_POS.clone(), HOME_TARGET.clone()),
    zoom: (f) => {
      const c = ctl.current!;
      const off = camera.position.clone().sub(c.target);
      const d = THREE.MathUtils.clamp(off.length() * f, c.minDistance, c.maxDistance);
      move(c.target.clone().add(off.setLength(d)), c.target.clone());
    },
    rotate: (rad) => {
      const c = ctl.current!;
      const off = camera.position.clone().sub(c.target).applyAxisAngle(new THREE.Vector3(0, 1, 0), rad);
      move(c.target.clone().add(off), c.target.clone());
    },
    tilt: (rad) => {
      const c = ctl.current!;
      const s = new THREE.Spherical().setFromVector3(camera.position.clone().sub(c.target));
      s.phi = THREE.MathUtils.clamp(s.phi + rad, c.minPolarAngle, c.maxPolarAngle);
      move(c.target.clone().add(new THREE.Vector3().setFromSpherical(s)), c.target.clone());
    },
    focus: (slotId) => {
      if (!slotId) return;
      const el = document.querySelector<HTMLElement>(`[data-slot3d="${slotId}"]`);
      const x = Number(el?.dataset.wx);
      const z = Number(el?.dataset.wz);
      if (Number.isNaN(x)) return;
      const c = ctl.current!;
      const target = new THREE.Vector3(x, 0, z);
      const off = camera.position.clone().sub(c.target).setLength(42);
      move(target.clone().add(off), target);
    },
  }));
  return null;
}

/** Writes label positions directly to DOM nodes on rendered frames only (no React state per frame). */
function LabelProjector({ slots, labels }: { slots: Slot[]; labels: React.RefObject<Map<string, HTMLElement>> }) {
  const { camera, size } = useThree();
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    for (const s of slots) {
      const el = labels.current?.get(s.id);
      if (!el) continue;
      v.copy(worldOf(s)).setY(4.9).project(camera);
      const x = (v.x * 0.5 + 0.5) * size.width;
      const y = (-v.y * 0.5 + 0.5) * size.height;
      el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
      const inside = v.z < 1 && x >= 0 && x <= size.width && y >= 0 && y <= size.height;
      el.style.visibility = inside ? "visible" : "hidden";
    }
  });
  return null;
}

function Invalidator({ dep }: { dep: unknown }) {
  const { invalidate } = useThree();
  useEffect(() => invalidate(), [dep, invalidate]);
  return null;
}

export interface Pitch3DProps {
  slots: Slot[];
  draft: LineupDraft;
  rows: Map<string, Prediction>;
  selectedSlot: string | null;
  placing: string | null;
  onSlot: (slotId: string) => void;
  onContextLost: () => void;
  reduced: boolean;
  gesturesEnabled: boolean;
  cameraRef: Ref<CameraApi>;
}

export default function Pitch3D({
  slots,
  draft,
  rows,
  selectedSlot,
  placing,
  onSlot,
  onContextLost,
  reduced,
  gesturesEnabled,
  cameraRef,
}: Pitch3DProps) {
  const wrap = useRef<HTMLDivElement>(null);
  const labels = useRef(new Map<string, HTMLElement>());
  const [hover, setHover] = useState<string | null>(null);
  const [visible, setVisible] = useState(true);
  // Suspend rendering while scrolled offscreen.
  useEffect(() => {
    const el = wrap.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting));
    io.observe(el);
    return () => io.disconnect();
  }, []);
  useEffect(() => () => disposeShared(), []);
  const sig = JSON.stringify([draft.slots, selectedSlot, placing, hover, draft.formation]);
  return (
    <div ref={wrap} className={`pitch-3d ${hover ? "hovering" : ""}`}>
      <Canvas
        frameloop={visible ? "demand" : "never"}
        dpr={[1, 1.5]}
        camera={{ position: HOME_POS.toArray(), fov: 40, near: 1, far: 600 }}
        gl={{ antialias: true, powerPreference: "default", preserveDrawingBuffer: false }}
        onCreated={({ gl }) => {
          gl.setClearColor(new THREE.Color("#0F2A1E"));
          gl.domElement.addEventListener("webglcontextlost", (e) => {
            e.preventDefault();
            onContextLost();
          });
          gl.domElement.setAttribute("aria-hidden", "true");
        }}
        onPointerMissed={() => setHover(null)}
      >
        <ambientLight intensity={1.4} />
        <directionalLight position={[30, 60, 40]} intensity={1.6} />
        <mesh geometry={res().ground} material={res().mats.ground} rotation={[-Math.PI / 2, 0, 0]} />
        <Goal side={0} />
        <Goal side={1} />
        {slots.map((s) => (
          <Token
            key={s.id}
            slot={s}
            athleteId={draft.slots[s.id] ?? null}
            selected={selectedSlot === s.id}
            hovered={hover === s.id}
            placing={!!placing}
            onSelect={onSlot}
            onHover={setHover}
          />
        ))}
        <Controls apiRef={cameraRef} reduced={reduced} gesturesEnabled={gesturesEnabled} />
        <LabelProjector slots={slots} labels={labels} />
        <Invalidator dep={sig} />
      </Canvas>
      <div className="label-layer">
        {slots.map((s) => {
          const id = draft.slots[s.id] ?? null;
          const p = id ? identityFor(id) : null;
          const row = id ? rows.get(id) : undefined;
          const w = worldOf(s);
          return (
            <button
              key={s.id}
              type="button"
              tabIndex={-1}
              aria-hidden="true"
              data-slot3d={s.id}
              data-wx={w.x}
              data-wz={w.z}
              ref={(el) => {
                if (el) labels.current.set(s.id, el);
                else labels.current.delete(s.id);
              }}
              className={`label-3d ${id ? "filled" : "empty"} ${selectedSlot === s.id ? "selected" : ""} ${hover === s.id ? "hover" : ""}`}
              onClick={() => onSlot(s.id)}
              onPointerEnter={() => setHover(s.id)}
              onPointerLeave={() => setHover(null)}
            >
              {p ? (
                <>
                  <b>{p.alias}</b> <span>{s.label}</span>
                  {row && <i className={`token-status inline ${row.status.toLowerCase()}`} title={statusNames[row.status]} />}
                </>
              ) : (
                <span>{s.label}{placing ? " · place" : ""}</span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
