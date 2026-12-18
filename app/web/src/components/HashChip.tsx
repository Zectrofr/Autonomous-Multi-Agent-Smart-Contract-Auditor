import * as React from "react";
import { Check, Copy } from "lucide-react";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { truncateHash } from "@/lib/format";
import { cn } from "@/lib/utils";
import { NotAvailable } from "./states";

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch {
      return false;
    }
  }
}

export function CopyButton({ value, label = "Copy", className }: { value: string; label?: string; className?: string }) {
  const [copied, setCopied] = React.useState(false);
  React.useEffect(() => {
    if (!copied) return;
    const t = setTimeout(() => setCopied(false), 1400);
    return () => clearTimeout(t);
  }, [copied]);
  return (
    <button
      type="button"
      aria-label={copied ? "Copied" : label}
      onClick={async (e) => {
        e.stopPropagation();
        if (await copyText(value)) setCopied(true);
      }}
      className={cn(
        "inline-flex h-6 w-6 items-center justify-center rounded-sm text-fg-subtle transition-colors hover:bg-surface-3 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        className,
      )}
    >
      {copied ? <Check className="h-3.5 w-3.5 text-accent" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  );
}

export interface HashChipProps {
  value: string | null | undefined;
  /** Optional caption before the hash, e.g. "sha256". */
  label?: string;
  head?: number;
  tail?: number;
  className?: string;
  /** Hide the copy button. */
  noCopy?: boolean;
}

/** Mono truncated hash / id with a copy button and the full value on hover; the full value when printed. */
export function HashChip({ value, label, head = 8, tail = 6, className, noCopy }: HashChipProps) {
  if (!value) return <NotAvailable />;
  return (
    <>
    <code className="hidden break-all font-mono text-xs text-fg print:inline">
      {label ? `${label} ` : ""}
      {value}
    </code>
    <span
      className={cn(
        "inline-flex max-w-full items-center gap-1 rounded-md border border-border bg-surface-2 py-0.5 pl-2 pr-0.5 align-middle print:hidden",
        className,
      )}
    >
      {label ? <span className="text-xs font-medium text-fg-subtle">{label}</span> : null}
      <SimpleTooltip content={<code className="break-all font-mono text-xs">{value}</code>} className="max-w-md">
        <code tabIndex={0} className="truncate font-mono text-sm text-fg focus-visible:outline-none" aria-label={value}>
          {truncateHash(value, head, tail)}
        </code>
      </SimpleTooltip>
      {noCopy ? <span className="w-1.5" /> : <CopyButton value={value} label={`Copy ${label ?? "value"}`} />}
    </span>
    </>
  );
}
