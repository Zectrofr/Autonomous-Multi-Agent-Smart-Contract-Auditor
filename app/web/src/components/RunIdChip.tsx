import { SimpleTooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { CopyButton } from "./HashChip";

const CONSOLE_ID = /^console-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-(.+)$/;

/** Short form of a run id: "<contract> · MM-DD HH:MM" for console runs, else the id cut at 18 characters. */
export function shortRunId(id: string): string {
  const m = CONSOLE_ID.exec(id);
  if (m) return `${m[7]} · ${m[2]}-${m[3]} ${m[4]}:${m[5]}`;
  return id.length > 18 ? `${id.slice(0, 17)}…` : id;
}

/** A run id that never wraps: short label, the full id in a tooltip, and a copy button. */
export function RunIdChip({ value, className }: { value: string; className?: string }) {
  return (
    <span className={cn("inline-flex max-w-full items-center gap-1 whitespace-nowrap align-middle", className)}>
      <SimpleTooltip content={<span className="font-mono text-xs">{value}</span>}>
        <span tabIndex={0} className="min-w-0 truncate font-mono" aria-label={`run ${value}`}>
          {shortRunId(value)}
        </span>
      </SimpleTooltip>
      <CopyButton value={value} label="Copy run id" />
    </span>
  );
}
