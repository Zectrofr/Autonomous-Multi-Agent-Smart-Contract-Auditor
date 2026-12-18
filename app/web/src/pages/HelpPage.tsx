import * as React from "react";
import { Link, useLocation } from "react-router-dom";
import {
  BookOpen,
  Check,
  Database,
  GraduationCap,
  Keyboard,
  Layers,
  ListOrdered,
  ScanSearch,
  ShieldCheck,
  Stamp,
  Workflow,
  X,
} from "lucide-react";
import { PageHeader, Panel, Term } from "@/components";
import { PipelineDiagram, type PipelineNode } from "@/components/console/PipelineDiagram";
import { DataSources } from "@/components/understanding/DataSources";
import { GLOSSARY, type GlossaryKey } from "@/lib/glossary";

const SECTIONS = [
  { id: "pipeline", label: "Pipeline" },
  { id: "claims", label: "Shows / does not claim" },
  { id: "data-sources", label: "Data sources" },
  { id: "shortcuts", label: "Keyboard" },
  { id: "glossary", label: "Glossary" },
] as const;

/** The pipeline with where each step's figures are shown (no figures here: they live on the linked pages). */
const NODES: PipelineNode[] = [
  {
    id: "scan",
    title: "Scan",
    caption: (
      <>
        Static analysers report <Term k="finding">findings</Term> per source: warnings, not results.
      </>
    ),
    icon: ScanSearch,
    valueLabel: "Figures: Dataset",
  },
  {
    id: "rank",
    title: "Rank",
    caption: (
      <>
        A trained model orders findings by <Term k="model_score">score</Term>: a prediction, never a verdict.
      </>
    ),
    icon: ListOrdered,
    valueLabel: "Figures: Models",
  },
  {
    id: "check",
    title: "Check sequence",
    caption: (
      <>
        An agent proposes a check sequence (<Term k="actor">actor</Term>, call, value) for a top finding.
      </>
    ),
    icon: Workflow,
    valueLabel: "Figures: Runs",
  },
  {
    id: "verify",
    title: "Verify",
    caption: (
      <>
        An <Term k="oracle">independent oracle</Term> and two fresh replays with matching{" "}
        <Term k="replay_digest">digests</Term> decide{" "}
        <Term k="CONFIRMED">Confirmed</Term>.
      </>
    ),
    icon: ShieldCheck,
    valueLabel: "Figures: Runs, Verification",
  },
  {
    id: "registry",
    title: "Registry",
    caption: (
      <>
        <Term k="evidence_manifest">Evidence manifest</Term> hashes become <Term k="registry_record">registry records</Term>{" "}
        that can be re-verified.
      </>
    ),
    icon: Stamp,
    valueLabel: "Figures: Run detail",
  },
  {
    id: "learn",
    title: "Learn",
    caption: (
      <>
        Verifier outcomes are frozen into a <Term k="label_snapshot">label snapshot</Term> for retraining.
      </>
    ),
    icon: GraduationCap,
    valueLabel: "Figures: Verification, Models",
  },
];

const SHOWS: React.ReactNode[] = [
  "Figures read from the recorded artifacts and corpus files, with the files behind each block listed under Sources.",
  <>
    Per finding, the recorded outcome: Confirmed, <Term k="UNCONFIRMED">No violation established</Term>,{" "}
    <Term k="VERIFIED_NEGATIVE_SCOPE">Verified negative (scoped)</Term> or <Term k="no_verdict">Not tested (unknown)</Term>.
  </>,
  <>
    The evidence behind a confirmed finding: the check sequence, both replay digests, the evidence manifest and its
    registry record.
  </>,
  <>
    Ranking quality of the models as <Term k="pr_auc">PR-AUC</Term> with a 95%{" "}
    <Term k="family_ci">family bootstrap interval</Term>, next to the severity and random baselines.
  </>,
  <>
    Reference cases: the <Term k="reference_trigger">reference trigger</Term> outcome on each{" "}
    <Term k="faulty_patched">faulty / patched fixture</Term> and its <Term k="variant">variants</Term>.
  </>,
];

const NOT_CLAIMED: React.ReactNode[] = [
  "No safety claim. Nothing here says a contract is safe, secure or free of defects.",
  "Model scores rank findings for testing; they do not verify anything and are not a probability of a defect.",
  "Unknown is not negative: not tested, not testable, timed out, failed or no result is never counted as a negative or a pass.",
  "No violation established is not safe: nothing was established within the budget.",
  "Verified negative (scoped) covers one stated property and scope, not the contract as a whole.",
  "A scanner finding is a warning, not a result, until the verifier confirms it.",
];

const SHORTCUTS: { keys: string[]; action: string; or?: boolean }[] = [
  { keys: ["Ctrl", "K"], action: "Open the command palette" },
  { keys: ["Up", "Down"], or: true, action: "Move between sidebar links (when a sidebar link has focus)" },
  { keys: ["Home", "End"], or: true, action: "First / last sidebar link" },
  { keys: ["Esc"], action: "Close the open dialog or sheet" },
  { keys: ["Tab"], action: "Next control; the first Tab on a page offers a skip link to the main content" },
  { keys: ["Shift", "Tab"], action: "Previous control" },
  { keys: ["Enter"], action: "Activate the focused link, button or table row" },
];

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="inline-flex h-7 min-w-[28px] items-center justify-center rounded-sm border border-border-strong bg-surface-2 px-2 font-mono text-sm text-fg">
      {children}
    </kbd>
  );
}

/** Scroll to the section named in the URL hash (React Router does not do this by itself). */
function useHashScroll() {
  const { hash } = useLocation();
  React.useEffect(() => {
    if (!hash) return;
    const id = decodeURIComponent(hash.slice(1));
    const t = window.setTimeout(() => {
      const el = document.getElementById(id);
      if (el) {
        el.scrollIntoView({ block: "start" });
        if (el.tabIndex < 0 && !el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
        el.focus({ preventScroll: true });
      }
    }, 0);
    return () => window.clearTimeout(t);
  }, [hash]);
}

export default function HelpPage() {
  useHashScroll();
  const keys = Object.keys(GLOSSARY) as GlossaryKey[];
  return (
    <>
      <PageHeader
        title="Help"
        description="What this console shows, what it does not claim, where its figures come from, and how to use it."
      />
      <div className="flex flex-col gap-6">
        <nav aria-label="Help sections" className="flex flex-wrap gap-2">
          {SECTIONS.map((s) => (
            <Link
              key={s.id}
              to={{ hash: `#${s.id}` }}
              className="rounded-md border border-border-strong px-3 py-1.5 text-sm font-medium text-fg-muted hover:bg-surface-2 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              {s.label}
            </Link>
          ))}
        </nav>

        <Panel
          id="pipeline"
          className="scroll-mt-24"
          title="The pipeline"
          icon={Layers}
          description={
            <>
              Scan, rank, generate a <Term k="check_sequence">check sequence</Term>, verify by fresh replay, record, learn.
              Each step writes its outputs under artifacts/&lt;run_id&gt;/; the pages named under each step show its figures.
            </>
          }
        >
          <PipelineDiagram nodes={NODES} feedbackLabel="verifier labels feed the next ranking model" />
        </Panel>

        <Panel
          id="claims"
          className="scroll-mt-24"
          title="What this console shows, and what it does not claim"
          icon={BookOpen}
        >
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <section aria-labelledby="shows-h" className="flex flex-col gap-3">
              <h3 id="shows-h" className="eyebrow">
                Shows
              </h3>
              <ul className="flex flex-col gap-2.5">
                {SHOWS.map((t, i) => (
                  <li key={i} className="flex gap-3 text-base text-fg-muted">
                    <Check className="mt-1 h-4 w-4 shrink-0 text-accent" aria-hidden />
                    <span>{t}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section aria-labelledby="not-h" className="flex flex-col gap-3">
              <h3 id="not-h" className="eyebrow">
                Does not claim
              </h3>
              <ul className="flex flex-col gap-2.5">
                {NOT_CLAIMED.map((t, i) => (
                  <li key={i} className="flex gap-3 text-base text-fg-muted">
                    <X className="mt-1 h-4 w-4 shrink-0 text-fg-subtle" aria-hidden />
                    <span>{t}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </Panel>

        <Panel
          id="data-sources"
          className="scroll-mt-24"
          title="Data sources"
          icon={Database}
          description="Each page reads one API endpoint. The counts below come from the live responses; Sources lists the files each response was read from."
        >
          <DataSources />
        </Panel>

        <Panel id="shortcuts" className="scroll-mt-24" title="Keyboard" icon={Keyboard}>
          <table className="w-full text-sm">
            <caption className="sr-only">Keyboard shortcuts</caption>
            <thead>
              <tr className="text-left">
                <th className="eyebrow w-[220px] border-b border-border py-2 pr-4 font-semibold">Keys</th>
                <th className="eyebrow border-b border-border py-2 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody>
              {SHORTCUTS.map((s) => (
                <tr key={s.action} className="border-b border-border/60">
                  <td className="py-2.5 pr-4">
                    <span className="flex items-center gap-1.5">
                      {s.keys.map((k, i) => (
                        <React.Fragment key={k}>
                          {i > 0 ? <span className="text-fg-subtle">{s.or ? "or" : "+"}</span> : null}
                          <Kbd>{k}</Kbd>
                        </React.Fragment>
                      ))}
                    </span>
                  </td>
                  <td className="py-2.5 text-base text-fg-muted">{s.action}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="help-text mt-3 text-sm text-fg-subtle">
            "Up" and "Down" are the arrow keys. No single-key shortcuts are bound, so typing in a field never triggers
            an action.
          </p>
        </Panel>

        <Panel
          id="glossary"
          className="scroll-mt-24"
          title="Glossary"
          icon={BookOpen}
          description="The terms used across the console. Underlined terms on other pages show the same definition on hover or focus."
        >
          <dl className="grid grid-cols-1 gap-x-8 gap-y-4 xl:grid-cols-2">
            {keys.map((k) => (
              <div key={k} id={`glossary-${k}`} className="scroll-mt-24 flex min-w-0 flex-col gap-1 border-l-2 border-border pl-4">
                <dt className="font-semibold text-fg">{GLOSSARY[k].term}</dt>
                <dd className="text-base text-fg-muted">{GLOSSARY[k].definition}</dd>
              </div>
            ))}
          </dl>
        </Panel>
      </div>
    </>
  );
}
