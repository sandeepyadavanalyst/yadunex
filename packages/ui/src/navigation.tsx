"use client";

import { ChevronRight, X } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export interface Crumb {
  label: string;
  href?: string;
}

/** Breadcrumb trail. `renderLink` lets the app use its router's <Link>. */
export function Breadcrumbs({
  items,
  renderLink,
}: {
  items: Crumb[];
  renderLink: (href: string, children: ReactNode, className: string) => ReactNode;
}) {
  if (items.length < 2) return null;
  return (
    <nav aria-label="Breadcrumb" className="mb-2 text-sm text-text-muted" data-print="hide">
      <ol className="flex flex-wrap items-center gap-1">
        {items.map((c, i) => {
          const last = i === items.length - 1;
          return (
            <li key={`${c.label}-${i}`} className="flex items-center gap-1">
              {i > 0 ? <ChevronRight aria-hidden size={14} className="opacity-60" /> : null}
              {last || !c.href ? (
                <span aria-current={last ? "page" : undefined} className={cx(last && "text-text")}>
                  {c.label}
                </span>
              ) : (
                renderLink(c.href, c.label, "rounded hover:text-text hover:underline")
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** WAI-ARIA tabs with arrow-key navigation. Panels are rendered by the caller from `value`. */
export function Tabs({
  tabs,
  value,
  onChange,
  label,
}: {
  tabs: { value: string; label: string; count?: number }[];
  value: string;
  onChange: (v: string) => void;
  label: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const move = (i: number) => {
    const n = (i + tabs.length) % tabs.length;
    onChange(tabs[n]!.value);
    refs.current[n]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className="mb-4 flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((t, i) => {
        const active = t.value === value;
        return (
          <button
            key={t.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            role="tab"
            type="button"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(t.value)}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight") move(i + 1);
              if (e.key === "ArrowLeft") move(i - 1);
            }}
            className={cx(
              "-mb-px flex items-center gap-2 border-b-2 px-3 py-2 text-sm whitespace-nowrap",
              active ? "border-brand font-medium text-text" : "border-transparent text-text-muted hover:text-text",
            )}
          >
            {t.label}
            {t.count !== undefined ? (
              <span className="rounded-full bg-surface-sunken px-1.5 text-xs tabular-nums text-text-muted">{t.count}</span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

/** Disclosure popover (menus, notification panel): closes on outside click, Esc, and returns focus. */
export function Popover({
  trigger,
  children,
  align = "end",
  width = "w-64",
  label,
}: {
  trigger: (props: { "aria-expanded": boolean; "aria-controls": string; onClick: () => void }) => ReactNode;
  children: (close: () => void) => ReactNode;
  align?: "start" | "end";
  width?: string;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        (root.current?.querySelector("[aria-controls]") as HTMLElement | null)?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={root} className="relative">
      {trigger({ "aria-expanded": open, "aria-controls": id, onClick: () => setOpen((o) => !o) })}
      {open ? (
        <div
          id={id}
          role="dialog"
          aria-label={label}
          className={cx(
            "absolute top-full z-40 mt-2 rounded-lg border border-border bg-surface-raised text-text shadow-lg",
            align === "end" ? "right-0" : "left-0",
            width,
          )}
        >
          {children(() => setOpen(false))}
        </div>
      ) : null}
    </div>
  );
}

/** Off-canvas panel (mobile navigation) on the native <dialog>: focus trap, Esc and inert background for free. */
export function Drawer({
  open,
  onClose,
  title,
  children,
  side = "left",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  side?: "left" | "right";
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose(); // backdrop click
      }}
      aria-label={title}
      className={cx(
        "m-0 h-full max-h-none w-72 max-w-[85vw] border-border bg-surface p-0 text-text shadow-xl backdrop:bg-overlay",
        side === "left" ? "mr-auto border-r" : "ml-auto border-l",
      )}
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <span className="font-semibold">{title}</span>
        <button type="button" onClick={onClose} aria-label="Close menu" className="rounded p-1 hover:bg-surface-sunken">
          <X aria-hidden size={18} />
        </button>
      </div>
      {/* Rendered only while open: no duplicate (hidden) copies of the navigation or switchers in the page. */}
      {open ? <div className="p-3">{children}</div> : null}
    </dialog>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded border border-border bg-surface-sunken px-1.5 py-0.5 font-mono text-[11px] text-text-muted">
      {children}
    </kbd>
  );
}

export function Avatar({ name, size = 32 }: { name: string; size?: number }) {
  const initials =
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0]!.toUpperCase())
      .join("") || "?";
  return (
    <span
      aria-hidden
      className="inline-flex shrink-0 items-center justify-center rounded-full bg-brand-soft font-semibold text-brand-strong"
      style={{ width: size, height: size, fontSize: size * 0.4 }}
    >
      {initials}
    </span>
  );
}
