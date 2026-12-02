"use client";

import { type InputHTMLAttributes, type TextareaHTMLAttributes, useEffect, useRef, useState } from "react";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
const control =
  "w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-text-disabled aria-[invalid]:border-danger";

export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea rows={3} {...props} className={cx(control, props.className)} />;
}

export function Checkbox({ label, hint, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  return (
    <label className="flex items-start gap-2 text-sm text-text">
      <input type="checkbox" {...props} className="mt-0.5 size-4 accent-[var(--color-brand)]" />
      <span>
        {label}
        {hint ? <span className="block text-text-muted">{hint}</span> : null}
      </span>
    </label>
  );
}

/** Field-error summary at the top of a form (WCAG 3.3.1): focus moves here on a failed submit. */
export function FormErrors({ errors }: { errors: Record<string, string> }) {
  const ref = useRef<HTMLDivElement>(null);
  const entries = Object.entries(errors);
  useEffect(() => {
    if (entries.length) ref.current?.focus();
  }, [entries.length]);
  if (!entries.length) return null;
  return (
    <div ref={ref} tabIndex={-1} role="alert" className="rounded-md bg-danger-soft px-4 py-3 text-sm text-danger outline-none">
      <p className="font-medium">Please fix {entries.length === 1 ? "this" : `these ${entries.length}`}:</p>
      <ul className="mt-1 list-disc pl-5">
        {entries.map(([field, msg]) => (
          <li key={field}>{msg}</li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Autosaves a form draft to this browser (sessionStorage by default, so it never outlives the tab on a shared
 * computer). Returns [value, setValue, clear, savedAt]. Never use for secrets (passwords, tokens).
 */
export function useDraft<T>(key: string, initial: T, { persist = "session" }: { persist?: "session" | "local" } = {}) {
  const storage = () => (typeof window === "undefined" ? null : persist === "local" ? window.localStorage : window.sessionStorage);
  const fullKey = `yx.draft.${key}`;
  const [value, setValue] = useState<T>(initial);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [restored, setRestored] = useState(false);
  const loaded = useRef(false);

  useEffect(() => {
    try {
      const raw = storage()?.getItem(fullKey);
      if (raw) {
        setValue({ ...initial, ...(JSON.parse(raw) as T) });
        setRestored(true);
      }
    } catch {
      /* corrupt draft: ignore */
    }
    loaded.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fullKey]);

  const pristine = useRef(JSON.stringify(initial));
  useEffect(() => {
    if (!loaded.current || JSON.stringify(value) === pristine.current) return;
    const t = setTimeout(() => {
      try {
        storage()?.setItem(fullKey, JSON.stringify(value));
        setSavedAt(new Date());
      } catch {
        /* quota exceeded: drafts are best effort */
      }
    }, 600);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, fullKey]);

  const clear = () => {
    storage()?.removeItem(fullKey);
    setSavedAt(null);
    setRestored(false);
  };
  return { value, setValue, clear, savedAt, restored };
}

export function DraftStatus({ savedAt, restored, onDiscard }: { savedAt: Date | null; restored: boolean; onDiscard: () => void }) {
  if (!savedAt && !restored) return null;
  return (
    <p className="flex items-center gap-2 text-xs text-text-muted" aria-live="polite">
      {restored ? "Restored your unsaved draft." : null}
      {savedAt ? ` Draft saved ${savedAt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.` : null}
      <button type="button" onClick={onDiscard} className="underline hover:text-text">
        Discard draft
      </button>
    </p>
  );
}
