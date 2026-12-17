/**
 * Loading, empty, error and not-available states.
 * Use these instead of ad-hoc text so every page reads the same way.
 */
import * as React from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { CircleDashed, Inbox, RefreshCw, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export interface EmptyStateProps {
  title: string;
  description?: React.ReactNode;
  icon?: React.ComponentType<{ className?: string }>;
  action?: React.ReactNode;
  className?: string;
  /** Tighter padding for use inside tables / panels. */
  compact?: boolean;
}

export function EmptyState({ title, description, icon: Icon = Inbox, action, className, compact }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-card border border-dashed border-border-strong text-center",
        compact ? "px-6 py-8" : "px-8 py-16",
        className,
      )}
    >
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-surface-2 text-fg-subtle">
        <Icon className="h-6 w-6" aria-hidden />
      </div>
      <div className="flex max-w-lg flex-col gap-1">
        <p className="text-lg font-semibold text-fg">{title}</p>
        {description ? <div className="text-sm text-fg-muted">{description}</div> : null}
      </div>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

export interface ErrorStateProps {
  title?: string;
  error?: unknown;
  onRetry?: () => void;
  className?: string;
  compact?: boolean;
}

function errorMessage(e: unknown): string | null {
  if (!e) return null;
  if (e instanceof Error) return e.message;
  if (typeof e === "string") return e;
  try {
    return JSON.stringify(e);
  } catch {
    return String(e);
  }
}

/** A failed request. The data behind it is unknown; it is not an empty result. */
export function ErrorState({ title = "Could not load this data", error, onRetry, className, compact }: ErrorStateProps) {
  const msg = errorMessage(error);
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-card border border-dashed border-unknown/60 bg-unknown/5 text-center",
        compact ? "px-6 py-8" : "px-8 py-14",
        className,
      )}
    >
      <TriangleAlert className="h-7 w-7 text-unknown-fg" aria-hidden />
      <div className="flex max-w-xl flex-col gap-1">
        <p className="text-lg font-semibold text-fg">{title}</p>
        <p className="text-sm text-fg-muted">The values behind this view are unknown until the request succeeds.</p>
        {msg ? (
          <pre className="mt-2 max-h-32 overflow-auto whitespace-pre-wrap break-all rounded-md bg-surface-2 px-3 py-2 text-left font-mono text-xs text-fg-muted">
            {msg}
          </pre>
        ) : null}
      </div>
      {onRetry ? (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw aria-hidden />
          Retry
        </Button>
      ) : null}
    </div>
  );
}

/** Block skeletons: `lines` text rows, or a single block of a given height. */
export function SkeletonBlock({
  lines,
  height,
  className,
}: {
  lines?: number;
  height?: number | string;
  className?: string;
}) {
  if (lines) {
    return (
      <div className={cn("flex flex-col gap-2.5", className)} aria-busy="true" aria-label="Loading">
        {Array.from({ length: lines }).map((_, i) => (
          <Skeleton key={i} className="h-4" style={{ width: `${100 - ((i * 17) % 40)}%` }} />
        ))}
      </div>
    );
  }
  return (
    <Skeleton
      className={cn("w-full", className)}
      style={{ height: height ?? 160 }}
      aria-busy="true"
      aria-label="Loading"
    />
  );
}

/**
 * Inline marker for a value that is absent. Optionally names the missing file(s).
 * Never substitute 0 or a dash for an absent value; use this.
 */
export function NotAvailable({
  missing,
  className,
  label = "not available",
}: {
  missing?: string | string[] | null;
  className?: string;
  label?: string;
}) {
  const paths = missing ? (Array.isArray(missing) ? missing : [missing]) : [];
  const node = (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm border border-dashed border-unknown/50 px-1.5 text-sm font-medium italic text-unknown-fg",
        className,
      )}
      tabIndex={paths.length ? 0 : undefined}
    >
      <CircleDashed className="h-3.5 w-3.5 not-italic" aria-hidden />
      {label}
    </span>
  );
  if (!paths.length) return node;
  return (
    <SimpleTooltip
      content={
        <div className="flex flex-col gap-1">
          <span className="text-xs text-fg-muted">Missing input</span>
          {paths.map((p) => (
            <code key={p} className="break-all font-mono text-xs">
              {p}
            </code>
          ))}
        </div>
      }
    >
      {node}
    </SimpleTooltip>
  );
}

/**
 * Renders loading / error / content for a TanStack query in one line:
 *   <QueryBoundary query={q} skeleton={<SkeletonBlock height={240}/>}>{(data) => ...}</QueryBoundary>
 */
export function QueryBoundary<T>({
  query,
  skeleton,
  errorTitle,
  children,
  isEmpty,
  empty,
}: {
  query: UseQueryResult<T, Error>;
  skeleton?: React.ReactNode;
  errorTitle?: string;
  isEmpty?: (data: T) => boolean;
  empty?: React.ReactNode;
  children: (data: T) => React.ReactNode;
}) {
  if (query.isPending) return <>{skeleton ?? <SkeletonBlock lines={4} />}</>;
  if (query.isError)
    return <ErrorState title={errorTitle} error={query.error} onRetry={() => void query.refetch()} />;
  const data = query.data as T;
  if (isEmpty && isEmpty(data)) return <>{empty ?? <EmptyState title="Nothing recorded yet" />}</>;
  return <>{children(data)}</>;
}
