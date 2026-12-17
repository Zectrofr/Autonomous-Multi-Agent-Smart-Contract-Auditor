// One real audit started from the Audit page, with the live screenshots 11-13 at 1920x1080:
//   11-audit-live-scan-running-1920.png   while the scan stage runs
//   12-audit-live-agent-running-1920.png  while the agent stage runs
//   13-audit-live-finished-1920.png       when the run has finished
//
//   node e2e/live.mjs [--base http://127.0.0.1:8765] [--out ../../docs/member1/console-screens]
//                     [--contract sb-multiowned.faulty] [--model qwen2.5-coder:14b] [--top-k 5]
//                     [--artifacts ../../artifacts]
//
// This starts the REAL pipeline (Ollama, Docker, verifier). It runs once and never retries.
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
const ART = path.resolve(opt("artifacts", path.join(here, "..", "..", "..", "artifacts")));
const CONTRACT = opt("contract", "sb-multiowned.faulty");
const MODEL = opt("model", "qwen2.5-coder:14b");
const TOPK = opt("top-k", "5");
const TIMEOUT_MS = 30 * 60 * 1000;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function events(runId) {
  const p = path.join(ART, runId, "console-events.jsonl");
  if (!fs.existsSync(p)) return [];
  return fs
    .readFileSync(p, "utf8")
    .split("\n")
    .filter(Boolean)
    .map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
}
const running = (ev, stage) => {
  const st = ev.filter((e) => e.type === "stage" && e.stage === stage);
  return st.length > 0 && st[st.length - 1].status === "running";
};

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
await ctx.addInitScript(() => {
  try {
    window.localStorage.setItem("amasca.console.presentation", "0");
  } catch {
    /* ignore */
  }
});
const page = await ctx.newPage();
page.on("console", (m) => {
  if (m.type() === "error") console.warn(`  console error: ${m.text()}`);
});
await page.goto(`${BASE}/audit`, { waitUntil: "networkidle" });

// contract: the demo list button whose text names the case and side
const label = CONTRACT.replace(/\.(faulty|patched)$/, " ($1 fixture)");
await page.getByText(label, { exact: false }).first().click();
// top-k
const topk = page.getByLabel("Top-k");
await topk.fill(TOPK);
// model
await page.locator('[aria-labelledby="model-label"]').click();
await page.getByRole("option").filter({ hasText: new RegExp(`^${MODEL.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}( \\(default\\))?$`) }).first().click();

const started = Date.now();
await page.getByRole("button", { name: "Run audit" }).click();
await page.waitForURL(/[?&]run=/, { timeout: 60000 });
const runId = new URL(page.url()).searchParams.get("run");
console.log(`run ${runId}`);

const shot = async (name) => {
  await page.evaluate(() => window.scrollTo(0, 0));
  await sleep(400);
  const f = path.join(OUT, name);
  await page.screenshot({ path: f });
  console.log(`  wrote ${f} at +${Math.round((Date.now() - started) / 1000)} s`);
};

let scanShot = false;
let agentShot = false;
for (;;) {
  const ev = events(runId);
  if (!scanShot && running(ev, "scan")) {
    await sleep(2500);
    await shot("11-audit-live-scan-running-1920.png");
    scanShot = true;
  }
  if (!agentShot && running(ev, "agent")) {
    await sleep(8000);
    await shot("12-audit-live-agent-running-1920.png");
    agentShot = true;
  }
  if (ev.some((e) => e.type === "done")) break;
  if (Date.now() - started > TIMEOUT_MS) {
    console.warn("  timed out waiting for the run to finish (outcome unknown)");
    break;
  }
  await sleep(500);
}
await page.getByText("Run outcome", { exact: false }).first().waitFor({ timeout: 60000 }).catch(() => {});
await sleep(2500);
await shot("13-audit-live-finished-1920.png");
if (!scanShot) console.warn("  scan stage was never seen running: 11 not written");
if (!agentShot) console.warn("  agent stage was never seen running: 12 not written");
await browser.close();
console.log(`done ${runId}`);
