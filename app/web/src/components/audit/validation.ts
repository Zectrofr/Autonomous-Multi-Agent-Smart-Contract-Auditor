/**
 * Client-side checks on a submitted Solidity source, run before any request.
 * They mirror the server rules of POST /api/audit (`.sol` name, at most 200 KB of UTF-8, not empty);
 * the server still checks again.
 */

/** Same limit as app/api/audit.py MAX_SOURCE_BYTES. */
export const MAX_SOURCE_BYTES = 200 * 1024;

export interface SourceCheck {
  /** UTF-8 size in bytes. */
  bytes: number;
  lines: number;
  /** First `pragma solidity ...;` line as written, or null when there is none. */
  pragma: string | null;
  /** Problems that block the run (shown inline). */
  errors: string[];
  /** Notes that do not block the run. */
  warnings: string[];
}

const PRAGMA_RE = /^\s*pragma\s+solidity\s+[^;]*;?/m;

export function utf8Bytes(text: string): number {
  return new TextEncoder().encode(text).length;
}

export function detectPragma(text: string): string | null {
  const m = PRAGMA_RE.exec(text);
  return m ? m[0].trim() : null;
}

/**
 * Check a source by file name and text. `bytes` defaults to the UTF-8 length of the text
 * (a dropped file passes its own size).
 */
export function checkSource(name: string, text: string, bytes?: number): SourceCheck {
  const size = bytes ?? utf8Bytes(text);
  const errors: string[] = [];
  const warnings: string[] = [];
  const trimmedName = name.trim();
  if (!trimmedName) errors.push("Give the file a name ending in .sol.");
  else if (!/\.sol$/i.test(trimmedName)) errors.push(`Only .sol files are accepted ("${trimmedName}" is not one).`);
  if (size > MAX_SOURCE_BYTES)
    errors.push(`The source is ${formatKb(size)}; the limit is 200 KB (${MAX_SOURCE_BYTES.toLocaleString("en-US")} bytes).`);
  if (!text.trim()) errors.push("The source is empty.");
  const pragma = text.trim() ? detectPragma(text) : null;
  if (text.trim() && !pragma)
    warnings.push("No pragma solidity line found: the compiler version cannot be read from the source.");
  return { bytes: size, lines: text ? text.split("\n").length : 0, pragma, errors, warnings };
}

/** "1,234 bytes (1.2 KB)" style size. */
export function formatKb(bytes: number): string {
  const kb = bytes / 1024;
  return `${bytes.toLocaleString("en-US")} bytes (${kb < 10 ? kb.toFixed(1) : Math.round(kb).toLocaleString("en-US")} KB)`;
}
