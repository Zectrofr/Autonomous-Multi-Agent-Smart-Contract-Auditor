/**
 * One number style everywhere in the console.
 * Every formatter accepts null / undefined / NaN and returns the NOT_AVAILABLE
 * marker instead of inventing a value. Callers can test with `isAvailable`.
 */

export const NOT_AVAILABLE = "not available";

type Num = number | null | undefined;

export function isAvailable(n: unknown): n is number {
  return typeof n === "number" && Number.isFinite(n);
}

const intFmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

/** 811713 -> "811,713" */
export function formatInt(n: Num): string {
  if (!isAvailable(n)) return NOT_AVAILABLE;
  return intFmt.format(Math.round(n));
}

/** Generic decimal with fixed digits and en-US grouping. */
export function formatNumber(n: Num, digits = 1): string {
  if (!isAvailable(n)) return NOT_AVAILABLE;
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
}

/**
 * Percent with 1 decimal.
 * `ratio` true (default): 0.1234 -> "12.3%". `ratio` false: 12.34 -> "12.3%".
 */
export function formatPct(n: Num, opts: { ratio?: boolean; digits?: number } = {}): string {
  if (!isAvailable(n)) return NOT_AVAILABLE;
  const { ratio = true, digits = 1 } = opts;
  const v = ratio ? n * 100 : n;
  return `${formatNumber(v, digits)}%`;
}

/** Share of a total as a percent string; "not available" when the total is 0 / missing. */
export function formatShare(part: Num, total: Num): string {
  if (!isAvailable(part) || !isAvailable(total) || total === 0) return NOT_AVAILABLE;
  return formatPct(part / total);
}

/**
 * Durations from milliseconds.
 * 850 -> "850 ms", 12300 -> "12.3 s", 64000 -> "1 min 4 s", 3725000 -> "1 h 2 min".
 */
export function formatMs(ms: Num): string {
  if (!isAvailable(ms)) return NOT_AVAILABLE;
  if (ms < 0) return NOT_AVAILABLE;
  if (ms < 1000) return `${intFmt.format(Math.round(ms))} ms`;
  const s = ms / 1000;
  if (s < 60) return `${formatNumber(s, 1)} s`;
  const totalSec = Math.round(s);
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const sec = totalSec % 60;
  if (h > 0) return m > 0 ? `${intFmt.format(h)} h ${m} min` : `${intFmt.format(h)} h`;
  return sec > 0 ? `${m} min ${sec} s` : `${m} min`;
}

/** Model scores and PR-AUC: 3 decimals. A score is a ranking prediction, never a verdict. */
export function formatScore(n: Num): string {
  if (!isAvailable(n)) return NOT_AVAILABLE;
  return formatNumber(n, 3);
}

/** 95% interval: [0.412, 0.588] -> "0.412 to 0.588" */
export function formatInterval(ci: readonly [number, number] | number[] | null | undefined): string {
  if (!ci || ci.length < 2 || !isAvailable(ci[0]) || !isAvailable(ci[1])) return NOT_AVAILABLE;
  return `${formatScore(ci[0])} to ${formatScore(ci[1])}`;
}

const dateFmt = new Intl.DateTimeFormat("en-US", {
  year: "numeric",
  month: "short",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});
const dateOnlyFmt = new Intl.DateTimeFormat("en-US", { year: "numeric", month: "short", day: "2-digit" });

/** ISO string or epoch ms -> "Dec 17, 2026, 14:05". Unparseable input -> "not available". */
export function formatDate(v: string | number | null | undefined, opts: { dateOnly?: boolean } = {}): string {
  if (v === null || v === undefined || v === "") return NOT_AVAILABLE;
  const d = typeof v === "number" ? new Date(v) : new Date(v);
  if (Number.isNaN(d.getTime())) return String(v);
  return (opts.dateOnly ? dateOnlyFmt : dateFmt).format(d);
}

/** Relative time, e.g. "3 h ago". Falls back to formatDate beyond 30 days. */
export function formatRelative(v: string | number | null | undefined, now = Date.now()): string {
  if (v === null || v === undefined || v === "") return NOT_AVAILABLE;
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return String(v);
  const diff = Math.round((now - d.getTime()) / 1000);
  if (diff < 0) return formatDate(v);
  if (diff < 60) return `${diff} s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`;
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)} d ago`;
  return formatDate(v, { dateOnly: true });
}

/** "0x1234abcd...ef90" style: keep `head` and `tail` characters (after an optional 0x / sha256: prefix). */
export function truncateHash(h: string | null | undefined, head = 8, tail = 6): string {
  if (!h) return NOT_AVAILABLE;
  const m = /^(0x|sha256:)/i.exec(h);
  const prefix = m ? m[0] : "";
  const body = h.slice(prefix.length);
  if (body.length <= head + tail + 1) return h;
  return `${prefix}${body.slice(0, head)}\u2026${tail > 0 ? body.slice(-tail) : ""}`;
}

/** Bytes -> "1.2 MB" */
export function formatBytes(n: Num): string {
  if (!isAvailable(n)) return NOT_AVAILABLE;
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return i === 0 ? `${intFmt.format(v)} B` : `${formatNumber(v, 1)} ${units[i]}`;
}
