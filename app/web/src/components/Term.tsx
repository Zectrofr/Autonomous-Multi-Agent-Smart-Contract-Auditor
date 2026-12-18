/**
 * A glossary term with its definition on hover and keyboard focus. Definitions live in lib/glossary.ts.
 *   <Term k="pr_auc">PR-AUC</Term>     (children default to the glossary term)
 */
import type * as React from "react";
import { GLOSSARY, type GlossaryKey } from "@/lib/glossary";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export function Term({ k, children, className }: { k: GlossaryKey; children?: React.ReactNode; className?: string }) {
  const g = GLOSSARY[k];
  return (
    <SimpleTooltip
      content={
        <span className="block max-w-[340px] text-sm leading-5">
          <span className="font-semibold text-fg">{g.term}: </span>
          <span className="text-fg-muted">{g.definition}</span>
        </span>
      }
    >
      <span
        tabIndex={0}
        aria-label={`${typeof children === "string" ? children : g.term}. ${g.definition}`}
        className={cn(
          "cursor-help underline decoration-fg-subtle/60 decoration-dotted underline-offset-4 focus-visible:rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
          className,
        )}
      >
        {children ?? g.term}
      </span>
    </SimpleTooltip>
  );
}
