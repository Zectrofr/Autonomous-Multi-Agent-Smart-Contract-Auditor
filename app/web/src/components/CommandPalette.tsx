/**
 * Command palette (Ctrl+K / Cmd+K): go to any page, open any recorded run by id, replay the default recorded
 * run, toggle Presentation mode. Runs come from GET /api/runs; nothing is invented.
 */
import * as React from "react";
import { useNavigate } from "react-router-dom";
import { Activity, CornerDownLeft, History, Presentation, Search } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useRuns } from "@/lib/api";
import { defaultReplayRun } from "@/lib/run";
import { NAV } from "@/nav";
import { cn } from "@/lib/utils";

interface Command {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon: React.ComponentType<{ className?: string }>;
  run: () => void;
}

export function CommandPalette({
  open,
  onOpenChange,
  onTogglePresentation,
  presentation,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onTogglePresentation: () => void;
  presentation: boolean;
}) {
  const navigate = useNavigate();
  const runs = useRuns({ enabled: open });
  const [q, setQ] = React.useState("");
  const [active, setActive] = React.useState(0);
  const listRef = React.useRef<HTMLUListElement>(null);

  React.useEffect(() => {
    if (open) {
      setQ("");
      setActive(0);
    }
  }, [open]);

  const go = (fn: () => void) => () => {
    onOpenChange(false);
    fn();
  };

  const commands = React.useMemo<Command[]>(() => {
    const out: Command[] = NAV.map((n) => ({
      id: `page:${n.to}`,
      group: "Pages",
      label: n.label,
      hint: n.hint,
      icon: n.icon,
      run: go(() => navigate(n.to)),
    }));
    const def = defaultReplayRun(runs.data);
    out.push({
      id: "replay-default",
      group: "Actions",
      label: "Replay the default recorded run",
      hint: def ? def.run_id : runs.isPending ? "loading runs" : "no recorded run",
      icon: History,
      run: go(() => navigate(def ? `/audit?replay=${encodeURIComponent(def.run_id)}` : "/audit?mode=replay")),
    });
    out.push({
      id: "presentation",
      group: "Actions",
      label: presentation ? "Turn Presentation mode off" : "Turn Presentation mode on",
      hint: "larger text, help text hidden",
      icon: Presentation,
      run: go(onTogglePresentation),
    });
    for (const r of runs.data ?? []) {
      out.push({
        id: `run:${r.run_id}`,
        group: "Runs",
        label: r.run_id,
        hint: [r.model, r.stub ? "stub run" : null, r.has_report ? null : "no report yet"].filter(Boolean).join(" · ") || undefined,
        icon: Activity,
        run: go(() => navigate(`/runs/${encodeURIComponent(r.run_id)}`)),
      });
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runs.data, runs.isPending, presentation, navigate]);

  const filtered = React.useMemo(() => {
    const t = q.trim().toLowerCase();
    if (!t) return commands.filter((c) => c.group !== "Runs").concat(commands.filter((c) => c.group === "Runs").slice(0, 8));
    return commands.filter((c) => `${c.label} ${c.hint ?? ""} ${c.group}`.toLowerCase().includes(t)).slice(0, 50);
  }, [commands, q]);

  React.useEffect(() => setActive(0), [q]);
  React.useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-idx="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(filtered.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      filtered[active]?.run();
    }
  };

  let lastGroup = "";
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="top-[20%] max-w-xl translate-y-0 gap-0 p-0" onKeyDown={onKeyDown}>
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <DialogDescription className="sr-only">Type to filter pages, runs and actions; arrow keys to move, Enter to open.</DialogDescription>
        <div className="flex items-center gap-3 border-b border-border pl-4 pr-12">
          <Search className="h-4 w-4 shrink-0 text-fg-subtle" aria-hidden />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Go to a page, open a run by id, replay, Presentation…"
            aria-label="Command"
            role="combobox"
            aria-expanded
            aria-controls="command-list"
            aria-activedescendant={filtered[active] ? `cmd-${active}` : undefined}
            className="h-12 w-full bg-transparent text-base text-fg placeholder:text-fg-subtle focus:outline-none"
          />
        </div>
        <ul id="command-list" ref={listRef} role="listbox" aria-label="Commands" className="max-h-[360px] overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <li className="px-3 py-6 text-center text-sm text-fg-muted">
              {runs.isPending ? "Loading runs…" : "No page, run or action matches."}
            </li>
          ) : null}
          {filtered.map((c, i) => {
            const header = c.group !== lastGroup ? c.group : null;
            lastGroup = c.group;
            return (
              <React.Fragment key={c.id}>
                {header ? <li role="presentation" className="eyebrow px-3 pb-1 pt-3">{header}</li> : null}
                <li
                  id={`cmd-${i}`}
                  data-idx={i}
                  role="option"
                  aria-selected={i === active}
                  onMouseMove={() => setActive(i)}
                  onClick={c.run}
                  className={cn(
                    "flex cursor-pointer items-center gap-3 rounded-md px-3 py-2",
                    i === active ? "bg-accent/10 text-fg" : "text-fg-muted",
                  )}
                >
                  <c.icon className={cn("h-4 w-4 shrink-0", i === active ? "text-accent" : "text-fg-subtle")} />
                  <span className={cn("min-w-0 truncate text-sm", c.group === "Runs" && "font-mono")}>{c.label}</span>
                  {c.hint ? <span className="ml-auto min-w-0 shrink truncate text-xs text-fg-subtle">{c.hint}</span> : null}
                  {i === active ? <CornerDownLeft className="h-3.5 w-3.5 shrink-0 text-fg-subtle" aria-hidden /> : null}
                </li>
              </React.Fragment>
            );
          })}
        </ul>
      </DialogContent>
    </Dialog>
  );
}
