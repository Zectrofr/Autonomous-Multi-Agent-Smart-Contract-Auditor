// Automated rehearsal of the presenter path (docs/member1/console-demo-path.md): clicks the ten steps and fails on
// any console error, failed request, or horizontal overflow (page level or a table scrolling sideways).
//   node e2e/demo-path.mjs [--base http://127.0.0.1:8765] [--presentation] [--skip-verify]
// Exit code 0 = clean, 1 = problems (listed).
import { chromium } from "playwright";

const arg = (k, d) => {
  const i = process.argv.indexOf(k);
  return i > 0 ? process.argv[i + 1] : d;
};
const B = arg("--base", "http://127.0.0.1:8765");
const PRES = process.argv.includes("--presentation");
const SKIP_VERIFY = process.argv.includes("--skip-verify");

const b = await chromium.launch();
const ctx = await b.newContext({ viewport: { width: 1366, height: 768 }, acceptDownloads: true });
await ctx.addInitScript((p) => localStorage.setItem("amasca.console.presentation", p ? "1" : "0"), PRES);
const p = await ctx.newPage();
const problems = [];
p.on("console", (m) => m.type() === "error" && problems.push(`console error on ${p.url()}: ${m.text()}`));
p.on("pageerror", (e) => problems.push(`page error on ${p.url()}: ${e.message}`));
p.on("response", (r) => r.status() >= 400 && problems.push(`HTTP ${r.status()} ${r.url()}`));
p.on("requestfailed", (r) => {
  // the SSE / download streams may be aborted on navigation; anything else is a failure
  if (!/\/events$|evidence\.zip$/.test(r.url())) problems.push(`request failed ${r.url()}: ${r.failure()?.errorText}`);
});

async function overflow(step) {
  const o = await p.evaluate(() => {
    const page = document.documentElement.scrollWidth - document.documentElement.clientWidth;
    const tables = [...document.querySelectorAll("table")]
      .map((t) => t.parentElement)
      .filter((c) => c && c.scrollWidth - c.clientWidth > 1 && !c.closest("[role=dialog]")).length;
    return { page, tables };
  });
  if (o.page > 0) problems.push(`${step}: page overflows by ${o.page}px`);
  if (o.tables > 0) problems.push(`${step}: ${o.tables} table(s) scroll sideways`);
}

async function step(n, name, fn) {
  const t0 = Date.now();
  try {
    await fn();
    await p.waitForTimeout(300);
    await overflow(`step ${n}`);
    console.log(`step ${n} ok  ${name} (${Date.now() - t0} ms)`);
  } catch (e) {
    problems.push(`step ${n} (${name}) failed: ${e.message.split("\n")[0]}`);
    console.log(`step ${n} FAILED ${name}`);
  }
}

await step(1, "Overview KPIs", async () => {
  await p.goto(B + "/", { waitUntil: "networkidle" });
  await p.locator('[data-tour="overview-kpis"]').waitFor({ timeout: 15000 });
});
await step(2, "Overview pipeline", async () => {
  await p.locator('[data-tour="overview-pipeline"]').scrollIntoViewIfNeeded();
});
let replayId = null;
await step(3, "Replay a recorded run", async () => {
  await p.getByRole("button", { name: "Replay a recorded run" }).or(p.getByRole("link", { name: "Replay a recorded run" })).first().click();
  await p.locator('[data-tour="replay-banner"]').waitFor({ timeout: 15000 });
  replayId = new URL(p.url()).searchParams.get("replay");
  console.log(`         replay of ${replayId}`);
});
await step(4, "Play at 2x to the end", async () => {
  await p.locator('[data-tour="replay-speed"]').getByRole("button", { name: "2x" }).click();
  await p.getByRole("button", { name: "Skip to the end" }).click();
  await p.getByRole("link", { name: /Run details/ }).first().waitFor({ timeout: 30000 });
});
await step(5, "Run details", async () => {
  await p.getByRole("link", { name: /Run details/ }).first().click();
  await p.locator('[data-tour="run-findings"]').waitFor({ timeout: 15000 });
});
await step(6, "Download evidence", async () => {
  const [dl] = await Promise.all([p.waitForEvent("download", { timeout: 60000 }), p.locator('[data-tour="download-evidence"]').click()]);
  const path = await dl.path();
  const { statSync } = await import("node:fs");
  const size = statSync(path).size;
  if (size < 1000) throw new Error(`evidence zip is only ${size} bytes`);
  console.log(`         ${dl.suggestedFilename()} ${size} bytes`);
});
await step(7, "Verify registry", async () => {
  if (SKIP_VERIFY) return console.log("         skipped (--skip-verify)");
  await p.locator('[data-tour="verify-registry"]').click();
  const res = p.getByText(/Registry verification passed|Registry verification did not pass|No verification result/).first();
  await res.waitFor({ timeout: 180000 });
  console.log(`         ${(await res.textContent())?.trim()}`);
});
await step(8, "Verification", async () => {
  await p.getByRole("link", { name: "Verification" }).first().click();
  await p.locator('[data-tour="verification-kpis"]').waitFor({ timeout: 15000 });
});
await step(9, "Models", async () => {
  await p.getByRole("link", { name: "Models" }).first().click();
  await p.locator('[data-tour="models-comparison"]').waitFor({ timeout: 15000 });
});
await step(10, "Dataset", async () => {
  await p.getByRole("link", { name: "Dataset" }).first().click();
  await p.locator('[data-tour="dataset-funnel"]').waitFor({ timeout: 15000 });
});

await b.close();
if (problems.length) {
  console.log(`\n${problems.length} problem(s):\n` + problems.join("\n"));
  process.exit(1);
}
console.log("\ndemo path clean: no console errors, no failed requests, no overflow");
