// Graphics capability + view preference. 2D never depends on any of this succeeding.
export type PitchView = "2d" | "3d";
const PREF_KEY = "athleteguard.pitchView";

export function webglAvailable(): boolean {
  try {
    const c = document.createElement("canvas");
    const gl = (c.getContext("webgl2") || c.getContext("webgl")) as WebGLRenderingContext | null;
    const ok = !!gl;
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
    return ok;
  } catch {
    return false;
  }
}
export function prefersReducedMotion(): boolean {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
}
/** Heuristic only: very low core/memory counts default to 2D (user can still switch). */
export function lowCapability(): boolean {
  const n = navigator as Navigator & { deviceMemory?: number };
  return (n.hardwareConcurrency != null && n.hardwareConcurrency <= 2) || (n.deviceMemory != null && n.deviceMemory <= 2);
}
export function readViewPref(): PitchView | null {
  try {
    const v = localStorage.getItem(PREF_KEY);
    return v === "2d" || v === "3d" ? v : null;
  } catch {
    return null;
  }
}
export function writeViewPref(v: PitchView) {
  try {
    localStorage.setItem(PREF_KEY, v);
  } catch {
    /* storage unavailable: preference lasts for this session only */
  }
}
export function initialView(): { view: PitchView; reason: string | null } {
  if (!webglAvailable()) return { view: "2d", reason: "3D is unavailable because WebGL could not start in this browser. The 2D board has every control." };
  const pref = readViewPref();
  if (pref) return { view: pref, reason: null };
  if (prefersReducedMotion()) return { view: "2d", reason: "2D chosen because your system requests reduced motion. 3D is available with camera animation disabled." };
  if (lowCapability()) return { view: "2d", reason: "2D chosen for this device's limited graphics resources. 3D can be enabled." };
  return { view: "3d", reason: null };
}
