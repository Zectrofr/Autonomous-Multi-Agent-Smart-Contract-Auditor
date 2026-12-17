import * as React from "react";
import { cn } from "@/lib/utils";
import { useTopBar } from "./topbar";

export interface PageHeaderProps {
  title: string;
  /** One or two sentences under the title. */
  description?: React.ReactNode;
  /** Small label above the title (e.g. "Run"). */
  eyebrow?: React.ReactNode;
  /** Right-aligned controls. */
  actions?: React.ReactNode;
  /** Text for the top bar subtitle slot (e.g. a run id or data freshness). */
  subtitle?: React.ReactNode;
  /** Extra content below the title row (tabs, meta chips). */
  children?: React.ReactNode;
  className?: string;
}

export function PageHeader({ title, description, eyebrow, actions, subtitle, children, className }: PageHeaderProps) {
  useTopBar({ subtitle }, [subtitle]);
  React.useEffect(() => {
    const prev = document.title;
    document.title = `${title} | AMASCA Console`;
    return () => {
      document.title = prev;
    };
  }, [title]);
  return (
    <header className={cn("flex flex-col gap-4 pb-6", className)}>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex min-w-0 max-w-4xl flex-col gap-2">
          {eyebrow ? <div className="eyebrow text-accent">{eyebrow}</div> : null}
          <h1 className="text-title text-fg">{title}</h1>
          {description ? <p className="measure text-base text-fg-muted">{description}</p> : null}
        </div>
        {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
      {children}
    </header>
  );
}
