"use client";

import { type ReactNode, useId, useState } from "react";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export interface Datum {
  label: string;
  value: number;
  /** Optional link for drill-down. */
  href?: string;
}

/** Categorical slots in fixed order (tokens.css). A chart with one series uses slot 1. */
export const CHART_COLORS = [1, 2, 3, 4, 5, 6].map((i) => `var(--color-chart-${i})`);

function niceMax(max: number): number {
  if (max <= 0) return 1;
  const exp = 10 ** Math.floor(Math.log10(max));
  const f = max / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * exp;
}

const fmt = (n: number) => n.toLocaleString();

/**
 * Chart frame: title (names the single series, so no legend), optional description, and a "Show as table"
 * toggle so every value is reachable without the graphic (keyboard, screen readers, low-contrast slots).
 */
function ChartFrame({
  title,
  description,
  data,
  valueLabel,
  children,
  actions,
}: {
  title: string;
  description?: string;
  data: Datum[];
  valueLabel: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  const [table, setTable] = useState(false);
  const id = useId();
  return (
    <figure aria-labelledby={`${id}-t`} className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <figcaption id={`${id}-t`} className="text-base font-semibold text-text">
            {title}
          </figcaption>
          {description ? <p className="text-sm text-text-muted">{description}</p> : null}
        </div>
        <div className="flex items-center gap-2" data-print="hide">
          {actions}
          <button
            type="button"
            onClick={() => setTable((t) => !t)}
            aria-pressed={table}
            className="rounded-md px-2 py-1 text-xs whitespace-nowrap text-text-muted hover:bg-surface-sunken"
          >
            {table ? "Show chart" : "Show as table"}
          </button>
        </div>
      </div>
      {table ? (
        <table className="w-full text-sm">
          <thead className="text-left text-text-muted">
            <tr>
              <th scope="col" className="py-1 font-medium">
                {title}
              </th>
              <th scope="col" className="py-1 text-right font-medium">
                {valueLabel}
              </th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.label} className="border-t border-border">
                <td className="py-1.5 text-text">{d.label}</td>
                <td className="py-1.5 text-right tabular-nums text-text">{fmt(d.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        children
      )}
    </figure>
  );
}

function Tip({ children }: { children: ReactNode }) {
  return (
    <span
      role="tooltip"
      className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 hidden -translate-x-1/2 rounded-md border border-border bg-surface-raised px-2.5 py-1.5 text-xs whitespace-nowrap text-text shadow-md group-hover:block group-focus-visible:block"
    >
      {children}
    </span>
  );
}

/** Horizontal bars for categories with long names (sections, levels, campuses). One series, one hue. */
export function BarList({
  title,
  description,
  data,
  valueLabel = "Count",
  empty = "No data yet.",
  actions,
}: {
  title: string;
  description?: string;
  data: Datum[];
  valueLabel?: string;
  empty?: ReactNode;
  actions?: ReactNode;
}) {
  const max = niceMax(Math.max(0, ...data.map((d) => d.value)));
  const total = data.reduce((s, d) => s + d.value, 0);
  return (
    <ChartFrame title={title} description={description} data={data} valueLabel={valueLabel} actions={actions}>
      {data.length === 0 ? (
        <p className="text-sm text-text-muted">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-2.5" aria-label={`${title}: ${data.length} items`}>
          {data.map((d) => {
            const pct = total ? Math.round((d.value / total) * 100) : 0;
            const body = (
              <>
                <span className="w-28 shrink-0 truncate text-sm text-text sm:w-36" title={d.label}>
                  {d.label}
                </span>
                <span className="relative flex h-4 flex-1 items-center">
                  <span
                    aria-hidden
                    className="h-3 rounded-r-[4px]"
                    style={{ width: `${max ? (d.value / max) * 100 : 0}%`, minWidth: d.value > 0 ? 3 : 0, background: CHART_COLORS[0] }}
                  />
                  <span className="ml-2 text-sm tabular-nums text-text">{fmt(d.value)}</span>
                </span>
                <Tip>
                  <strong className="tabular-nums">{fmt(d.value)}</strong> {d.label} · {pct}%
                </Tip>
              </>
            );
            return (
              <li key={d.label}>
                {d.href ? (
                  <a href={d.href} className="group relative flex items-center gap-3 rounded py-0.5 hover:bg-surface-sunken">
                    {body}
                  </a>
                ) : (
                  <div tabIndex={0} className="group relative flex items-center gap-3 rounded py-0.5 hover:bg-surface-sunken focus-visible:outline-2 focus-visible:outline-focus">
                    {body}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </ChartFrame>
  );
}

/** Vertical columns for an ordered axis (days, weeks, months, grades). One series, one hue. */
export function ColumnChart({
  title,
  description,
  data,
  valueLabel = "Count",
  height = 180,
  empty = "No data yet.",
  actions,
  max: fixedMax,
}: {
  title: string;
  description?: string;
  data: Datum[];
  valueLabel?: string;
  height?: number;
  empty?: ReactNode;
  actions?: ReactNode;
  /** Fixed top of the axis (e.g. 100 for percentages) instead of a rounded data maximum. */
  max?: number;
}) {
  const max = fixedMax ?? niceMax(Math.max(0, ...data.map((d) => d.value)));
  const ticks = [0, max / 2, max];
  const best = data.reduce((m, d) => Math.max(m, d.value), 0);
  return (
    <ChartFrame title={title} description={description} data={data} valueLabel={valueLabel} actions={actions}>
      {data.length === 0 ? (
        <p className="text-sm text-text-muted">{empty}</p>
      ) : (
        <div className="flex gap-2 pt-3">
          <div aria-hidden className="relative w-8 shrink-0 text-right text-xs tabular-nums text-text-muted" style={{ height }}>
            {ticks.map((t) => (
              <span key={t} className="absolute right-0 -translate-y-1/2" style={{ bottom: `${(t / max) * 100}%` }}>
                {fmt(t)}
              </span>
            ))}
          </div>
          <div className="min-w-0 flex-1">
            <div className="relative" style={{ height }}>
              {ticks.map((t) => (
                <span
                  key={t}
                  aria-hidden
                  className="absolute inset-x-0 h-px"
                  style={{ bottom: `${(t / max) * 100}%`, background: "var(--color-chart-grid)" }}
                />
              ))}
              <ul className="absolute inset-0 flex items-end gap-[2px]" aria-label={`${title}: ${data.length} values`}>
                {data.map((d) => (
                  <li key={d.label} className="flex h-full flex-1 justify-center">
                    <div
                      tabIndex={0}
                      aria-label={`${d.label}: ${fmt(d.value)}`}
                      className="group relative flex h-full w-full max-w-6 flex-col items-center justify-end rounded-t focus-visible:outline-2 focus-visible:outline-focus"
                    >
                      {/* Selective labels: only the peak carries its value on the cap. */}
                      {d.value === best && best > 0 ? (
                        <span className="mb-1 text-xs font-medium tabular-nums text-text">{fmt(d.value)}</span>
                      ) : null}
                      <span
                        aria-hidden
                        className="w-full rounded-t-[4px]"
                        style={{ height: `${(d.value / max) * 100}%`, minHeight: d.value > 0 ? 3 : 0, background: CHART_COLORS[0] }}
                      />
                      <Tip>
                        <strong className="tabular-nums">{fmt(d.value)}</strong> {d.label}
                      </Tip>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <div aria-hidden className="mt-1 flex gap-[2px] text-[11px] text-text-muted">
              {data.map((d, i) => (
                <span key={d.label} className={cx("flex-1 truncate text-center", data.length > 12 && i % 2 === 1 && "invisible")}>
                  {d.label}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </ChartFrame>
  );
}
