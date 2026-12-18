// Screenshot pass of every console page at 1920x1080, 1366x768 and 1280x720 (viewport shot + full-page shot),
// Presentation mode at 1366x768 (`-1366-presentation`), and 125% browser zoom on 1366x768 (`-1366-zoom125`,
// viewport shot only: a 1093x614 CSS viewport at device scale 1.25, as the browser lays it out).
// Every shot is checked for horizontal overflow (document wider than the viewport, or an element cut at the
// right edge, or a container scrolling sideways inside the page such as a table or chip row; code viewers, <pre>
// and the report box scroll on purpose) and for clipped text (overflow hidden / ellipsis cutting content, listed
// separately). The findings are printed and, with --report <file>, written as JSON.
//
// Shots: every page, the replay result card, finding detail (check sequence / replays tabs), the report dialog,
// Help, a tour step, the command palette, print preview of run detail, and the Audit page with the service down
// (a second console on --down-port started with an unreachable OLLAMA_HOST, stopped at the end).
// With --clean, PNG/JPG files in --out are deleted first, except the live-run shots 11-13 (shot from a real audit
// by e2e/live.mjs).
//
//   node e2e/screens.mjs [--base http://127.0.0.1:8765] [--out ../../docs/member1/console-screens]
//                        [--run <run_id>] [--replay <run_id>] [--jpeg-full] [--report <file>] [--only <id,...>]
//                        [--clean] [--down-port 8766] [--no-down]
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
const DOWN_PORT = Number(opt("down-port", "8766"));
const NO_DOWN = args.includes("--no-down");
fs.mkdirSync(OUT, { recursive: true });
const KEEP = /^1[123]-audit-live-/;
if (args.includes("--clean")) {
  for (const f of fs.readdirSync(OUT)) if (/\.(png|jpe?g)$/i.test(f) && !KEEP.test(f)) fs.rmSync(path.join(OUT, f));
}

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
 * (elements inside a horizontally scrolling container are skipped: that container scrolls on purpose); `inner`
 * lists containers that scroll sideways inside a panel (tables, cards, chips); `clipped` lists elements whose text
 * is cut by overflow hidden / ellipsis. Code viewers, <pre>, and [data-allow-scroll] boxes may scroll. */
async function overflow(page) {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const doc = document.documentElement.scrollWidth - vw;
    const label = (el) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 50)}`;
    const allowed = (el) =>
      !!(el.closest("pre, code, .shiki, [data-allow-scroll]") || el.querySelector(":scope > pre, :scope .shiki"));
    const visible = (el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0;
    };
    const scrollsX = (el) => {
      for (let p = el.parentElement; p; p = p.parentElement) {
        const cs = getComputedStyle(p);
        if (["auto", "scroll", "hidden", "clip"].includes(cs.overflowX) && p.scrollWidth > p.clientWidth + 1) return true;
      }
      return false;
    };
    const scope = "main *, header *, [role=dialog] *, section[aria-labelledby=tour-title] *";
    const cut = [];
    for (const el of document.querySelectorAll(scope)) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0 || r.right <= vw + 1) continue;
      if (scrollsX(el)) continue;
      cut.push(`${label(el)} right=${Math.round(r.right)}`);
      if (cut.length >= 5) break;
    }
    const inner = [];
    const clipped = [];
    for (const el of document.querySelectorAll(scope)) {
      if (el.scrollWidth <= el.clientWidth + 1 || !visible(el) || allowed(el)) continue;
      const cs = getComputedStyle(el);
      if (["auto", "scroll"].includes(cs.overflowX)) {
        if (inner.length < 8) inner.push(`${label(el)} +${el.scrollWidth - el.clientWidth}px`);
      } else if (["hidden", "clip"].includes(cs.overflowX) && (el.textContent ?? "").trim() && !el.closest(".sr-only")) {
        // only leaf-ish text boxes: the clipped text is what a reader misses
        if (el.children.length <= 2 && clipped.length < 8)
          clipped.push(`${label(el)} "${(el.textContent ?? "").trim().slice(0, 40)}" +${el.scrollWidth - el.clientWidth}px`);
      }
    }
    return { doc_overflow_px: Math.max(0, doc), cut, inner, clipped };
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

const DEFAULT_FINDING = opt("finding", null);
async function findingOf(run) {
  // the finding of the first attempt with a verdict (the run detail page shows its check sequence)
  const r = await fetch(`${BASE}/api/runs/${encodeURIComponent(run)}/attempts`);
  const body = await r.json();
  const att = (body.attempts ?? []).find((a) => a.verdict) ?? (body.attempts ?? [])[0];
  return { finding: att?.finding_id ?? null, attempt: att?.attempt_id ?? null };
}
const FA = DEFAULT_FINDING ? { finding: DEFAULT_FINDING, attempt: null } : await findingOf(RUN);
async function firstFindingLink(page) {
  // the attempts record may carry no finding id: open the first attempt's "Finding detail" instead
  if (FA.finding) return;
  await page.getByRole("button", { name: "Finding detail" }).first().click();
  await page.locator("#finding-detail").waitFor({ timeout: 15000 });
}
const findingUrl = (tab) => {
  if (!FA.finding) return `/runs/${encodeURIComponent(RUN)}`;
  const q = new URLSearchParams({ finding: FA.finding, tab });
  if (FA.attempt) q.set("attempt", FA.attempt);
  return `/runs/${encodeURIComponent(RUN)}?${q}`;
};
const TAB_LABEL = { sequence: "Check sequence", replays: "Replays" };
const openFindingTab = (tab) => async (page) => {
  await firstFindingLink(page);
  if (!FA.finding) await page.getByRole("tab", { name: new RegExp(TAB_LABEL[tab], "i") }).first().click();
};

const SHOTS = [
  { id: "01-overview", url: "/" },
  { id: "02-audit-idle", url: "/audit" },
  { id: "03-audit-replay-finished", url: `/audit?replay=${encodeURIComponent(REPLAY)}`, prep: skipReplayToEnd, settle: 1800 },
  { id: "04-audit-real-run-finished", url: `/audit?replay=${encodeURIComponent(RUN)}`, prep: skipReplayToEnd, settle: 1800 },
  {
    id: "05-audit-result-meaning",
    url: `/audit?replay=${encodeURIComponent(RUN)}`,
    prep: skipReplayToEnd,
    settle: 1800,
    scrollTo: '[data-testid="result-meaning"]',
    noFull: true,
  },
  { id: "06-dataset", url: "/dataset" },
  { id: "07-models", url: "/models" },
  { id: "08-verification", url: "/verification" },
  { id: "09-runs", url: "/runs" },
  { id: "10-run-detail", url: `/runs/${encodeURIComponent(RUN)}` },
  // 11-13: live audit shots from e2e/live.mjs (kept)
  { id: "14-finding-sequence", url: findingUrl("sequence"), prep: openFindingTab("sequence"), scrollTo: "#finding-detail" },
  { id: "15-finding-replays", url: findingUrl("replays"), prep: openFindingTab("replays"), scrollTo: "#finding-detail" },
  {
    id: "16-run-report-dialog",
    url: `/runs/${encodeURIComponent(RUN)}`,
    prep: async (page) => {
      await settle(page, 300);
      await page.getByRole("button", { name: "Open report" }).click();
      await page.getByRole("dialog").waitFor();
    },
    dialog: true,
  },
  { id: "17-help", url: "/help" },
  {
    id: "18-tour-step4",
    url: "/",
    prep: async (page) => {
      await page.getByRole("button", { name: /^Tour/ }).first().click();
      await page.locator("#tour-title").waitFor({ timeout: 10000 });
      for (let i = 0; i < 3; i++) {
        await page.keyboard.press("ArrowRight");
        await settle(page, 500);
      }
    },
    settle: 1200,
    dialog: true,
    keepScroll: true,
  },
  {
    id: "19-command-palette",
    url: "/",
    prep: async (page) => {
      await page.keyboard.press("Control+k");
      await page.getByRole("dialog").waitFor({ timeout: 10000 });
    },
    dialog: true,
  },
  { id: "20-run-detail-print", url: `/runs/${encodeURIComponent(RUN)}`, media: "print" },
  {
    id: "21-audit-service-down",
    url: "/audit",
    down: true,
    prep: async (page) => {
      await page.locator('[data-testid="preflight-block"]').first().waitFor({ timeout: 20000 });
    },
    scrollTo: '[data-testid="preflight-block"]',
    settle: 1500,
  },
];

/** A second console with an unreachable model service, for the service-down shot. */
async function startDownServer() {
  const { spawn } = await import("node:child_process");
  const repo = path.resolve(here, "..", "..", "..");
  const py = path.join(repo, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const child = spawn(py, ["-m", "app.serve", "--port", String(DOWN_PORT), "--no-browser"], {
    cwd: repo,
    env: { ...process.env, OLLAMA_HOST: "http://127.0.0.1:1" },
    stdio: "ignore",
  });
  const url = `http://127.0.0.1:${DOWN_PORT}`;
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`${url}/api/health`);
      if (r.status < 500) return { child, url };
    } catch {
      /* not up yet */
    }
    await new Promise((res) => setTimeout(res, 500));
  }
  child.kill();
  console.warn(`  second console on ${url} did not start; service-down shot skipped`);
  return null;
}
const wantDown = !NO_DOWN && SHOTS.some((s) => s.down && (!ONLY || ONLY.includes(s.id)));
const down = wantDown ? await startDownServer() : null;

const browser = await chromium.launch();
const written = [];
const problems = [];
const report = [];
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
    if (s.down && !down) continue;
    await page.emulateMedia({ media: s.media ?? "screen" });
    await page.goto(`${s.down ? down.url : BASE}${s.url}`, { waitUntil: "domcontentloaded" });
    await settle(page, 300);
    if (s.prep) await s.prep(page);
    await settle(page, s.settle ?? 700);
    if (!s.keepScroll) {
      await page.evaluate(() => window.scrollTo(0, 0));
      if (s.scrollTo) {
        const sel = s.scrollTo;
        await page.evaluate((src) => {
          const el = src.startsWith("(") ? (0, eval)(src)() : document.querySelector(src);
          if (el) {
            // land below the top bar and any sticky bar (e.g. the replay controls) that would cover the target
            window.scrollTo(0, Math.max(0, el.getBoundingClientRect().top + window.scrollY - 80));
            let cover = 64;
            for (const n of document.querySelectorAll("main *, header")) {
              const p = getComputedStyle(n).position;
              if (p !== "sticky" && p !== "fixed") continue;
              const r = n.getBoundingClientRect();
              if (r.top < 200 && r.height < 300 && r.width > 300) cover = Math.max(cover, r.bottom);
            }
            window.scrollTo(0, Math.max(0, el.getBoundingClientRect().top + window.scrollY - cover - 16));
            // the page's own scroll offset (scroll-padding-top, set by sticky bars) must give the same landing spot
            el.scrollIntoView({ block: "start" });
          }
        }, typeof sel === "function" ? `(${sel.toString()})` : sel);
      }
    }
    await page.waitForTimeout(250);
    const base = path.join(OUT, `${s.id}-${vp.tag}`);
    await page.screenshot({ path: `${base}.png` });
    written.push(`${base}.png`);
    const of = await overflow(page);
    report.push({ shot: `${s.id}-${vp.tag}`, ...of });
    if (of.doc_overflow_px > 0 || of.cut.length || of.inner.length) {
      problems.push({ shot: `${s.id}-${vp.tag}`, ...of });
      console.warn(`  OVERFLOW ${s.id}-${vp.tag}: document +${of.doc_overflow_px}px; ${of.cut.join(" | ")}; inner: ${of.inner.join(" | ")}`);
    }
    if (of.clipped.length) console.warn(`  CLIPPED ${s.id}-${vp.tag}: ${of.clipped.join(" | ")}`);
    if (!s.dialog && !s.noFull && vp.full) {
      const style = s.media === "print" ? null : await page.addStyleTag({ content: FULL_PAGE_CSS });
      // the sidebar spans the whole document in the full-page shot
      await page.evaluate(() => {
        const h = document.documentElement.scrollHeight;
        document.querySelectorAll("aside.fixed").forEach((el) => (el.style.height = `${h}px`));
      });
      await page.waitForTimeout(150);
      const full = JPEG_FULL ? `${base}-full.jpg` : `${base}-full.png`;
      await page.screenshot({ path: full, fullPage: true, ...(JPEG_FULL ? { type: "jpeg", quality: 85 } : {}) });
      if (style) await style.evaluate((n) => n.remove());
      await page.evaluate(() => document.querySelectorAll("aside.fixed").forEach((el) => (el.style.height = "")));
      written.push(full);
    }
    console.log(`${vp.tag} ${s.id}`);
  }
  await ctx.close();
}
await browser.close();
if (down) down.child.kill();
const clippedShots = report.filter((r) => r.clipped.length).length;
console.log(
  `run ${RUN}, replay ${REPLAY}; ${written.length} files in ${OUT}; ${problems.length} of ${report.length} shots with overflow; ${clippedShots} with clipped text`,
);
if (REPORT)
  fs.writeFileSync(
    REPORT,
    JSON.stringify({ run: RUN, replay: REPLAY, finding: FA, files: written.length, shots: report.length, problems, report }, null, 2),
  );
