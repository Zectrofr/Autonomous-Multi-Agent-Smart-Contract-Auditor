import * as React from "react";
import { cn } from "@/lib/utils";

export interface PanelProps extends Omit<React.HTMLAttributes<HTMLElement>, "title"> {
  title?: React.ReactNode;
  description?: React.ReactNode;
  /** Right-aligned header content (buttons, tabs, filters). */
  actions?: React.ReactNode;
  /** Footer content, typically <SourcesFootnote/>. */
  footer?: React.ReactNode;
  /** Remove body padding (for edge-to-edge tables and code). */
  flush?: boolean;
  icon?: React.ComponentType<{ className?: string }>;
}

/** Card section used for every block of content on a page. */
export function Panel({ title, description, actions, footer, flush, icon: Icon, className, children, ...rest }: PanelProps) {
  const headingId = React.useId();
  return (
    <section
      aria-labelledby={title ? headingId : undefined}
      className={cn("flex min-w-0 flex-col rounded-card border border-border bg-surface shadow-card", className)}
      {...rest}
    >
      {title || actions ? (
        <header className="flex flex-wrap items-start justify-between gap-3 px-6 pb-4 pt-5">
          <div className="flex min-w-0 flex-col gap-1">
            {title ? (
              <h2 id={headingId} className="flex items-center gap-2 text-lg font-semibold leading-tight text-fg">
                {Icon ? <Icon className="h-[18px] w-[18px] text-fg-subtle" aria-hidden /> : null}
                {title}
              </h2>
            ) : null}
            {description ? <p className="text-sm text-fg-muted">{description}</p> : null}
          </div>
          {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
        </header>
      ) : null}
      <div className={cn("min-w-0 flex-1", flush ? "" : "px-6 pb-6", !title && !actions && !flush && "pt-6")}>
        {children}
      </div>
      {footer ? <footer className="border-t border-border px-6 py-3">{footer}</footer> : null}
    </section>
  );
}

/** Alias: some pages read better with "Section". */
export const Section = Panel;
