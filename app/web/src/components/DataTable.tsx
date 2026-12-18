import * as React from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronRight } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { EmptyState } from "./states";

export type SortDir = "asc" | "desc";
export type SortValue = string | number | boolean | null | undefined;

export interface Column<T> {
  id: string;
  header: React.ReactNode;
  /** Value used for sorting (and default rendering). */
  accessor?: (row: T) => SortValue;
  /** Custom cell renderer; falls back to the accessor value. */
  cell?: (row: T, index: number) => React.ReactNode;
  /** Monospace + tabular numerals (ids, hashes, numbers). */
  mono?: boolean;
  align?: "left" | "right" | "center";
  /** Default true when an accessor is present. */
  sortable?: boolean;
  /** CSS width, e.g. 120 or "20%". */
  width?: number | string;
  /** Extra classes for body cells. */
  className?: string;
  /** Header tooltip / accessible description. */
  title?: string;
  /** Below 1280 CSS px the column is hidden and its cell is shown in the row detail instead (narrow screens). */
  narrowDetail?: boolean;
}

export interface DataTableProps<T> {
  rows: T[] | undefined;
  columns: Column<T>[];
  getRowId: (row: T, index: number) => string;
  /** Initial sort column id + direction. */
  initialSort?: { id: string; dir: SortDir };
  /** Toolbar content above the table (filters, search, counts). */
  filter?: React.ReactNode;
  onRowClick?: (row: T) => void;
  /** Row currently selected (highlighted). */
  selectedId?: string | null;
  loading?: boolean;
  /** Shown when rows is an empty array. */
  empty?: React.ReactNode;
  /** Scroll container max height; the header stays sticky inside it. */
  maxHeight?: number | string;
  /** Denser rows. */
  dense?: boolean;
  className?: string;
  /** Accessible table caption (visually hidden). */
  caption?: string;
  /** Lower-priority fields of a row, shown in an expandable detail row under it (keeps the table narrow). */
  renderDetail?: (row: T) => React.ReactNode;
  /** Accessible label of the expand button, e.g. "Show provenance details". */
  detailLabel?: string;
  /**
   * Controlled sort (e.g. kept in the URL): the table shows this sort on its headers and calls onSortClick with
   * the clicked column id; it does not reorder `rows` itself (the caller passes them already sorted).
   */
  sort?: { id: string; dir: SortDir } | null;
  onSortClick?: (id: string) => void;
}

/** Nulls / undefined always sort last, in either direction (unknown is not "smallest"). */
function compare(a: SortValue, b: SortValue, dir: SortDir): number {
  const an = a === null || a === undefined || (typeof a === "number" && Number.isNaN(a));
  const bn = b === null || b === undefined || (typeof b === "number" && Number.isNaN(b));
  if (an && bn) return 0;
  if (an) return 1;
  if (bn) return -1;
  let r: number;
  if (typeof a === "number" && typeof b === "number") r = a - b;
  else if (typeof a === "boolean" && typeof b === "boolean") r = Number(a) - Number(b);
  else r = String(a).localeCompare(String(b), "en-US", { numeric: true, sensitivity: "base" });
  return dir === "asc" ? r : -r;
}

export function DataTable<T>({
  rows,
  columns,
  getRowId,
  initialSort,
  filter,
  onRowClick,
  selectedId,
  loading,
  empty,
  maxHeight,
  dense,
  className,
  caption,
  renderDetail,
  detailLabel = "Show details",
  sort: controlledSort,
  onSortClick,
}: DataTableProps<T>) {
  const controlled = onSortClick !== undefined;
  const [open, setOpen] = React.useState<Set<string>>(() => new Set());
  const toggleOpen = (id: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const narrowCols = columns.filter((c) => c.narrowDetail);
  const hasDetail = !!renderDetail || narrowCols.length > 0;
  // detail toggle only needed on narrow screens when the table has no detail of its own
  const toggleColClass = renderDetail ? "" : "xl:hidden";
  const span = columns.length + (hasDetail ? 1 : 0);
  const [ownSort, setSort] = React.useState<{ id: string; dir: SortDir } | null>(initialSort ?? null);
  const sort = controlled ? (controlledSort ?? null) : ownSort;

  const sorted = React.useMemo(() => {
    if (!rows) return [];
    if (!sort || controlled) return rows;
    const col = columns.find((c) => c.id === sort.id);
    if (!col?.accessor) return rows;
    const acc = col.accessor;
    return rows
      .map((r, i) => ({ r, i }))
      .sort((x, y) => compare(acc(x.r), acc(y.r), sort.dir) || x.i - y.i)
      .map((x) => x.r);
  }, [rows, columns, sort, controlled]);

  const toggleSort = (id: string) =>
    controlled
      ? onSortClick!(id)
      : setSort((s) => (s?.id === id ? (s.dir === "asc" ? { id, dir: "desc" } : null) : { id, dir: "asc" }));

  const alignClass = (a?: Column<T>["align"]) =>
    a === "right" ? "text-right" : a === "center" ? "text-center" : "text-left";

  return (
    <div className={cn("flex min-w-0 flex-col gap-3", className)}>
      {filter ? <div className="flex flex-wrap items-center gap-2">{filter}</div> : null}
      <div
        className="relative min-w-0 overflow-auto rounded-md border border-border"
        style={maxHeight !== undefined ? { maxHeight } : undefined}
      >
        <Table>
          {caption ? <caption className="sr-only">{caption}</caption> : null}
          <TableHeader className="sticky top-0 z-10 bg-surface-2 shadow-[0_1px_0_0_rgb(var(--border))]">
            <TableRow className="hover:bg-transparent">
              {hasDetail ? <TableHead className={cn("w-10 px-2", toggleColClass)}><span className="sr-only">Details</span></TableHead> : null}
              {columns.map((c) => {
                const sortable = controlled ? c.sortable === true : (c.sortable ?? !!c.accessor) && !!c.accessor;
                const active = sort?.id === c.id;
                const ariaSort = active ? (sort!.dir === "asc" ? "ascending" : "descending") : sortable ? "none" : undefined;
                return (
                  <TableHead
                    key={c.id}
                    aria-sort={ariaSort}
                    title={c.title}
                    className={cn(alignClass(c.align), c.narrowDetail && "hidden xl:table-cell")}
                    style={c.width !== undefined ? { width: c.width } : undefined}
                  >
                    {sortable ? (
                      <button
                        type="button"
                        onClick={() => toggleSort(c.id)}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-sm uppercase tracking-[0.06em] transition-colors hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                          active && "text-fg",
                          c.align === "right" && "flex-row-reverse",
                        )}
                      >
                        {c.header}
                        {active ? (
                          sort!.dir === "asc" ? (
                            <ArrowUp className="h-3.5 w-3.5 text-accent" aria-hidden />
                          ) : (
                            <ArrowDown className="h-3.5 w-3.5 text-accent" aria-hidden />
                          )
                        ) : (
                          <ArrowUpDown className="h-3.5 w-3.5 opacity-40" aria-hidden />
                        )}
                      </button>
                    ) : (
                      c.header
                    )}
                  </TableHead>
                );
              })}
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading
              ? Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={`sk-${i}`} className="hover:bg-transparent">
                    {hasDetail ? <TableCell className={cn("w-10 px-2", toggleColClass)} /> : null}
                    {columns.map((c) => (
                      <TableCell key={c.id} className={dense ? "py-2" : undefined}>
                        <Skeleton className="h-4 w-full max-w-[160px]" />
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              : sorted.map((row, i) => {
                  const id = getRowId(row, i);
                  const selected = selectedId === id;
                  const expanded = open.has(id);
                  return (
                    <React.Fragment key={id}>
                    <TableRow
                      data-state={selected ? "selected" : undefined}
                      tabIndex={onRowClick ? 0 : undefined}
                      onClick={onRowClick ? () => onRowClick(row) : undefined}
                      onKeyDown={
                        onRowClick
                          ? (e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                onRowClick(row);
                              }
                            }
                          : undefined
                      }
                      className={cn(
                        onRowClick && "cursor-pointer focus-visible:bg-surface-2 focus-visible:outline-none",
                        selected && "shadow-[inset_3px_0_0_0_rgb(var(--accent))]",
                      )}
                    >
                      {hasDetail ? (
                        <TableCell className={cn("w-10 px-2", dense && "py-2", toggleColClass)}>
                          <button
                            type="button"
                            aria-expanded={expanded}
                            aria-label={detailLabel}
                            title={detailLabel}
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleOpen(id);
                            }}
                            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                          >
                            <ChevronRight className={cn("h-4 w-4 transition-transform", expanded && "rotate-90")} aria-hidden />
                          </button>
                        </TableCell>
                      ) : null}
                      {columns.map((c) => {
                        const content = c.cell ? c.cell(row, i) : c.accessor ? formatCell(c.accessor(row)) : null;
                        return (
                          <TableCell
                            key={c.id}
                            className={cn(
                              alignClass(c.align),
                              c.mono && "font-mono text-[length:calc(13.5px+var(--fs-bump))] tabular",
                              dense && "py-2",
                              c.className,
                              c.narrowDetail && "hidden xl:table-cell",
                            )}
                          >
                            {content}
                          </TableCell>
                        );
                      })}
                    </TableRow>
                    {hasDetail && expanded ? (
                      <TableRow className={cn("bg-surface-2/40 hover:bg-surface-2/40", toggleColClass)}>
                        <TableCell colSpan={span} className="px-6 py-3">
                          {narrowCols.length ? (
                            <dl className={cn("grid grid-cols-[max-content_minmax(0,1fr)] items-baseline gap-x-4 gap-y-2 text-sm xl:hidden", renderDetail && "mb-3")}>
                              {narrowCols.map((c) => (
                                <React.Fragment key={c.id}>
                                  <dt className="eyebrow">{c.header}</dt>
                                  <dd className="min-w-0">{c.cell ? c.cell(row, i) : c.accessor ? formatCell(c.accessor(row)) : null}</dd>
                                </React.Fragment>
                              ))}
                            </dl>
                          ) : null}
                          {renderDetail ? renderDetail(row) : null}
                        </TableCell>
                      </TableRow>
                    ) : null}
                    </React.Fragment>
                  );
                })}
          </TableBody>
        </Table>
        {!loading && rows && rows.length === 0 ? (
          <div className="p-4">{empty ?? <EmptyState compact title="No rows" description="Nothing is recorded for this view yet." />}</div>
        ) : null}
      </div>
    </div>
  );
}

function formatCell(v: SortValue): React.ReactNode {
  if (v === null || v === undefined) return <span className="italic text-fg-subtle">not available</span>;
  if (typeof v === "number") return new Intl.NumberFormat("en-US").format(v);
  if (typeof v === "boolean") return v ? "yes" : "no";
  return v;
}
