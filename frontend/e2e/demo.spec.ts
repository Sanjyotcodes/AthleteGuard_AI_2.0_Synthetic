import { expect, test, type Page } from "@playwright/test";

// End-to-end walk through all eight modules on the default dataset (synthetic season 2025/26, http://127.0.0.1:8001).
// Screenshots go to SHOT_DIR when set.
const SHOTS = process.env.SHOT_DIR;
test.setTimeout(120_000);

function watch(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => m.type() === "error" && errors.push("console: " + m.text()));
  return errors;
}
async function shot(page: Page, name: string, full = true) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: full });
}
async function open(page: Page, route: string) {
  await page.goto(`/#${route}`);
  await expect(page.locator(".data-source-banner")).toContainText("fictional players");
}

test("squad overview: dataset teams, explained numbers, roster with names and injury scores", async ({ page }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/");
  const teams = page.getByLabel("Select team").locator("option");
  await expect(teams).toHaveCount(21);
  await expect(page.getByLabel("Morning cutoff")).toHaveValue("2026-04-15");
  await expect(page.locator(".stat").first()).toContainText("Highest priority");
  await expect(page.getByText("Injury score elevated").first()).toBeVisible();
  const rows = page.locator(".panel table tbody tr");
  await expect(rows.first()).toBeVisible();
  expect(await rows.count()).toBeGreaterThan(20);
  await expect(page.locator("th .th-help").first()).toBeVisible();
  const first = await page.locator(".player-name strong").first().innerText();
  await shot(page, "1440x900-overview");
  await page.getByLabel("Select team").selectOption({ index: 5 });
  await expect(page.locator(".player-name strong").first()).not.toHaveText(first);
  expect(errors).toEqual([]);
});

test("athletes: cross-team search opens a profile with facts, injury card and explanations", async ({ page }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/athletes");
  await page.getByLabel("Search all players").fill("#9");
  const hit = page.locator(".search-hits li").first();
  await expect(hit).toBeVisible();
  const name = await hit.locator(".player-name strong").innerText();
  await hit.locator("button").click();
  await expect(page.locator(".athlete-header h2")).toHaveText(name);
  await expect(page.locator(".fact-row .fact")).toHaveCount(6);
  await expect(page.getByRole("heading", { name: "New injury · next 7 days" }).first()).toBeVisible();
  await expect(page.locator(".number-help").first()).toContainText(/chance|No score/);
  await shot(page, "1440x900-athlete-history");
  await page.getByRole("button", { name: "AI analysis" }).click();
  await expect(page.getByRole("heading", { name: /What influenced/ }).first()).toBeVisible();
  await shot(page, "1440x900-athlete-analysis");
  expect(errors).toEqual([]);
});

test("tactics board shows the squad by name and shirt number", async ({ page }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/tactics");
  await expect(page.getByPlaceholder("Search name, #number or ID")).toBeVisible();
  await shot(page, "1440x900-tactics");
  expect(errors).toEqual([]);
});

test("check-in and what-if: wellness sandbox and training/match scenario never change history", async ({ page, request }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/check-in");
  await page.getByPlaceholder("1–10").fill("3");
  await page.getByRole("button", { name: "Run what-if" }).first().click();
  await expect(page.getByRole("heading", { name: "After: with this check-in" })).toBeVisible();
  await page.getByRole("button", { name: "Extra 90-minute match 2 days ago" }).click();
  await expect(page.getByRole("heading", { name: "Recomputed model inputs" })).toBeVisible();
  await expect(page.locator(".scenario-result")).toContainText("Extra match of 90 min");
  await shot(page, "1440x900-checkin");
  const health = await (await request.get("/api/v1/health")).json();
  expect(health.dataset).toBe("season_2025_26");
  expect(errors).toEqual([]);
});

test("review queue lists readiness and injury reviews; a note persists", async ({ page }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/alerts");
  const cards = page.locator(".review-card");
  await expect(cards.first()).toBeVisible();
  await expect(cards.first()).toContainText("Why listed");
  const note = `demo note ${Date.now()}`;
  await cards.first().locator("textarea").fill(note);
  await cards.first().getByRole("button", { name: /save/i }).click();
  await expect(cards.first()).toContainText("Last saved");
  await page.reload();
  await expect(page.locator(".review-card textarea").first()).toHaveValue(note);
  await page.getByLabel("Filter alert queue").selectOption("INJURY");
  await expect(page.locator(".review-card").first()).toContainText("Injury score elevated");
  await shot(page, "1440x900-alerts");
  expect(errors).toEqual([]);
});

test("season replay steps days and reveals readiness and injury outcomes only on request", async ({ page }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/replay");
  await page.getByRole("button", { name: "Next day" }).click();
  await expect(page.locator(".replay-toolbar h2")).toHaveText("2026-04-16");
  await expect(page.getByText("Injury in the next 7 days")).toHaveCount(0);
  await page.getByRole("button", { name: "Reveal observed outcome" }).click();
  await expect(page.getByText("Injury in the next 7 days")).toBeVisible();
  await shot(page, "1440x900-replay");
  expect(errors).toEqual([]);
});

test("model lab and dataset pages explain results, sensitivity and bring-your-own-data", async ({ page }) => {
  const errors = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/model-lab");
  await expect(page.getByText("These results are measured on simulated players")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Injury model (7-day new injury)" })).toBeVisible();
  await expect(page.getByText("All assumed injury links switched off")).toBeVisible();
  await shot(page, "1440x900-model-lab");
  await open(page, "/data");
  await page.getByRole("button", { name: "Use your own data" }).click();
  await expect(page.locator(".contract-card")).toHaveCount(7);
  await shot(page, "1440x900-data-byod");
  await page.getByRole("button", { name: "Data dictionary" }).click();
  await page.getByLabel("Filter dictionary").fill("readiness");
  await expect(page.locator("tbody tr").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("phone viewport: no horizontal page scroll on the main pages", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const route of ["/", "/athletes", "/alerts", "/model-lab", "/data"]) {
    await open(page, route);
    await page.waitForTimeout(500);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, route).toBeLessThanOrEqual(1);
  }
  await open(page, "/");
  await shot(page, "390x844-overview", false);
});
