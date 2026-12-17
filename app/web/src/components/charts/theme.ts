/** Shared Recharts styling for the dark console. Text uses text tokens, never series colours. */
export const chartColors = {
  accent: "#2DD4BF",
  accentMuted: "rgba(45, 212, 191, 0.45)",
  /** Baselines / reference arms: neutral slate, never a status colour. */
  neutral: "#64748B",
  neutralLight: "#94A3B8",
  grid: "#232C3D",
  axis: "#8693A7",
  text: "#E6EAF2",
  textMuted: "#A0ACBE",
  surface: "#111723",
  cursor: "rgba(255, 255, 255, 0.04)",
  unknown: "#F5B544",
} as const;

export const axisProps = {
  stroke: chartColors.grid,
  tick: { fill: chartColors.axis, fontSize: 13, fontFamily: "Inter Variable, Inter, sans-serif" },
  tickLine: false,
  axisLine: { stroke: chartColors.grid },
} as const;

export const gridProps = {
  stroke: chartColors.grid,
  strokeDasharray: "0",
  vertical: false,
} as const;

/** 4px rounded data end for vertical bars (top) */
export const barRadiusV: [number, number, number, number] = [4, 4, 0, 0];
/** 4px rounded data end for horizontal bars (right) */
export const barRadiusH: [number, number, number, number] = [0, 4, 4, 0];
