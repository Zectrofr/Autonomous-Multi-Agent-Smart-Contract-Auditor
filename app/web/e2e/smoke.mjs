// Smoke check: load every console page and report console errors and failed requests.
//   node e2e/smoke.mjs [run_id]   (console running at http://127.0.0.1:8765)
import { chromium } from "playwright";
const B = "http://127.0.0.1:8765";
const R = process.argv[2] ?? "console-20261218-061226-sb-multiowned-fa";
const pages = ["/", "/audit", `/audit?mode=replay`, "/dataset", "/models", "/verification", "/runs", `/runs/${R}`, "/help"];
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 1366, height: 768 } })).newPage();
const errs = [];
p.on("console", (m) => { if (m.type() === "error") errs.push(`${p.url()}: ${m.text()}`); });
p.on("pageerror", (e) => errs.push(`${p.url()}: pageerror ${e.message}`));
p.on("response", (r) => { if (r.status() >= 400) errs.push(`${r.status()} ${r.url()}`); });
for (const u of pages) {
  await p.goto(B + u, { waitUntil: "networkidle" });
  await p.waitForFunction(() => !document.querySelector('[aria-busy="true"]'), null, { timeout: 30000 }).catch(() => errs.push(`${u}: still loading after 30 s`));
  const h1 = await p.locator("h1").first().textContent().catch(() => null);
  const alerts = await p.locator('[role=alert]').count();
  console.log(`${u} -> h1 "${h1}" alerts ${alerts}`);
}
await p.goto(B + "/audit?mode=replay", { waitUntil: "networkidle" });
console.log("default replay banner:", await p.getByText("Replay of", { exact: false }).first().textContent().catch(() => "none"));
console.log(errs.length ? errs.join("\n") : "no console errors, no failed requests");
await b.close();
