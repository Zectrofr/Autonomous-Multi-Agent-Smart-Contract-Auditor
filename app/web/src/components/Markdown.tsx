/**
 * Small Markdown renderer for pipeline-written reports (report.md): headings, paragraphs, lists,
 * pipe tables, fenced code, inline code, bold, italic and links. It builds React elements (no HTML
 * injection), which is enough for the files the pipeline writes; anything else renders as text.
 */
import * as React from "react";
import { cn } from "@/lib/utils";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "para"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "table"; head: string[]; align: ("left" | "right" | "center")[]; rows: string[][] }
  | { kind: "code"; lang: string; text: string }
  | { kind: "rule" };

function splitRow(line: string): string[] {
  let l = line.trim();
  if (l.startsWith("|")) l = l.slice(1);
  if (l.endsWith("|") && !l.endsWith("\\|")) l = l.slice(0, -1);
  const out: string[] = [];
  let cur = "";
  let inCode = false;
  for (let i = 0; i < l.length; i++) {
    const ch = l[i];
    if (ch === "`") inCode = !inCode;
    if (ch === "\\" && l[i + 1] === "|") {
      cur += "|";
      i++;
      continue;
    }
    if (ch === "|" && !inCode) {
      out.push(cur.trim());
      cur = "";
      continue;
    }
    cur += ch;
  }
  out.push(cur.trim());
  return out;
}

const isTableSep = (l: string) => /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/.test(l);

export function parseMarkdown(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    const fence = line.match(/^\s*```(\S*)/);
    if (fence) {
      const body: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) body.push(lines[i++]);
      i++;
      blocks.push({ kind: "code", lang: fence[1] ?? "", text: body.join("\n") });
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      blocks.push({ kind: "heading", level: h[1].length, text: h[2].trim() });
      i++;
      continue;
    }
    if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(line)) {
      blocks.push({ kind: "rule" });
      i++;
      continue;
    }
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = splitRow(line);
      const align = splitRow(lines[i + 1]).map((c) =>
        c.startsWith(":") && c.endsWith(":") ? "center" : c.endsWith(":") ? "right" : "left",
      ) as ("left" | "right" | "center")[];
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) rows.push(splitRow(lines[i++]));
      blocks.push({ kind: "table", head, align, rows });
      continue;
    }
    const li = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
    if (li) {
      const ordered = /\d/.test(li[1]);
      const items: string[] = [];
      while (i < lines.length) {
        const m = lines[i].match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
        if (m) {
          items.push(m[2]);
          i++;
        } else if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && items.length) {
          items[items.length - 1] += " " + lines[i].trim();
          i++;
        } else break;
      }
      blocks.push({ kind: "list", ordered, items });
      continue;
    }
    const para: string[] = [line.trim()];
    i++;
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,6})\s/.test(lines[i]) &&
      !/^\s*```/.test(lines[i]) &&
      !/^\s*([-*+]|\d+[.)])\s+/.test(lines[i]) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))
    )
      para.push(lines[i++].trim());
    blocks.push({ kind: "para", text: para.join(" ") });
  }
  return blocks;
}

/** Inline: `code`, **bold**, _italic_ / *italic*, [text](url). */
function inline(text: string, key = "i"): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\[[^\]]+\]\([^)\s]+\))|((?<![\w*])_[^_]+_(?![\w]))|((?<![\w*])\*[^*\s][^*]*\*(?![\w*]))/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let n = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const k = `${key}-${n++}`;
    if (m[1]) {
      out.push(
        <code key={k} className="break-all rounded-sm bg-surface-3 px-1 py-px font-mono text-[0.9em] text-fg">
          {tok.slice(1, -1)}
        </code>,
      );
    } else if (m[2]) {
      out.push(
        <strong key={k} className="font-semibold text-fg">
          {inline(tok.slice(2, -2), k)}
        </strong>,
      );
    } else if (m[3]) {
      const lm = tok.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/)!;
      const href = /^https?:\/\//.test(lm[2]) ? lm[2] : undefined;
      out.push(
        href ? (
          <a key={k} href={href} target="_blank" rel="noreferrer" className="text-accent underline-offset-2 hover:underline">
            {lm[1]}
          </a>
        ) : (
          <span key={k}>{lm[1]}</span>
        ),
      );
    } else {
      out.push(
        <em key={k} className="italic">
          {inline(tok.slice(1, -1), k)}
        </em>,
      );
    }
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const H_CLASS: Record<number, string> = {
  1: "text-2xl font-semibold text-fg",
  2: "mt-2 border-b border-border pb-2 text-xl font-semibold text-fg",
  3: "text-lg font-semibold text-fg",
};

/** `wrapTables`: table cells wrap anywhere (no sideways scroll in narrow dialogs, e.g. Presentation at 1366). */
export function Markdown({ source, className, wrapTables }: { source: string; className?: string; wrapTables?: boolean }) {
  const blocks = React.useMemo(() => parseMarkdown(source), [source]);
  return (
    <div className={cn("flex min-w-0 flex-col gap-4 text-sm leading-6 text-fg-muted", className)}>
      {blocks.map((b, i) => {
        const k = `b${i}`;
        switch (b.kind) {
          case "heading": {
            const Tag = `h${Math.min(b.level, 6)}` as "h1";
            return (
              <Tag key={k} className={H_CLASS[b.level] ?? "text-base font-semibold text-fg"}>
                {inline(b.text, k)}
              </Tag>
            );
          }
          case "para":
            return <p key={k} className="max-w-[90ch]">{inline(b.text, k)}</p>;
          case "rule":
            return <hr key={k} className="border-border" />;
          case "list": {
            const Tag = b.ordered ? "ol" : "ul";
            return (
              <Tag key={k} className={cn("flex flex-col gap-1.5 pl-6", b.ordered ? "list-decimal" : "list-disc")}>
                {b.items.map((it, j) => (
                  <li key={j} className="max-w-[90ch] break-words pl-1 marker:text-fg-subtle">
                    {inline(it, `${k}-${j}`)}
                  </li>
                ))}
              </Tag>
            );
          }
          case "code":
            return (
              <pre key={k} className="overflow-x-auto rounded-md border border-border bg-surface-2 px-4 py-3 font-mono text-[length:calc(13px+var(--fs-bump))] leading-5 text-fg">
                {b.text}
              </pre>
            );
          case "table":
            return (
              <div key={k} className="overflow-x-auto rounded-md border border-border">
                <table className={cn("w-full", wrapTables ? "text-[length:calc(13px+var(--fs-bump))]" : "text-sm")}>
                  <thead className="bg-surface-2">
                    <tr>
                      {b.head.map((h, j) => (
                        <th
                          key={j}
                          className={cn("eyebrow px-3 py-2", wrapTables ? "[overflow-wrap:anywhere]" : "whitespace-nowrap", b.align[j] === "right" ? "text-right" : b.align[j] === "center" ? "text-center" : "text-left")}
                        >
                          {inline(h, `${k}-h${j}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {b.rows.map((r, ri) => (
                      <tr key={ri} className="border-t border-border/60 align-top">
                        {b.head.map((_, j) => (
                          <td
                            key={j}
                            className={cn(
                              "px-3 py-1.5 text-fg-muted",
                              wrapTables && "[overflow-wrap:anywhere]",
                              b.align[j] === "right" ? "text-right" : b.align[j] === "center" ? "text-center" : "text-left",
                            )}
                          >
                            {inline(r[j] ?? "", `${k}-${ri}-${j}`)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
        }
      })}
    </div>
  );
}
