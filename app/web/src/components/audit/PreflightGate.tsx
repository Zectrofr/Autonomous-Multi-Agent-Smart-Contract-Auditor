/**
 * Service checks before a real run (GET /api/preflight, the same checks POST /api/audit makes).
 * Only an explicit `ok: false` for Ollama or Docker blocks the Run button; `ok: null` means
 * "not checked" and is shown neutral, never as a failure.
 */
import { History, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Preflight } from "@/lib/api";

export interface PreflightBlock {
  component: string;
  detail: string;
}

/**
 * Services whose check failed (ok === false), as POST /api/audit gates them: Ollama only for the ollama
 * provider, Docker always. Foundry is informational here (the server does not gate on it).
 */
export function preflightBlocks(p: Preflight | undefined | null, provider: string): PreflightBlock[] {
  if (!p || p.stub) return [];
  const out: PreflightBlock[] = [];
  if (provider === "ollama" && p.ollama?.ok === false) out.push({ component: "Ollama", detail: p.ollama.detail });
  if (p.docker?.ok === false) out.push({ component: "Docker", detail: p.docker.detail });
  return out;
}

export function PreflightGate({
  blocks,
  onReplay,
}: {
  blocks: PreflightBlock[];
  onReplay: () => void;
}) {
  if (!blocks.length) return null;
  return (
    <div
      role="status"
      className="flex flex-col gap-2 rounded-md border border-dashed border-unknown/60 bg-unknown/5 px-4 py-3"
      data-testid="preflight-block"
    >
      <p className="flex items-start gap-2 text-sm font-semibold text-unknown-fg">
        <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        Run is disabled: a service the pipeline needs is not available.
      </p>
      <ul className="flex flex-col gap-1 pl-6 text-sm">
        {blocks.map((b) => (
          <li key={b.component}>
            <span className="font-semibold text-fg">{b.component}:</span> <span className="text-fg-muted">{b.detail}</span>
          </li>
        ))}
      </ul>
      <div className="pl-6">
        <Button size="sm" variant="secondary" onClick={onReplay}>
          <History aria-hidden />
          Replay a recorded run
        </Button>
      </div>
    </div>
  );
}
