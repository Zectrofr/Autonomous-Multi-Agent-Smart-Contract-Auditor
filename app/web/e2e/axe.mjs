// Accessibility check (local only): axe-core on every console view; prints serious / critical violations.
//   node e2e/axe.mjs [run_id]   (console running at http://127.0.0.1:8765)
import { chromium } from "playwright";
import { AxeBuilder } from "@axe-core/playwright";
const B = "http://127.0.0.1:8765";
const R = process.argv[2] ?? "console-20261218-011557-sb-multiowned-fa";
const pages = ["/", "/audit", "/audit?mode=replay", "/dataset", "/models", "/verification", "/runs", `/runs/${R}`,
  `/runs/${R}?tab=sequence`, "/help"];
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce" })).newPage();
let total = 0;
const byRule = {};
for (const u of pages) {
  await p.goto(B + u, { waitUntil: "networkidle" });
  await p.waitForTimeout(1500);
  const res = await new AxeBuilder({ page: p }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const n = bad.reduce((a, v) => a + v.nodes.length, 0);
  total += n;
  for (const v of bad) {
    byRule[v.id] = (byRule[v.id] ?? 0) + v.nodes.length;
    console.log(`${u}  ${v.impact} ${v.id} x${v.nodes.length}: ${v.nodes.slice(0, 3).map((x) => x.target.join(" ")).join(" | ")}`);
  }
}
console.log("serious/critical nodes:", total, JSON.stringify(byRule));
await b.close();
