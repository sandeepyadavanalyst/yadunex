"use client";

import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Download, Search } from "lucide-react";
import { type ReactNode, useEffect, useMemo, useState } from "react";

import { EmptyState } from "./components";
import { toCsv } from "./csv";

export { toCsv } from "./csv";
import { Skeleton } from "./feedback";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  className?: string;
  /** Client-side sort key; also enables the sort button. Server tables sort by `key` via `server.onSort`. */
  sortValue?: (row: T) => string | number | null | undefined;
  sortable?: boolean;
  /** Value written to CSV exports. Columns without it (e.g. action buttons) are not exported. */
  csv?: (row: T) => string | number | null | undefined;
  /** Hide on narrow screens to keep tables readable on phones. */
  hideBelow?: "sm" | "md" | "lg";
}

export type SortDir = "asc" | "desc";
export interface SortState {
  key: string;
  dir: SortDir;
}

export interface ServerPaging {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  sort?: SortState | null;
  onSort?: (sort: SortState | null) => void;
}

const HIDE = { sm: "hidden sm:table-cell", md: "hidden md:table-cell", lg: "hidden lg:table-cell" } as const;

export function downloadCsv(filename: string, csv: string) {
  // BOM so Excel opens UTF-8 (names in Indic scripts) correctly.
  const blob = new Blob(["﻿", csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename.endsWith(".csv") ? filename : `${filename}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function compare(a: unknown, b: unknown): number {
  if (a === b) return 0;
  if (a === null || a === undefined || a === "") return 1; // blanks last
  if (b === null || b === undefined || b === "") return -1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  empty,
  caption,
  loading,
  searchable,
  searchPlaceholder = "Search…",
  search,
  onSearch,
  searchText,
  toolbar,
  actions,
  pageSize = 25,
  server,
  exportName,
  onExportAll,
  onRowClick,
  dense,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  empty: ReactNode;
  caption: string;
  /** While true and there are no rows yet, skeleton rows are shown instead of the empty message. */
  loading?: boolean;
  /** Client-side search box (filters the rows given). For server search pass `search` + `onSearch`. */
  searchable?: boolean;
  searchPlaceholder?: string;
  search?: string;
  onSearch?: (q: string) => void;
  searchText?: (row: T) => string;
  /** Filters (selects, chips) shown left of the search box. */
  toolbar?: ReactNode;
  /** Buttons shown at the right of the toolbar. */
  actions?: ReactNode;
  /** Client-side page size (ignored with `server`). */
  pageSize?: number;
  /** Server-side paging/sorting: rows are the current page. */
  server?: ServerPaging;
  /** Enables "Export CSV"; client tables export all filtered rows, server tables call `onExportAll`. */
  exportName?: string;
  onExportAll?: () => Promise<T[]>;
  onRowClick?: (row: T) => void;
  dense?: boolean;
}) {
  const [localQuery, setLocalQuery] = useState("");
  const [localSort, setLocalSort] = useState<SortState | null>(null);
  const [page, setPage] = useState(1);
  const [exporting, setExporting] = useState(false);
  const query = onSearch ? (search ?? "") : localQuery;
  const sort = server ? (server.sort ?? null) : localSort;

  const textOf = useMemo(
    () =>
      searchText ??
      ((r: T) =>
        columns
          .map((c) => (c.csv ? c.csv(r) : c.sortValue ? c.sortValue(r) : ""))
          .filter((v) => v !== null && v !== undefined)
          .join(" ")),
    [searchText, columns],
  );

  const filtered = useMemo(() => {
    if (server || onSearch || !query.trim()) return rows;
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    return rows.filter((r) => {
      const t = textOf(r).toLowerCase();
      return terms.every((term) => t.includes(term));
    });
  }, [rows, query, server, onSearch, textOf]);

  const sorted = useMemo(() => {
    if (server || !sort) return filtered;
    const col = columns.find((c) => c.key === sort.key);
    if (!col?.sortValue) return filtered;
    const out = [...filtered].sort((a, b) => compare(col.sortValue!(a), col.sortValue!(b)));
    return sort.dir === "desc" ? out.reverse() : out;
  }, [filtered, sort, columns, server]);

  const pages = server ? Math.max(1, Math.ceil(server.total / server.pageSize)) : Math.max(1, Math.ceil(sorted.length / pageSize));
  const current = server ? server.page : Math.min(page, pages);
  useEffect(() => setPage(1), [query, rows]);
  const visible = server ? sorted : sorted.slice((current - 1) * pageSize, current * pageSize);
  const total = server ? server.total : sorted.length;

  const toggleSort = (c: Column<T>) => {
    const next: SortState | null =
      sort?.key !== c.key ? { key: c.key, dir: "asc" } : sort.dir === "asc" ? { key: c.key, dir: "desc" } : null;
    if (server) server.onSort?.(next);
    else setLocalSort(next);
  };

  async function exportCsv() {
    if (!exportName) return;
    setExporting(true);
    try {
      const all = server ? (onExportAll ? await onExportAll() : rows) : sorted;
      downloadCsv(exportName, toCsv(all, columns));
    } finally {
      setExporting(false);
    }
  }

  const showToolbar = searchable || onSearch || toolbar || actions || exportName;
  const pad = dense ? "px-3 py-1.5" : "px-4 py-2.5";

  return (
    <div className="flex flex-col gap-3">
      {showToolbar ? (
        <div className="flex flex-wrap items-center gap-2" data-print="hide">
          {toolbar}
          {searchable || onSearch ? (
            <label className="relative min-w-[12rem] flex-1 sm:max-w-xs">
              <span className="sr-only">{`Search ${caption.toLowerCase()}`}</span>
              <Search aria-hidden size={16} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-text-muted" />
              <input
                type="search"
                value={query}
                placeholder={searchPlaceholder}
                onChange={(e) => (onSearch ? onSearch(e.target.value) : setLocalQuery(e.target.value))}
                className="w-full rounded-md border border-border bg-surface py-2 pr-3 pl-9 text-sm text-text placeholder:text-text-disabled"
              />
            </label>
          ) : null}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {actions}
            {exportName ? (
              <button
                type="button"
                onClick={() => void exportCsv()}
                disabled={exporting || total === 0}
                className="inline-flex min-h-9 items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-sm text-text hover:bg-surface-sunken disabled:opacity-50"
              >
                <Download aria-hidden size={16} />
                {exporting ? "Exporting…" : "Export CSV"}
              </button>
            ) : null}
          </div>
        </div>
      ) : null}

      {loading && rows.length === 0 ? (
        <div role="status" aria-label={`Loading ${caption.toLowerCase()}`} className="overflow-hidden rounded-lg border border-border bg-surface">
          {Array.from({ length: 5 }, (_, i) => (
            <div key={i} className="flex gap-4 border-t border-border px-4 py-3 first:border-t-0">
              {columns.slice(0, 4).map((c) => (
                <Skeleton key={c.key} className="h-4 flex-1" />
              ))}
            </div>
          ))}
        </div>
      ) : visible.length === 0 ? (
        <EmptyState>{query && rows.length > 0 ? `Nothing matches “${query}”.` : empty}</EmptyState>
      ) : (
        <div className={cx("overflow-x-auto rounded-lg border border-border bg-surface", loading && "opacity-60")} aria-busy={loading || undefined}>
          <table className="w-full border-collapse text-sm">
            <caption className="sr-only">{caption}</caption>
            <thead className="sticky top-0 bg-surface-sunken text-left text-text-muted">
              <tr>
                {columns.map((c) => {
                  const canSort = server ? !!(c.sortable && server.onSort) : !!c.sortValue;
                  const active = sort?.key === c.key;
                  return (
                    <th
                      key={c.key}
                      scope="col"
                      aria-sort={active ? (sort!.dir === "asc" ? "ascending" : "descending") : canSort ? "none" : undefined}
                      className={cx(pad, "font-medium whitespace-nowrap", c.hideBelow && HIDE[c.hideBelow], c.className)}
                    >
                      {canSort ? (
                        <button type="button" onClick={() => toggleSort(c)} className="inline-flex items-center gap-1 rounded hover:text-text">
                          {c.header}
                          {active ? (
                            sort!.dir === "asc" ? <ArrowUp aria-hidden size={14} /> : <ArrowDown aria-hidden size={14} />
                          ) : (
                            <ArrowUpDown aria-hidden size={14} className="opacity-40" />
                          )}
                        </button>
                      ) : (
                        c.header
                      )}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr
                  key={rowKey(r)}
                  onClick={onRowClick ? () => onRowClick(r) : undefined}
                  className={cx("border-t border-border", onRowClick && "cursor-pointer hover:bg-surface-sunken")}
                >
                  {columns.map((c) => (
                    <td key={c.key} className={cx(pad, "align-middle tabular-nums text-text", c.hideBelow && HIDE[c.hideBelow], c.className)}>
                      {c.render(r)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 ? (
        <Pagination
          page={current}
          pages={pages}
          from={(current - 1) * (server?.pageSize ?? pageSize) + 1}
          to={Math.min(current * (server?.pageSize ?? pageSize), total)}
          total={total}
          onPage={(p) => (server ? server.onPage(p) : setPage(p))}
        />
      ) : null}
    </div>
  );
}

export function Pagination({
  page,
  pages,
  from,
  to,
  total,
  onPage,
}: {
  page: number;
  pages: number;
  from: number;
  to: number;
  total: number;
  onPage: (p: number) => void;
}) {
  const btn =
    "inline-flex min-h-9 items-center gap-1 rounded-md border border-border bg-surface px-3 py-1.5 text-sm text-text hover:bg-surface-sunken disabled:opacity-40";
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-2 text-sm text-text-muted" data-print="hide">
      <p aria-live="polite">
        Showing <span className="tabular-nums text-text">{from}</span>–<span className="tabular-nums text-text">{to}</span> of{" "}
        <span className="tabular-nums text-text">{total.toLocaleString()}</span>
      </p>
      <div className="flex items-center gap-2">
        <button type="button" className={btn} disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft aria-hidden size={16} /> Previous
        </button>
        <span className="tabular-nums">
          Page {page} of {pages}
        </span>
        <button type="button" className={btn} disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next <ChevronRight aria-hidden size={16} />
        </button>
      </div>
    </nav>
  );
}
