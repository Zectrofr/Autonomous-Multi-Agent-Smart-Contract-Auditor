import * as React from "react";
import { cn } from "@/lib/utils";

export interface PanelProps extends Omit<React.HTMLAttributes<HTMLElement>, "title" | "about"> {
  title?: React.ReactNode;
  description?: React.ReactNode;
  /** Right-aligned header content (buttons, tabs, filters). */
  actions?: React.ReactNode;
  /** Footer content, typically <SourcesFootnote/>. */
  footer?: React.ReactNode;
  /** Remove body padding (for edge-to-edge tables and code). */
  flush?: boolean;
  icon?: React.ComponentType<{ className?: string }>;
  /** Longer explanation, shown behind an "About this" disclosure (hidden in presentation mode). */
  about?: React.ReactNode;
}

/** "About this" disclosure for explanations longer than about three lines. Hidden in presentation mode. */
export function About({ children, className, label = "About this" }: { children: React.ReactNode; className?: string; label?: string }) {
  return (
    <details className={cn("help-text group text-base text-fg-muted", className)}>
      <summary className="cursor-pointer select-none text-sm font-medium text-fg-muted hover:text-fg">{label}</summary>
      <div className="measure mt-2 flex flex-col gap-2">{children}</div>
    </details>
  );
}

/** Card section used for every block of content on a page. */
export function Panel({ title, description, actions, footer, flush, icon: Icon, about, className, children, ...rest }: PanelProps) {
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
            {description ? <p className="measure text-base text-fg-muted">{description}</p> : null}
            {about ? <About>{about}</About> : null}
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
