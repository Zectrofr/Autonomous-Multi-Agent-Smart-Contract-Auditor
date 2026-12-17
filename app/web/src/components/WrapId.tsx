import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * A long identifier (model id, path) that wraps only after separators, never inside a word.
 * Default separators: "/", ":", " ", "(", "-", "_", ".".
 * coarse: only after "/", ":", " " and "(" so tokens like "unmatched_as_0" or "sb-multiowned" stay whole
 * (each token is an inline block, so the browser's own break after "-" is not used); a token wider than
 * its container still wraps inside (last resort, instead of overflowing).
 * Use inside a container that allows wrapping.
 */
export function WrapId({
  value,
  className,
  title,
  coarse = false,
}: {
  value: string;
  className?: string;
  title?: string;
  coarse?: boolean;
}) {
  const parts = value.split(coarse ? /(?<=[/:\s(])/ : /(?<=[/:\s(\-_.])/);
  return (
    <span
      className={cn("font-mono", coarse ? "[overflow-wrap:break-word]" : "break-normal [overflow-wrap:normal]", className)}
      title={title ?? value}
    >
      {parts.map((p, i) => (
        <React.Fragment key={i}>
          {coarse ? <span className="inline-block max-w-full whitespace-pre-wrap">{p}</span> : p}
          {i < parts.length - 1 ? <wbr /> : null}
        </React.Fragment>
      ))}
    </span>
  );
}
