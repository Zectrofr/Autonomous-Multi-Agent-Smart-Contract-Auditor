import * as React from "react";

export interface TooltipRow {
  label: React.ReactNode;
  value: React.ReactNode;
  swatch?: string;
}

/** Visual body for Recharts tooltips; use inside a `content` render function. */
export function ChartTooltipBox({ title, rows }: { title?: React.ReactNode; rows: TooltipRow[] }) {
  return (
    <div className="min-w-[160px] rounded-md border border-border-strong bg-surface-3/95 px-3 py-2 text-sm shadow-card backdrop-blur">
      {title !== undefined ? <div className="mb-1 font-semibold text-fg">{title}</div> : null}
      <div className="flex flex-col gap-0.5">
        {rows.map((r, i) => (
          <div key={i} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-2 text-fg-muted">
              {r.swatch ? <span className="h-2.5 w-2.5 rounded-sm" style={{ background: r.swatch }} /> : null}
              {r.label}
            </span>
            <span className="tabular font-medium text-fg">{r.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
