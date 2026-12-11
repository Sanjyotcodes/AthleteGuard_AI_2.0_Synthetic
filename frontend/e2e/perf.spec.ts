import { test, expect } from "@playwright/test";
// Opt-in measurement (PERF=1). Reports numbers; does not claim an FPS target.
test.skip(!process.env.PERF, "PERF not set");
test("3D idle work and selection latency", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("athleteguard.pitchView", "3d");
    const w = window as unknown as { __raf: number };
    w.__raf = 0;
    const orig = window.requestAnimationFrame.bind(window);
    window.requestAnimationFrame = (cb) => {
      w.__raf++;
      return orig(cb);
    };
  });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const t0 = Date.now();
  await page.goto("/#/tactics");
  await expect(page.locator(".pitch-3d canvas")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('.label-3d[data-slot3d="GK"]')).toBeVisible();
  const firstPaint3d = Date.now() - t0;
  await page.waitForTimeout(1500);
  const idle = await page.evaluate(async () => {
    const w = window as unknown as { __raf: number };
    const a = w.__raf;
    await new Promise((r) => setTimeout(r, 3000));
    return w.__raf - a;
  });
  // selection latency: click a 3D label → selected class
  const lat: number[] = [];
  for (const s of ["GK", "ST", "CM", "LB", "RW"]) {
    const start = await page.evaluate(() => performance.now());
    await page.locator(`.label-3d[data-slot3d="${s}"]`).click();
    await expect(page.locator(`.label-3d[data-slot3d="${s}"]`)).toHaveClass(/selected/);
    lat.push((await page.evaluate(() => performance.now())) - start);
  }
  await page.waitForTimeout(800);
  const idleAfter = await page.evaluate(async () => {
    const w = window as unknown as { __raf: number };
    const a = w.__raf;
    await new Promise((r) => setTimeout(r, 3000));
    return w.__raf - a;
  });
  const heap = await page.evaluate(() => (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory?.usedJSHeapSize ?? null);
  const res = await page.evaluate(() =>
    performance
      .getEntriesByType("resource")
      .filter((e) => /\.js$/.test(e.name))
      .map((e) => ({ name: e.name.split("/").pop(), kb: Math.round((e as PerformanceResourceTiming).transferSize / 1024) })),
  );
  console.log(
    "PERF " +
      JSON.stringify({
        navigationTo3dLabelsMs: firstPaint3d,
        rafCallbacksIn3sIdle: idle,
        rafCallbacksIn3sIdleAfterInteraction: idleAfter,
        selectionLatencyMs: lat.map((v) => Math.round(v)),
        usedJSHeapMB: heap ? Math.round(heap / 1048576) : null,
        jsResources: res,
      }),
  );
});
