import { HashChip, NotAvailable } from "@/components";
import { cn } from "@/lib/utils";

/** 64 hex characters anywhere in the value (sha256 digests, "sha256:<hex>", "<id>@sha256:<hex>"). */
export const HASH_LIKE = /[0-9a-fA-F]{64}/;

export function isHashLike(v: unknown): v is string {
  return typeof v === "string" && HASH_LIKE.test(v);
}

/**
 * Hash chip on screen (truncated, copy button, full value on hover); the full value in print.
 * `missingLabel` replaces "not available" when the value was not recorded.
 */
export function PrintHash({
  value,
  label,
  head = 10,
  tail = 8,
  missingLabel,
  className,
}: {
  value: string | null | undefined;
  label?: string;
  head?: number;
  tail?: number;
  missingLabel?: string;
  className?: string;
}) {
  if (!value) return <NotAvailable label={missingLabel} />;
  return (
    <span className={cn("inline-flex max-w-full min-w-0 flex-col", className)}>
      <span className="print:hidden">
        <HashChip value={value} label={label} head={head} tail={tail} />
      </span>
      <code className="hidden break-all font-mono text-xs text-fg print:inline">
        {label ? `${label} ` : ""}
        {value}
      </code>
    </span>
  );
}
