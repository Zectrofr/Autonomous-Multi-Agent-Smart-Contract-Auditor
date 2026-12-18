/**
 * Display helpers for a recorded check sequence (proposal steps). Display only: the recorded steps are never
 * changed; the raw value stays available for a tooltip.
 *
 * Sender rule (from the pipeline code, not assumed here): a proposal has no sender field and every step is sent
 * from the recipe's actor account. verification/proposal.py (module docstring; validate_proposal rejects any
 * sender field; execute() sends each step with chain.send(actor, ...)) and verification/forge_route.py (each
 * proposal step under vm.prank(ACTOR, ACTOR)).
 */

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === "string" && v.length ? v : null);

/** Keys a step may carry that name a sender; proposals are validated to have none. */
export const SENDER_KEYS = ["from", "sender", "actor", "caller"] as const;

/** "$victim" -> "target contract", "$deployed:N" -> "deployed contract N", "$actor" -> "actor"; else null. */
export function placeholderLabel(v: unknown): string | null {
  if (typeof v !== "string" || !v.startsWith("$")) return null;
  if (v === "$victim" || v === "$target") return "target contract";
  if (v === "$actor") return "actor";
  const m = /^\$deployed:(\d+)$/.exec(v);
  if (m) return `deployed contract ${m[1]}`;
  return null;
}

/** The recorded sender of a step, if any (never filled in). */
export function stepSender(step: unknown): string | null {
  if (!isObj(step)) return null;
  for (const k of SENDER_KEYS) {
    const s = str(step[k]);
    if (s) return s;
  }
  return null;
}

/**
 * Wei (decimal string or number) as ETH: at most 4 significant decimals, trailing zeros dropped; "≈" when digits
 * were cut. Returns null when the value is not a whole number of wei.
 */
export function formatEth(wei: unknown): string | null {
  let w: bigint;
  try {
    if (typeof wei === "string" && /^\d+$/.test(wei.trim())) w = BigInt(wei.trim());
    else if (typeof wei === "number" && Number.isInteger(wei) && wei >= 0) w = BigInt(wei);
    else return null;
  } catch {
    return null;
  }
  if (w === 0n) return "0 ETH";
  const base = 10n ** 18n;
  const whole = w / base;
  const frac = (w % base).toString().padStart(18, "0");
  // keep 4 decimals for amounts of 1 ETH or more, else 4 significant digits after the leading zeros
  const lead = whole > 0n ? 0 : frac.search(/[1-9]/);
  const keep = Math.min(18, lead + 4);
  const kept = frac.slice(0, keep).replace(/0+$/, "");
  const cut = /[1-9]/.test(frac.slice(keep));
  return `${cut ? "≈" : ""}${whole.toLocaleString("en-US")}${kept ? `.${kept}` : ""} ETH`;
}

/** One step in a few words: "deploy Helper", "call setOwner(address)". */
export function stepPhrase(step: unknown): string {
  if (!isObj(step)) return "step not recorded";
  const op = str(step.op);
  if (op === "deploy" || (!str(step.to) && (str(step.contract) || str(step.source))))
    return `deploy ${str(step.contract) ?? str(step.source) ?? "contract (not recorded)"}`;
  if (op === "call" || str(step.function)) return `call ${str(step.function) ?? "function (not recorded)"}`;
  return op ?? "step not recorded";
}

/** Neutral summary built from the steps, e.g. "3 steps: deploy Helper, call setOwner(address), call withdrawAll()". */
export function sequenceSummary(steps: unknown[]): string {
  if (!steps.length) return "No check sequence recorded";
  return `${steps.length} step${steps.length === 1 ? "" : "s"}: ${steps.map(stepPhrase).join(", ")}`;
}
