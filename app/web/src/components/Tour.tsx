/**
 * Guided tour: the ten steps of docs/member1/console-demo-path.md, each with a small callout. Every figure in a
 * callout is read live from the API (never from the doc); a missing value reads "not available". The target of a
 * step is the element with data-tour="<id>" on that page (outlined when present). Next / Back / Exit, arrow keys,
 * Esc. Ends on the Help page.
 */
import * as React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Compass, X } from "lucide-react";
import { useModels, useOverview, useRuns, useVerification, useDataset } from "@/lib/api";
import { defaultReplayRun } from "@/lib/run";
import { formatInt, formatInterval, formatMs, formatScore } from "@/lib/format";
import { VERDICT_LABELS } from "@/lib/verdicts";
import { cn } from "@/lib/utils";

interface Step {
  title: string;
  path: string;
  target: string;
  body: string;
}

const na = "not available";

function useSteps(enabled: boolean): Step[] {
  const ov = useOverview({ enabled });
  const runs = useRuns({ enabled });
  const ver = useVerification({ enabled });
  const mod = useModels({ enabled });
  const ds = useDataset({ enabled });
  const k = ov.data?.kpis;
  const lr = ov.data?.latest_run ?? null;
  const def = defaultReplayRun(runs.data);
  const defId = def?.run_id ?? null;
  const vk = ver.data?.kpis;
  const rr = ver.data?.reference_rerun ?? null;
  const tot = (side: string, key: string) => {
    const t = rr?.totals?.[side];
    return t ? `${formatInt(t[key] ?? 0)} of ${formatInt(t.targets)}` : na;
  };
  const curated = (mod.data?.comparison ?? []).filter((c) => c.pool === "curated_test");
  const arm = (name: string) => {
    const c = curated.find((x) => x.arm === name);
    return c ? `${formatScore(c.mean)} (${formatInterval(c.ci95 ?? null)})` : na;
  };
  const f = ds.data?.funnel;
  const statuses = ds.data?.statuses ?? {};
  const unknownStatuses = Object.entries(statuses).filter(([s, n]) => s !== "scanned" && s !== "ok" && typeof n === "number" && n > 0);
  const vc = def?.verdict_counts ?? null;
  const replayPath = defId ? `/audit?replay=${encodeURIComponent(defId)}` : "/audit?mode=replay";
  const runPath = defId ? `/runs/${encodeURIComponent(defId)}` : "/runs";
  const regOk = lr?.registry?.ok;

  return [
    {
      title: "Overview: the corpus and the results so far",
      path: "/",
      target: "overview-kpis",
      body: `Raw unique sources ${formatInt(k?.inventory)}, scan set ${formatInt(k?.scan_set)}, scanned ${formatInt(k?.scanned)}, scanner findings ${formatInt(k?.findings)}. ${formatInt(k?.validated_cases)} of ${formatInt(k?.cases_total)} reference cases validated; ${formatInt(k?.verifier_positives)} verifier positives (snapshot ${k?.latest_snapshot ?? na}).`,
    },
    {
      title: "How the pipeline works",
      path: "/",
      target: "overview-pipeline",
      body: `Rank uses the promoted ${k?.promoted?.C1?.model_id ?? "C1 model (not available)"}. Latest real run ${lr?.run_id ?? na}: ${formatInt(lr?.attempts)} attempt(s), ${VERDICT_LABELS.CONFIRMED} ${formatInt(lr?.verdicts?.CONFIRMED ?? (lr ? 0 : null))}; registry check ${regOk === true ? "passed" : regOk === false ? "did not pass" : "unknown"}, ${formatInt(lr?.registry?.records)} record(s).`,
    },
    {
      title: "Replay a recorded run",
      path: replayPath,
      target: "replay-banner",
      body: `This is a replay of ${defId ?? "a recorded run (none found)"}, played with its recorded stage timings. It is not a live run.`,
    },
    {
      title: "Play at 2x",
      path: replayPath,
      target: "replay-speed",
      body: `Press 2x on the replay bar to play the stages at double speed. Recorded outcome of this run, of ${formatInt(def?.findings)} ranked findings: ${VERDICT_LABELS.CONFIRMED} ${formatInt(vc?.CONFIRMED ?? (vc ? 0 : null))}, ${VERDICT_LABELS.none} ${formatInt(vc?.no_verdict ?? (vc ? 0 : null))}. The model score ranks findings; it is not a verdict.`,
    },
    {
      title: "Run details",
      path: runPath,
      target: "run-findings",
      body: `Stages with their times (total ${formatMs(def?.stage_ms_total)}), the ranked findings and outcomes, and each attempt with its check sequence and evidence manifest.`,
    },
    {
      title: "Download evidence",
      path: runPath,
      target: "download-evidence",
      body: "Downloads the run directory as a zip: report, jobs, agent tries, verifier evidence and registry, as written.",
    },
    {
      title: "Verify registry",
      path: runPath,
      target: "verify-registry",
      body: "Re-derives the hashes and re-reads the local registry (about 20 s). Read the result as shown; no result means unknown, not failed.",
    },
    {
      title: "Verification: reference cases",
      path: "/verification",
      target: "verification-kpis",
      body: `${formatInt(vk?.cases_total)} reference cases, ${formatInt(vk?.validated_cases)} validated, ${formatInt(vk?.qualifies_now)} meet the auto criteria now, ${formatInt(vk?.variants_pinned)} of ${formatInt(vk?.variants_total)} variants pinned. Reference re-run ${rr?.run_id ?? na}: faulty fixture ${VERDICT_LABELS.CONFIRMED} ${tot("faulty", "CONFIRMED")}, patched fixture ${VERDICT_LABELS.UNCONFIRMED} ${tot("patched", "UNCONFIRMED")}.`,
    },
    {
      title: "Models: ranking quality",
      path: "/models",
      target: "models-comparison",
      body: `Curated test PR-AUC (area under the precision-recall curve) with its 95% confidence interval, all on the same pool. C1 XGBoost ${arm("C1 XGBoost")}, C2 GNN (graph neural network) ${arm("C2 GNN")}, severity baseline ${arm("severity baseline")}, random baseline ${arm("random baseline")}.`,
    },
    {
      title: "Dataset: the scan funnel",
      path: "/dataset",
      target: "dataset-funnel",
      body: `From ${formatInt(f?.raw_unique ?? null)} raw unique sources to a scan set of ${formatInt(f?.scan_set)} and ${formatInt(f?.scanned)} scanned. ${unknownStatuses.length ? `Sources that did not compile or scan (${unknownStatuses.map(([s, n]) => `${s.replace(/_/g, " ")} ${formatInt(n)}`).join(", ")}) are unknown, not negative.` : "Sources that did not compile or scan are unknown, not negative."}`,
    },
  ];
}

function useTargetRect(selector: string | null, active: boolean) {
  const [rect, setRect] = React.useState<DOMRect | null>(null);
  React.useEffect(() => {
    if (!active || !selector) {
      setRect(null);
      return;
    }
    let scrolled = false;
    const tick = () => {
      const el = document.querySelector<HTMLElement>(`[data-tour="${selector}"]`);
      if (el && !scrolled) {
        const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
        el.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" });
        scrolled = true;
      }
      setRect(el ? el.getBoundingClientRect() : null);
    };
    tick();
    const id = window.setInterval(tick, 250);
    return () => window.clearInterval(id);
  }, [selector, active]);
  return rect;
}

export function Tour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const steps = useSteps(open);
  const [i, setI] = React.useState(0);
  const navigate = useNavigate();
  const loc = useLocation();
  const step = open ? steps[i] : null;
  const rect = useTargetRect(step?.target ?? null, open);

  React.useEffect(() => {
    if (open) setI(0);
  }, [open]);

  // Navigate to the step's page when it differs (path + search).
  React.useEffect(() => {
    if (!step) return;
    if (`${loc.pathname}${loc.search}` !== step.path) navigate(step.path);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step?.path, open, i]);

  const finish = React.useCallback(() => {
    onClose();
    navigate("/help");
  }, [onClose, navigate]);
  const next = React.useCallback(() => (i >= steps.length - 1 ? finish() : setI(i + 1)), [i, steps.length, finish]);
  const back = React.useCallback(() => setI((v) => Math.max(0, v - 1)), []);

  React.useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
      if (e.key === "ArrowRight") {
        e.preventDefault();
        next();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        back();
      } else if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, next, back, onClose]);

  if (!step) return null;
  const pad = 6;
  return (
    <>
      {rect ? (
        <div
          aria-hidden
          className="pointer-events-none fixed z-40 rounded-card ring-2 ring-accent ring-offset-2 ring-offset-bg"
          style={{ top: rect.top - pad, left: rect.left - pad, width: rect.width + pad * 2, height: rect.height + pad * 2 }}
        />
      ) : null}
      <section
        role="dialog"
        aria-modal="false"
        aria-labelledby="tour-title"
        data-testid="tour-callout"
        className="fixed bottom-6 right-6 z-50 flex w-[400px] max-w-[calc(100vw-48px)] flex-col gap-3 rounded-card border border-accent/50 bg-surface p-5 shadow-card"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <Compass className="h-4 w-4 text-accent" aria-hidden />
            <span className="eyebrow">
              Tour · step {i + 1} of {steps.length}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Exit the tour"
            className="rounded-sm text-fg-subtle hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <h2 id="tour-title" className="text-lg font-semibold text-fg">
          {step.title}
        </h2>
        <p className="text-base leading-6 text-fg-muted" aria-live="polite">
          {step.body}
        </p>
        <div className="flex items-center justify-between gap-2 pt-1">
          <span className="text-xs text-fg-subtle">Arrow keys move, Esc exits</span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={back}
              disabled={i === 0}
              className={cn(
                "inline-flex h-8 items-center gap-1 rounded-md border border-border-strong px-3 text-sm text-fg-muted hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                i === 0 && "opacity-50",
              )}
            >
              <ArrowLeft className="h-4 w-4" aria-hidden />
              Back
            </button>
            <button
              type="button"
              onClick={next}
              autoFocus
              className="inline-flex h-8 items-center gap-1 rounded-md bg-accent px-3 text-sm font-semibold text-accent-fg hover:bg-accent-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
            >
              {i >= steps.length - 1 ? "Finish on Help" : "Next"}
              <ArrowRight className="h-4 w-4" aria-hidden />
            </button>
          </div>
        </div>
      </section>
    </>
  );
}
