/**
 * The one verdict label mapping of the console. Every place that shows a verdict in words reads it from here;
 * the raw code (CONFIRMED, UNCONFIRMED, ...) is kept for tooltips and detail lines.
 *
 *  CONFIRMED                -> "Confirmed"
 *  UNCONFIRMED              -> "No violation established" (never "safe")
 *  VERIFIED_NEGATIVE_SCOPE  -> "Verified negative (scoped)"
 *  no verdict               -> "Not tested (unknown)" (not tested, not testable, failed or timed out: unknown)
 */
export const VERDICT_LABELS = {
  CONFIRMED: "Confirmed",
  UNCONFIRMED: "No violation established",
  VERIFIED_NEGATIVE_SCOPE: "Verified negative (scoped)",
  none: "Not tested (unknown)",
} as const;

/** Label for a verdict code; null / undefined / unrecognised -> "Not tested (unknown)". */
export function verdictLabel(verdict: string | null | undefined): string {
  if (verdict === "CONFIRMED" || verdict === "UNCONFIRMED" || verdict === "VERIFIED_NEGATIVE_SCOPE")
    return VERDICT_LABELS[verdict];
  return VERDICT_LABELS.none;
}

/** Label for a count key as used in verdict_counts (`no_verdict` and unknown keys -> "Not tested (unknown)"). */
export function verdictCountLabel(key: string): string {
  return key === "no_verdict" ? VERDICT_LABELS.none : verdictLabel(key);
}

/** Raw codes for a tooltip or a detail line, e.g. "UNCONFIRMED / NO_VIOLATION_ESTABLISHED". */
export function verdictCodes(input: {
  verdict?: string | null;
  execution_status?: string | null;
  reason_code?: string | null;
}): string {
  const parts = [input.verdict ?? "no verdict"];
  if (input.reason_code) parts.push(input.reason_code);
  else if (input.execution_status && input.execution_status !== "COMPLETED") parts.push(input.execution_status);
  return parts.join(" / ");
}
