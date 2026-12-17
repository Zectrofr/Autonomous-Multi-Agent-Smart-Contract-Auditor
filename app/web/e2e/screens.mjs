// Screenshot pass of every console page at 1920x1080, 1366x768 and 1280x720 (viewport shot + full-page shot),
// Presentation mode at 1366x768 (`-1366-presentation`), and 125% browser zoom on 1366x768 (`-1366-zoom125`,
// viewport shot only: a 1093x614 CSS viewport at device scale 1.25, as the browser lays it out).
// Every shot is checked for horizontal overflow (document wider than the viewport, or an element cut at the
// right edge, or a container scrolling sideways inside the page such as a table); the findings are printed and, with --report <file>, written as JSON.
//
//   node e2e/screens.mjs [--base http://127.0.0.1:8765] [--out ../../docs/member1/console-screens]
//                        [--run <run_id>] [--replay <run_id>] [--jpeg-full] [--report <file>] [--only <id,...>]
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
const REPORT = opt("report", null);
const ONLY = opt("only", null)?.split(",") ?? null;
fs.mkdirSync(OUT, { recursive: true });

async function newestRun() {
  const r = await fetch(`${BASE}/api/runs`);
  const runs = await r.json();
  return runs.find((x) => x.has_report)?.run_id;
}
const RUN = opt("run", null) ?? (await newestRun());
if (!RUN) throw new Error("no finished run found; pass --run <run_id>");

const VIEWPORTS = [
  { w: 1920, h: 1080, tag: "1920", full: true },
  { w: 1366, h: 768, tag: "1366", full: true },
  { w: 1280, h: 720, tag: "1280", full: true },
  { w: 1366, h: 768, tag: "1366-presentation", full: true, presentation: true },
  { w: 1093, h: 614, scale: 1.25, tag: "1366-zoom125", full: false },
];

/** Horizontal overflow: the document is wider than the viewport, or a visible element is cut at the right edge
 * (elements inside a horizontally scrolling container are skipped: that container scrolls on purpose). */
async function overflow(page) {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const doc = document.documentElement.scrollWidth - vw;
    const scrollsX = (el) => {
      for (let p = el.parentElement; p; p = p.parentElement) {
        const cs = getComputedStyle(p);
        if (["auto", "scroll", "hidden", "clip"].includes(cs.overflowX) && p.scrollWidth > p.clientWidth + 1) return true;
      }
      return false;
    };
    const cut = [];
    for (const el of document.querySelectorAll("main *, header *, [role=dialog] *")) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0 || r.right <= vw + 1) continue;
      if (scrollsX(el)) continue;
      cut.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 60)} right=${Math.round(r.right)}`);
      if (cut.length >= 5) break;
    }
    // Containers that scroll sideways inside the page (e.g. a table wider than its panel). Code / JSON / pre
    // blocks are allowed to scroll.
    const inner = [];
    for (const el of document.querySelectorAll("main *, [role=dialog] *")) {
      if (el.scrollWidth <= el.clientWidth + 1) continue;
      const cs = getComputedStyle(el);
      if (!["auto", "scroll"].includes(cs.overflowX)) continue;
      if (el.closest("pre, code, .shiki, [data-allow-scroll]") || el.querySelector(":scope > pre, :scope .shiki")) continue;
      inner.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 50)} +${el.scrollWidth - el.clientWidth}px`);
      if (inner.length >= 5) break;
    }
    return { doc_overflow_px: Math.max(0, doc), cut, inner };
  });
}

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
const problems = [];
for (const vp of VIEWPORTS) {
  const ctx = await browser.newContext({ viewport: { width: vp.w, height: vp.h }, deviceScaleFactor: vp.scale ?? 1 });
  const flag = vp.presentation ? "1" : "0";
  await ctx.addInitScript((f) => {
    try {
      window.localStorage.setItem("amasca.console.presentation", f);
    } catch {
      /* ignore */
    }
  }, flag);
  const page = await ctx.newPage();
  page.on("console", (m) => {
    if (m.type() === "error") console.warn(`  [${vp.w}] console error: ${m.text()}`);
  });
  for (const s of SHOTS) {
    if (ONLY && !ONLY.includes(s.id)) continue;
    await page.goto(`${BASE}${s.url}`, { waitUntil: "domcontentloaded" });
    await settle(page, 300);
    if (s.prep) await s.prep(page);
    await settle(page, s.settle ?? 700);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    const base = path.join(OUT, `${s.id}-${vp.tag}`);
    await page.screenshot({ path: `${base}.png` });
    written.push(`${base}.png`);
    const of = await overflow(page);
    if (of.doc_overflow_px > 0 || of.cut.length || of.inner.length) {
      problems.push({ shot: `${s.id}-${vp.tag}`, ...of });
      console.warn(`  OVERFLOW ${s.id}-${vp.tag}: document +${of.doc_overflow_px}px; ${of.cut.join(" | ")}; inner: ${of.inner.join(" | ")}`);
    }
    if (!s.dialog && vp.full) {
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
    console.log(`${vp.tag} ${s.id}`);
  }
  await ctx.close();
}
await browser.close();
console.log(`run ${RUN}, replay ${REPLAY}; ${written.length} files in ${OUT}; ${problems.length} shots with overflow`);
if (REPORT) fs.writeFileSync(REPORT, JSON.stringify({ run: RUN, replay: REPLAY, files: written.length, problems }, null, 2));
