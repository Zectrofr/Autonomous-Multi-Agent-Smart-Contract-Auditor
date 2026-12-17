import { Bar, BarChart as RBarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatInt } from "@/lib/format";
import { axisProps, barRadiusH, barRadiusV, chartColors, gridProps } from "./theme";
import { ChartTooltipBox } from "./ChartTooltip";

export interface BarDatum {
  label: string;
  value: number | null;
  /** Use the neutral colour instead of the accent (baselines, "other"). */
  muted?: boolean;
  /** Extra tooltip line. */
  note?: string;
}

export interface BarChartProps {
  data: BarDatum[];
  /** "vertical" = columns, "horizontal" = bars from the left. */
  orientation?: "vertical" | "horizontal";
  height?: number;
  format?: (v: number) => string;
  /** Axis label for values (unit), shown in the tooltip. */
  valueLabel?: string;
  /** Width reserved for category labels in horizontal mode. */
  labelWidth?: number;
  ariaLabel?: string;
}

/**
 * Single-series bar chart. Null values are omitted from the plot (never drawn as 0);
 * list them separately with <NotAvailable/> if they matter.
 */
export function BarChart({
  data,
  orientation = "vertical",
  height = 280,
  format = formatInt,
  valueLabel = "Count",
  labelWidth = 140,
  ariaLabel,
}: BarChartProps) {
  const rows = data.filter((d) => typeof d.value === "number" && Number.isFinite(d.value));
  const horizontal = orientation === "horizontal";
  return (
    <div role="img" aria-label={ariaLabel ?? `Bar chart of ${valueLabel}`} style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <RBarChart
          data={rows}
          layout={horizontal ? "vertical" : "horizontal"}
          margin={{ top: 8, right: 16, bottom: 4, left: horizontal ? 4 : 0 }}
          barCategoryGap="24%"
        >
          <CartesianGrid {...gridProps} vertical={horizontal} horizontal={!horizontal} />
          {horizontal ? (
            <>
              <XAxis type="number" {...axisProps} tickFormatter={(v: number) => format(v)} />
              <YAxis type="category" dataKey="label" width={labelWidth} {...axisProps} axisLine={false} interval={0} />
            </>
          ) : (
            <>
              <XAxis dataKey="label" {...axisProps} interval={0} />
              <YAxis {...axisProps} axisLine={false} width={64} tickFormatter={(v: number) => format(v)} />
            </>
          )}
          <Tooltip
            cursor={{ fill: chartColors.cursor }}
            content={(p: any) => {
              if (!p?.active || !p.payload?.length) return null;
              const d = p.payload[0].payload as BarDatum;
              return (
                <ChartTooltipBox
                  title={d.label}
                  rows={[
                    { label: valueLabel, value: format(d.value as number) },
                    ...(d.note ? [{ label: "Note", value: d.note }] : []),
                  ]}
                />
              );
            }}
          />
          <Bar dataKey="value" radius={horizontal ? barRadiusH : barRadiusV} maxBarSize={horizontal ? 22 : 44} isAnimationActive={false}>
            {rows.map((d) => (
              <Cell key={d.label} fill={d.muted ? chartColors.neutral : chartColors.accent} />
            ))}
          </Bar>
        </RBarChart>
      </ResponsiveContainer>
    </div>
  );
}
