/**
 * Capture README screenshots from the running local app.
 * Requires backend (8000) + frontend (5173) to be up.
 */
import { chromium } from "playwright";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(__dirname, "..", "docs", "screenshots");
const BASE = process.env.SCREENSHOT_URL ?? "http://127.0.0.1:5174";

async function waitForMap(page) {
  await page.waitForSelector(".map-container canvas", { timeout: 20000 });
  await page.waitForTimeout(3500); // curbs fetch + OSM tiles + layer paint
}

async function main() {
  await mkdir(OUT, { recursive: true });

  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  // 1 — Map overview with colored curb segments
  await Promise.all([
    page.waitForResponse((r) => r.url().includes("/curbs") && r.status() === 200),
    page.goto(BASE),
  ]);
  await waitForMap(page);
  await page.screenshot({ path: path.join(OUT, "01-map-overview.png") });

  // 2 — Street-cleaning ILLEGAL verdict via demo scenario
  await page.waitForSelector('#scenario option[value="illegal-cleaning-active"]', {
    state: "attached",
    timeout: 20000,
  });
  await page.selectOption("#scenario", "illegal-cleaning-active");
  const result = page.locator(".result-card");
  await result.waitFor({ timeout: 10000 });
  await result.scrollIntoViewIfNeeded();
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT, "02-legality-verdict.png") });

  // 3 — Find legal parking: search dims non-legal curbs on the map
  await page.locator(".find-panel summary").click();
  await page.locator(".find-panel .btn-primary").click();
  await page.waitForSelector(".find-summary", { timeout: 10000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(OUT, "03-find-parking.png") });

  await browser.close();
  console.log("Saved 3 screenshots to docs/screenshots/");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
