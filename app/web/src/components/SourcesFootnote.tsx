import * as React from "react";
import { ChevronRight, FileText, FileX } from "lucide-react";
import { sourcePaths } from "@/lib/api";
import { cn } from "@/lib/utils";

export interface SourcesFootnoteProps {
  /** A whole API response (string entries of `sources` are used) or an explicit list. */
  response?: { sources?: unknown; source_paths?: unknown; missing?: unknown } | null;
  sources?: string[];
  missing?: string[];
  defaultOpen?: boolean;
  className?: string;
}

/** Collapsible list of the files a view was read from, plus any that were missing. */
export function SourcesFootnote({ response, sources, missing, defaultOpen = false, className }: SourcesFootnoteProps) {
  const [open, setOpen] = React.useState(defaultOpen);
  const id = React.useId();
  const paths = sources ?? sourcePaths(response ?? undefined);
  const miss =
    missing ?? (Array.isArray(response?.missing) ? (response!.missing as unknown[]).filter((m): m is string => typeof m === "string") : []);
  if (!paths.length && !miss.length) return null;
  return (
    <div className={cn("text-sm", className)}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1.5 rounded-sm text-fg-subtle transition-colors hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <ChevronRight className={cn("h-4 w-4 transition-transform", open && "rotate-90")} aria-hidden />
        Sources ({paths.length})
        {miss.length ? <span className="text-unknown-fg">, missing ({miss.length})</span> : null}
      </button>
      {/* always rendered: hidden on screen until opened, always listed in print */}
      {paths.length || miss.length ? (
        <ul id={id} className={cn("mt-2 flex-col gap-1 pl-6", open ? "flex" : "hidden print:flex")}>
          {paths.map((p) => (
            <li key={`s-${p}`} className="flex items-start gap-2 text-fg-muted">
              <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
              <code className="break-all font-mono text-xs leading-5">{p}</code>
            </li>
          ))}
          {miss.map((p) => (
            <li key={`m-${p}`} className="flex items-start gap-2 text-unknown-fg">
              <FileX className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
              <code className="break-all font-mono text-xs leading-5">{p}</code>
              <span className="text-xs">(missing)</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
