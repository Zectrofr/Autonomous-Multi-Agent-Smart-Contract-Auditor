// Edge-case check of the Audit page against the stub pipeline (no scanner, model or verifier runs).
// Starts its own console server on a temp artifacts root, drives four pasted-source runs and fails on any
// wrong outcome text, console error or failed request.
//   node e2e/edge-cases.mjs [--port 8767] [--delay 0.8] [--headed]
// Flows:
//   a  unseen valid contract: run finishes, ranked findings table shows
//   b  unbalanced braces: scanner failed, later stages unknown (never neutral skipped), no safety claim
//   c  no function: zero findings, "No findings from the scanner", no verdict wording
//   d  event stream dropped mid-run: reconnect note or recovery, UI stage statuses match console-events.jsonl,
//      no duplicated attempt rows
// Exit code 0 = all flows clean ("edge cases clean"), 1 = problems.
import { chromium } from "playwright";
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const arg = (k, d) => {
  const i = process.argv.indexOf(k);
  return i > 0 ? process.argv[i + 1] : d;
};
const PORT = Number(arg("--port", "8767"));
const DELAY = arg("--delay", "0.8");
const B = `http://127.0.0.1:${PORT}`;
const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..", "..", "..");
const PY = process.platform === "win32" ? path.join(REPO, ".venv", "Scripts", "python.exe") : path.join(REPO, ".venv", "bin", "python");
// Stages after the scan that cannot run without findings. `report` is not listed: it really runs and writes a
// report that records the scan failure, so its own status is ok (true), while the outcome card says unknown.
const LATER = ["features", "rank", "select", "warmup", "agent", "evidence", "export"];
const RUN_TIMEOUT = 120_000;

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "amasca-edge-"));
let server = null;
let browser = null;
const serverLog = [];

function killServer() {
  if (!server || server.exitCode !== null) return;
  if (process.platform === "win32") spawnSync("taskkill", ["/T", "/F", "/PID", String(server.pid)], { stdio: "ignore" });
  else server.kill("SIGKILL");
}

async function cleanup() {
  try {
    if (browser) await browser.close();
  } catch {}
  killServer();
  // the killed child may hold files briefly on Windows
  for (let i = 0; i < 10; i++) {
    try {
      fs.rmSync(tmp, { recursive: true, force: true });
      break;
    } catch {
      await new Promise((r) => setTimeout(r, 500));
    }
  }
}

function startServer() {
  // uvicorn directly (same app as `python -m app.serve`) so the already-built dist is served without a rebuild check.
  server = spawn(PY, ["-m", "uvicorn", "app.api.main:app", "--host", "127.0.0.1", "--port", String(PORT), "--log-level", "warning"], {
    cwd: REPO,
    env: { ...process.env, AMASCA_CONSOLE_STUB: "1", AMASCA_CONSOLE_STUB_DELAY: DELAY, AMASCA_CONSOLE_ARTIFACTS: tmp },
    stdio: ["ignore", "pipe", "pipe"],
  });
  const keep = (b) => {
    serverLog.push(...b.toString().split(/\r?\n/).filter(Boolean));
    if (serverLog.length > 200) serverLog.splice(0, serverLog.length - 200);
  };
  server.stdout.on("data", keep);
  server.stderr.on("data", keep);
}

async function waitHealth() {
  const until = Date.now() + 60_000;
  while (Date.now() < until) {
    if (server.exitCode !== null) throw new Error(`server exited with code ${server.exitCode}: ${serverLog.slice(-5).join(" | ")}`);
    try {
      const r = await fetch(`${B}/api/health`);
      if (r.ok) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("server did not answer /api/health within 60 s");
}

/* ------------------------------------------------------------------ */

const uid = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
const SRC = {
  valid: (n) => `// SPDX-License-Identifier: MIT\npragma solidity ^0.8.0;\n\ncontract ${n} {\n    uint256 public v;\n    function set(uint256 x) external {\n        v = x;\n    }\n}\n`,
  broken: (n) => `// SPDX-License-Identifier: MIT\npragma solidity ^0.8.0;\n\ncontract ${n} {\n    uint256 public v;\n    function set(uint256 x) external {\n        v = x;\n\n}\n`,
  // no "function" keyword anywhere
  empty: (n) => `// SPDX-License-Identifier: MIT\npragma solidity ^0.8.0;\n\ncontract ${n} {\n    uint256 public v = 1;\n}\n`,
};

function watch(page) {
  const problems = [];
  const state = { ignoreUntil: 0, ignoreEvents: false };
  const ignored = () => Date.now() < state.ignoreUntil;
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    if (ignored()) return;
    problems.push(`console error: ${m.text()}`);
  });
  page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
  page.on("response", (r) => {
    if (r.status() >= 400 && !ignored()) problems.push(`HTTP ${r.status()} ${r.url()}`);
  });
  page.on("requestfailed", (r) => {
    const u = r.url();
    if (ignored()) return;
    if (state.ignoreEvents && /\/api\/audit\/[^/]+\/events$/.test(u)) return;
    // the client closes the event stream itself after the done event (and on page close): ERR_ABORTED is expected
    if (/\/api\/audit\/[^/]+\/events$/.test(u) && /ERR_ABORTED/.test(r.failure()?.errorText ?? "")) return;
    if (/evidence\.zip$/.test(u) && page.isClosed()) return;
    problems.push(`request failed ${u}: ${r.failure()?.errorText}`);
  });
  return { problems, state };
}

async function startPasted(page, fileName, text, base = B) {
  await page.goto(`${base}/audit`, { waitUntil: "networkidle" });
  await page.getByRole("tab", { name: /Paste source/ }).click();
  const panel = page.getByRole("tabpanel");
  await panel.getByLabel("File name").fill(fileName);
  await panel.getByLabel("Solidity source").fill(text);
  const btn = page.getByRole("button", { name: "Run audit" });
  await btn.waitFor({ state: "visible" });
  await page.waitForFunction(() => {
    const b = [...document.querySelectorAll("button")].find((x) => x.textContent?.trim() === "Run audit");
    return b && !b.disabled;
  }, null, { timeout: 30_000 }).catch(async () => {
    const why = await page.locator('[data-testid="run-disabled-reason"]').textContent().catch(() => null);
    throw new Error(`Run audit stays disabled (${why ?? "no reason shown"})`);
  });
  await btn.click();
  await page.waitForURL(/[?&]run=/, { timeout: 30_000 });
  const runId = new URL(page.url()).searchParams.get("run");
  if (!runId) throw new Error("no run id in the URL after start");
  return runId;
}

async function stubVisible(page) {
  const m = page.getByText("Stub run", { exact: true }).first();
  await m.waitFor({ state: "visible", timeout: 15_000 }).catch(() => {
    throw new Error('stub marker "Stub run" not visible');
  });
}

async function waitFinished(page) {
  await page.getByText("Run finished", { exact: true }).waitFor({ timeout: RUN_TIMEOUT }).catch(async () => {
    const st = await page.locator(".rounded-card .text-sm.text-fg-muted").first().textContent().catch(() => "?");
    throw new Error(`run did not reach "Run finished" (status text "${st}")`);
  });
  await page.getByRole("region", { name: "Run outcome" }).waitFor({ timeout: 30_000 }).catch(() => {
    throw new Error("outcome card did not render");
  });
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"]'), null, { timeout: 30_000 }).catch(() => {});
}

async function outcomeTitle(page) {
  return (await page.getByRole("region", { name: "Run outcome" }).locator("h2").first().textContent())?.trim() ?? "";
}

async function stageRows(page) {
  return page.$$eval("li[data-stage]", (els) =>
    els.map((e) => ({ stage: e.getAttribute("data-stage"), status: e.getAttribute("data-status"), text: (e.textContent ?? "").replace(/\s+/g, " ").trim() })),
  );
}

/** Visible page text without the static "How to read outcomes" legend (it names every verdict on every run). */
async function bodyText(page) {
  const t = await page.evaluate(() => {
    const legends = [...document.querySelectorAll('[aria-label="Verdict legend"]')];
    legends.forEach((l) => l.setAttribute("data-edge-hidden", l.style.display || "-"));
    legends.forEach((l) => (l.style.display = "none"));
    const text = document.body.innerText;
    legends.forEach((l) => {
      const v = l.getAttribute("data-edge-hidden");
      l.style.display = v === "-" ? "" : v;
      l.removeAttribute("data-edge-hidden");
    });
    return text;
  });
  return t.replace(/\s+/g, " ");
}

/** "safe" used as a claim: any occurrence not negated just before it. */
function safeClaims(text) {
  const out = [];
  const re = /\bsafe\b/gi;
  let m;
  while ((m = re.exec(text))) {
    const before = text.slice(Math.max(0, m.index - 30), m.index).toLowerCase();
    if (!/\bnot\b|\bnever\b|\bno\b/.test(before)) out.push(text.slice(Math.max(0, m.index - 40), m.index + 20));
  }
  return out;
}

/** Short snippets around each match, to report where a forbidden phrase appears. */
function around(text, re) {
  const out = [];
  const g = new RegExp(re.source, re.flags.includes("g") ? re.flags : re.flags + "g");
  let m;
  while ((m = g.exec(text)) && out.length < 4) out.push(JSON.stringify(text.slice(Math.max(0, m.index - 60), m.index + m[0].length + 30)));
  return out.join("; ");
}

function readEvents(runId) {
  const p = path.join(tmp, runId, "console-events.jsonl");
  return fs
    .readFileSync(p, "utf-8")
    .split(/\r?\n/)
    .filter((l) => l.trim())
    .map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* Flows                                                               */
/* ------------------------------------------------------------------ */

async function flowA(page) {
  const name = `Unseen${uid()}`;
  const runId = await startPasted(page, `${name}.sol`, SRC.valid(name));
  await stubVisible(page);
  await waitFinished(page);
  const title = await outcomeTitle(page);
  const table = page.locator("table").filter({ has: page.locator("caption", { hasText: "Ranked findings of this run" }) });
  await table.waitFor({ state: "visible", timeout: 15_000 }).catch(() => {
    throw new Error("ranked findings table not visible");
  });
  const rows = await table.locator("tbody tr").count();
  if (rows < 1) throw new Error("ranked findings table has no rows");
  return `${runId}: "${title}", ${rows} table rows`;
}

async function flowB(page) {
  const name = `Broken${uid()}`;
  const runId = await startPasted(page, `${name}.sol`, SRC.broken(name));
  await stubVisible(page);
  await waitFinished(page);
  const errs = [];
  const rows = await stageRows(page);
  const scan = rows.find((r) => r.stage === "scan");
  if (!scan) errs.push("no scan row");
  else if (!scan.text.includes("Scanner failed: outcome unknown")) errs.push(`scan row text "${scan.text}" (data-status ${scan.status})`);
  for (const st of LATER) {
    const r = rows.find((x) => x.stage === st);
    if (!r) {
      errs.push(`no ${st} row`);
      continue;
    }
    const unknownPill = /Not run: outcome unknown|Not reported: unknown|outcome unknown|unknown/.test(r.text);
    const neutral = r.status === "ok" || (r.status === "skipped" && !unknownPill);
    if (neutral || !unknownPill) errs.push(`${st} data-status=${r.status} text "${r.text.slice(0, 120)}"`);
  }
  if (errs.length) errs.push(`later stages: ${LATER.map((s) => `${s}=${rows.find((r) => r.stage === s)?.status}`).join(",")}`);
  const title = await outcomeTitle(page);
  if (title !== "Scan did not finish: outcome unknown") errs.push(`outcome title "${title}"`);
  const text = await bodyText(page);
  const claims = safeClaims(text);
  if (claims.length) errs.push(`"safe" claim: ${claims.map((c) => JSON.stringify(c)).join("; ")}`);
  if (/No violation established/.test(text)) errs.push(`"No violation established" shown: ${around(text, /No violation established/)}`);
  if (errs.length) throw new Error(errs.join("; "));
  const later = LATER.map((s) => `${s}=${rows.find((r) => r.stage === s)?.status}`).join(",");
  return `${runId}: "${title}", ${later}`;
}

async function flowC(page) {
  const name = `NoFns${uid()}`;
  const runId = await startPasted(page, `${name}.sol`, SRC.empty(name));
  await stubVisible(page);
  await waitFinished(page);
  const errs = [];
  const title = await outcomeTitle(page);
  if (title !== "No findings from the scanner") errs.push(`outcome title "${title}"`);
  const meaning = page.locator('[data-testid="no-findings-meaning"]');
  await meaning.waitFor({ state: "visible", timeout: 15_000 }).catch(() => errs.push("no-findings-meaning not visible"));
  const text = await bodyText(page);
  if (/\bConfirmed\b/.test(text)) errs.push(`"Confirmed" shown: ${around(text, /\bConfirmed\b/)}`);
  if (/No violation established/.test(text)) errs.push(`"No violation established" shown: ${around(text, /No violation established/)}`);
  const claims = safeClaims(text);
  if (claims.length) errs.push(`"safe" claim: ${claims.map((c) => JSON.stringify(c)).join("; ")}`);
  if (errs.length) throw new Error(errs.join("; "));
  return `${runId}: "${title}"`;
}

/**
 * Pass-through proxy in front of the console server. drop() cuts every open /events response (a real network
 * drop mid-stream) and, for `ms`, resets new /events connections too, so the browser stays disconnected a while.
 */
function startProxy() {
  const live = new Set();
  let blockUntil = 0;
  const stats = { cut: 0, refused: 0, eventsRequests: 0 };
  const srv = http.createServer((req, res) => {
    const isEvents = /^\/api\/audit\/[^/]+\/events$/.test(req.url.split("?")[0]);
    if (isEvents) {
      stats.eventsRequests++;
      if (Date.now() < blockUntil) {
        stats.refused++;
        req.socket.destroy();
        return;
      }
    }
    const up = http.request({ host: "127.0.0.1", port: PORT, path: req.url, method: req.method, headers: req.headers }, (ur) => {
      res.writeHead(ur.statusCode ?? 502, ur.headers);
      ur.pipe(res);
    });
    up.on("error", () => res.destroy());
    req.pipe(up);
    if (isEvents) {
      live.add(res);
      res.on("close", () => {
        live.delete(res);
        up.destroy();
      });
    }
  });
  return new Promise((resolve) =>
    srv.listen(0, "127.0.0.1", () =>
      resolve({
        base: `http://127.0.0.1:${srv.address().port}`,
        stats,
        live: () => live.size,
        drop(ms) {
          blockUntil = Date.now() + ms;
          for (const r of live) {
            stats.cut++;
            r.socket?.destroy();
          }
        },
        close: () => new Promise((r) => { srv.closeAllConnections?.(); srv.close(() => r()); }),
      }),
    ),
  );
}

async function flowD(page, ctx, w) {
  const proxy = await startProxy();
  try {
    return await flowDInner(page, w, proxy);
  } finally {
    await proxy.close();
  }
}

async function flowDInner(page, w, proxy) {
  const name = `Drop${uid()}`;
  const runId = await startPasted(page, `${name}.sol`, SRC.valid(name), proxy.base);
  await stubVisible(page);
  // wait until a stage is running and the stream is open
  await page.waitForSelector('li[data-stage][data-status="running"]', { timeout: 30_000 });
  if (proxy.live() < 1) throw new Error("no open /events connection through the proxy");
  const finishedBefore = await page.getByText("Run finished", { exact: true }).isVisible();
  if (finishedBefore) throw new Error("run finished before the drop could be made; raise --delay");
  w.state.ignoreEvents = true;
  w.state.ignoreUntil = Date.now() + 60_000;
  proxy.drop(3000);
  let sawNote = false;
  const until = Date.now() + 4000;
  while (Date.now() < until && !sawNote) {
    if (await page.locator('[data-testid="stream-reconnecting"]').isVisible().catch(() => false)) sawNote = true;
    else await page.waitForTimeout(100);
  }
  await waitFinished(page);
  w.state.ignoreUntil = Date.now() + 1500;
  await page.waitForTimeout(1600);
  w.state.ignoreUntil = 0;

  const errs = [];
  const events = readEvents(runId);
  const finalStatus = new Map();
  for (const e of events) if (e.type === "stage" && e.update !== true) finalStatus.set(e.stage, String(e.status));
  if (!finalStatus.size) errs.push("console-events.jsonl has no stage events");
  const rows = await stageRows(page);
  for (const [st, status] of finalStatus) {
    const r = rows.find((x) => x.stage === st);
    if (!r) errs.push(`stage ${st} (${status}) not shown`);
    else if (r.status !== status) errs.push(`stage ${st}: file ${status}, UI data-status ${r.status}`);
  }
  // attempt rows: one per attempt_result.json, no duplicates
  const ids = await page.$$eval("li", (els) =>
    els
      .filter((li) => /^try\s/.test(li.querySelector("span span")?.textContent?.trim() ?? ""))
      .map((li) => li.querySelector("span.font-mono")?.textContent?.trim() ?? ""),
  );
  const uniq = new Set(ids);
  if (uniq.size !== ids.length) errs.push(`duplicated attempt rows: ${ids.join(", ")}`);
  const vdir = path.join(tmp, runId, "verification");
  const onDisk = fs.existsSync(vdir) ? fs.readdirSync(vdir).filter((d) => fs.existsSync(path.join(vdir, d, "attempt_result.json"))) : [];
  if (ids.length !== onDisk.length) errs.push(`attempt rows ${ids.length} (${ids.join(", ")}) vs ${onDisk.length} attempt results on disk`);
  const reconnects = await page.evaluate(() => document.body.innerText.includes("Reconnecting"));
  if (proxy.stats.cut < 1) errs.push("the open event stream was not cut: the drop was not exercised");
  if (proxy.stats.eventsRequests < 2) errs.push("the browser never reconnected the event stream");
  if (errs.length) throw new Error(errs.join("; "));
  return `${runId}: streams cut ${proxy.stats.cut}, reconnects refused ${proxy.stats.refused}, /events requests ${proxy.stats.eventsRequests}, reconnect note ${sawNote ? "seen" : "not seen (recovered)"}, ${finalStatus.size} stages match, ${ids.length} attempt rows${reconnects ? ", still says Reconnecting" : ""}`;
}

/* ------------------------------------------------------------------ */

let failed = false;
try {
  startServer();
  await waitHealth();
  browser = await chromium.launch({ headless: !process.argv.includes("--headed") });
  const flows = [
    ["a", flowA],
    ["b", flowB],
    ["c", flowC],
    ["d", flowD],
  ];
  for (const [id, fn] of flows) {
    const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 } });
    // keep the guided tour / presentation mode out of the way
    await ctx.addInitScript(() => {
      try {
        localStorage.setItem("amasca.console.presentation", "0");
      } catch {}
    });
    const page = await ctx.newPage();
    const w = watch(page);
    try {
      const info = await fn(page, ctx, w);
      if (w.problems.length) throw new Error(w.problems.join(" | "));
      console.log(`flow ${id} ok ${info}`);
    } catch (e) {
      failed = true;
      const extra = w.problems.length ? ` | also: ${w.problems.join(" | ")}` : "";
      console.log(`flow ${id} FAIL: ${e?.message ?? e}${extra}`);
    } finally {
      await ctx.close().catch(() => {});
    }
  }
} catch (e) {
  failed = true;
  console.log(`setup FAIL: ${e?.message ?? e}`);
} finally {
  await cleanup();
}
if (failed) {
  console.log("edge cases FAILED");
  process.exit(1);
}
console.log("edge cases clean");
