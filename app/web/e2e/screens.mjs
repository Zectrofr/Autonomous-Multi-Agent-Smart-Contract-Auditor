// Screenshot pass of every console page at 1920x1080 and 1366x768 (viewport shot + full-page shot).
//
//   node e2e/screens.mjs [--base http://127.0.0.1:8765] [--out ../../docs/member1/console-screens]
//                        [--run <run_id>] [--replay <run_id>] [--jpeg-full]
//
// --run     a finished run shown in "Audit real run" and "Run detail" (default: newest run with a report)
// --replay  the recorded run replayed on the Audit page (default: demo-multiowned-faulty)
// --jpeg-full  write full-page shots as JPEG (quality 85) to keep the folder small
// Needs the console running (python -m app.serve) and the Playwright chromium browser installed.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const opt = (name, def) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] && !args[i + 1].startsWith("--") ? args[i + 1] : def;
};
const BASE = opt("base", "http://127.0.0.1:8765");
const OUT = path.resolve(opt("out", path.join(here, "..", "..", "..", "docs", "member1", "console-screens")));
const REPLAY = opt("replay", "demo-multiowned-faulty");
const JPEG_FULL = args.includes("--jpeg-full");
fs.mkdirSync(OUT, { recursive: true });

async function newestRun() {
  const r = await fetch(`${BASE}/api/runs`);
  const runs = await r.json();
  return runs.find((x) => x.has_report)?.run_id;
}
const RUN = opt("run", null) ?? (await newestRun());
if (!RUN) throw new Error("no finished run found; pass --run <run_id>");

const VIEWPORTS = [
  { w: 1920, h: 1080 },
  { w: 1366, h: 768 },
];

// Fixed / sticky chrome is laid out statically for the full-page shot (otherwise it repeats mid-page).
const FULL_PAGE_CSS = `
  aside.fixed { position: absolute !important; bottom: auto !important; }
  header.sticky, .sticky { position: relative !important; top: auto !important; }
`;

/** Wait until no loading skeleton is left, fonts are ready and animations have settled. */
async function settle(page, extraMs = 700) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"]'), null, { timeout: 30000 }).catch(() => {
    console.warn("  skeleton still visible after 30 s");
  });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(extraMs);
}

async function skipReplayToEnd(page) {
  const skip = page.getByRole("button", { name: "Skip to the end" });
  await skip.waitFor({ timeout: 20000 });
  await skip.click();
  await page.getByText("Run outcome", { exact: false }).first().waitFor({ timeout: 30000 });
}

const SHOTS = [
  { id: "01-overview", url: "/" },
  { id: "02-audit-idle", url: "/audit" },
  { id: "03-audit-replay-finished", url: `/audit?replay=${encodeURIComponent(REPLAY)}`, prep: skipReplayToEnd, settle: 1800 },
  { id: "04-audit-real-run-finished", url: `/audit?replay=${encodeURIComponent(RUN)}`, prep: skipReplayToEnd, settle: 1800 },
  { id: "05-dataset", url: "/dataset" },
  { id: "06-models", url: "/models" },
  { id: "07-verification", url: "/verification" },
  { id: "08-runs", url: "/runs" },
  { id: "09-run-detail", url: `/runs/${encodeURIComponent(RUN)}` },
  {
    id: "10-run-report-dialog",
    url: `/runs/${encodeURIComponent(RUN)}`,
    prep: async (page) => {
      await settle(page, 300);
      await page.getByRole("button", { name: "Open report" }).click();
      await page.getByRole("dialog").waitFor();
    },
    dialog: true,
  },
];

const browser = await chromium.launch();
const written = [];
for (const vp of VIEWPORTS) {
  const ctx = await browser.newContext({ viewport: { width: vp.w, height: vp.h }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.on("console", (m) => {
    if (m.type() === "error") console.warn(`  [${vp.w}] console error: ${m.text()}`);
  });
  for (const s of SHOTS) {
    await page.goto(`${BASE}${s.url}`, { waitUntil: "domcontentloaded" });
    await settle(page, 300);
    if (s.prep) await s.prep(page);
    await settle(page, s.settle ?? 700);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    const base = path.join(OUT, `${s.id}-${vp.w}`);
    await page.screenshot({ path: `${base}.png` });
    written.push(`${base}.png`);
    if (!s.dialog) {
      const style = await page.addStyleTag({ content: FULL_PAGE_CSS });
      // the sidebar spans the whole document in the full-page shot
      await page.evaluate(() => {
        const h = document.documentElement.scrollHeight;
        document.querySelectorAll("aside.fixed").forEach((el) => (el.style.height = `${h}px`));
      });
      await page.waitForTimeout(150);
      const full = JPEG_FULL ? `${base}-full.jpg` : `${base}-full.png`;
      await page.screenshot({ path: full, fullPage: true, ...(JPEG_FULL ? { type: "jpeg", quality: 85 } : {}) });
      await style.evaluate((n) => n.remove());
      await page.evaluate(() => document.querySelectorAll("aside.fixed").forEach((el) => (el.style.height = "")));
      written.push(full);
    }
    console.log(`${vp.w}x${vp.h} ${s.id}`);
  }
  await ctx.close();
}
await browser.close();
console.log(`run ${RUN}, replay ${REPLAY}; ${written.length} files in ${OUT}`);
