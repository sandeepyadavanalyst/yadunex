"use client";

import { CornerDownLeft, Search } from "lucide-react";
import { type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export interface CommandItem {
  id: string;
  label: string;
  hint?: string;
  icon?: ReactNode;
  keywords?: string;
  run: () => void;
}
export interface CommandGroup {
  label: string;
  items: CommandItem[];
}

/**
 * Ctrl/⌘+K palette: static commands (pages, actions) filtered locally, plus async results (global search).
 * WAI-ARIA combobox + listbox; arrow keys move, Enter runs, Esc closes.
 */
export function CommandPalette({
  open,
  onClose,
  commands,
  search,
  placeholder = "Search or jump to…",
}: {
  open: boolean;
  onClose: () => void;
  commands: CommandGroup[];
  /** Remote search for the typed query; called debounced, stale answers are ignored. */
  search?: (q: string) => Promise<CommandGroup[]>;
  placeholder?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const id = useId();
  const [q, setQ] = useState("");
  const [remote, setRemote] = useState<CommandGroup[]>([]);
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState(0);
  const latest = useRef(0);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      setQ("");
      setRemote([]);
      setActive(0);
      setTimeout(() => input.current?.focus(), 0);
    }
    if (!open && d.open) d.close();
  }, [open]);

  useEffect(() => {
    if (!search || q.trim().length < 2) {
      setRemote([]);
      setBusy(false);
      return;
    }
    const n = ++latest.current;
    setBusy(true);
    const t = setTimeout(() => {
      search(q.trim())
        .then((groups) => {
          if (n === latest.current) setRemote(groups);
        })
        .catch(() => {
          if (n === latest.current) setRemote([]);
        })
        .finally(() => {
          if (n === latest.current) setBusy(false);
        });
    }, 180);
    return () => clearTimeout(t);
  }, [q, search]);

  const groups = useMemo(() => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    const local = commands
      .map((g) => ({
        ...g,
        items: g.items.filter((it) => {
          const hay = `${it.label} ${it.keywords ?? ""} ${it.hint ?? ""}`.toLowerCase();
          return terms.every((t) => hay.includes(t));
        }),
      }))
      .filter((g) => g.items.length);
    return [...local, ...remote.filter((g) => g.items.length)];
  }, [q, commands, remote]);
  const flat = groups.flatMap((g) => g.items);
  useEffect(() => setActive(0), [q, remote]);

  const run = (it: CommandItem | undefined) => {
    if (!it) return;
    onClose();
    it.run();
  };

  let index = -1;
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      aria-label="Command palette"
      className="mx-auto mt-[12vh] w-full max-w-xl rounded-xl border border-border bg-surface-raised p-0 text-text shadow-xl backdrop:bg-overlay"
    >
      <div className="flex items-center gap-2 border-b border-border px-4">
        <Search aria-hidden size={18} className="text-text-muted" />
        <input
          ref={input}
          role="combobox"
          aria-expanded
          aria-controls={`${id}-list`}
          aria-activedescendant={flat[active] ? `${id}-${flat[active]!.id}` : undefined}
          aria-label="Search or jump to"
          value={q}
          placeholder={placeholder}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((a) => Math.min(flat.length - 1, a + 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => Math.max(0, a - 1));
            } else if (e.key === "Enter") {
              e.preventDefault();
              run(flat[active]);
            }
          }}
          className="h-12 flex-1 rounded-sm bg-transparent text-base outline-none placeholder:text-text-disabled focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus"
        />
        {busy ? <span className="text-xs text-text-muted">Searching…</span> : null}
      </div>
      <div id={`${id}-list`} role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto p-2">
        {groups.length === 0 ? (
          <p className="px-3 py-6 text-center text-sm text-text-muted">
            {q.trim().length >= 2 && !busy ? `No results for “${q.trim()}”.` : "Type to search people, classes and pages."}
          </p>
        ) : (
          groups.map((g) => (
            <div key={g.label} role="group" aria-label={g.label} className="mb-1">
              <p className="px-3 pt-2 pb-1 text-xs font-medium tracking-wide text-text-muted uppercase">{g.label}</p>
              {g.items.map((it) => {
                index += 1;
                const i = index;
                return (
                  <div
                    key={it.id}
                    id={`${id}-${it.id}`}
                    role="option"
                    aria-selected={i === active}
                    onMouseMove={() => setActive(i)}
                    onClick={() => run(it)}
                    className={cx(
                      "flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm",
                      i === active ? "bg-brand-soft text-text" : "text-text",
                    )}
                  >
                    <span className="text-text-muted">{it.icon}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{it.label}</span>
                      {it.hint ? <span className="block truncate text-xs text-text-muted">{it.hint}</span> : null}
                    </span>
                    {i === active ? <CornerDownLeft aria-hidden size={14} className="text-text-muted" /> : null}
                  </div>
                );
              })}
            </div>
          ))
        )}
      </div>
    </dialog>
  );
}
