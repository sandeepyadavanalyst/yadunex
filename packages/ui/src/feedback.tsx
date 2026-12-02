"use client";

import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef, useState } from "react";

import { Button, Dialog } from "./components";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

// --- Toasts ---------------------------------------------------------------------------------------------
export type ToastTone = "success" | "danger" | "info" | "warning";
interface Toast {
  id: number;
  tone: ToastTone;
  title: string;
  description?: string;
}
interface ToastApi {
  toast: (t: Omit<Toast, "id">) => void;
  success: (title: string, description?: string) => void;
  error: (title: string, description?: string) => void;
}

const ToastCtx = createContext<ToastApi | null>(null);
const TOAST_ICON = { success: CheckCircle2, danger: XCircle, info: Info, warning: AlertTriangle } as const;
const TOAST_TONE = {
  success: "text-success",
  danger: "text-danger",
  info: "text-info",
  warning: "text-warning",
} as const;

/** Non-blocking feedback. Errors stay until dismissed; others fade after 5 s (WCAG 2.2.1: errors never time out). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const seq = useRef(0);
  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);
  const toast = useCallback(
    (t: Omit<Toast, "id">) => {
      const id = ++seq.current;
      setToasts((all) => [...all.slice(-3), { ...t, id }]);
      if (t.tone !== "danger") window.setTimeout(() => dismiss(id), 5000);
    },
    [dismiss],
  );
  const api = useMemo<ToastApi>(
    () => ({
      toast,
      success: (title, description) => toast({ tone: "success", title, description }),
      error: (title, description) => toast({ tone: "danger", title, description }),
    }),
    [toast],
  );
  return (
    <ToastCtx.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        aria-relevant="additions"
        className="pointer-events-none fixed inset-x-0 bottom-0 z-[60] flex flex-col items-center gap-2 p-4 sm:items-end"
        data-print="hide"
      >
        {toasts.map((t) => {
          const Icon = TOAST_ICON[t.tone];
          return (
            <div
              key={t.id}
              role={t.tone === "danger" ? "alert" : "status"}
              className="pointer-events-auto flex w-full max-w-sm animate-toast-in items-start gap-3 rounded-lg border border-border bg-surface-raised p-3 text-sm shadow-lg"
            >
              <Icon aria-hidden size={18} className={cx("mt-0.5 shrink-0", TOAST_TONE[t.tone])} />
              <div className="min-w-0 flex-1">
                <p className="font-medium text-text">{t.title}</p>
                {t.description ? <p className="mt-0.5 text-text-muted">{t.description}</p> : null}
              </div>
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => dismiss(t.id)}
                className="rounded p-0.5 text-text-muted hover:bg-surface-sunken"
              >
                <X aria-hidden size={16} />
              </button>
            </div>
          );
        })}
      </div>
    </ToastCtx.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastCtx);
  if (!ctx) throw new Error("useToast outside ToastProvider");
  return ctx;
}

// --- Confirmation dialogs ---------------------------------------------------------------------------------
export interface ConfirmOptions {
  title: string;
  description?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "danger" | "primary";
  /** If set, the user must type this text to enable the confirm button (for irreversible actions). */
  typeToConfirm?: string;
}

type Pending = ConfirmOptions & { resolve: (ok: boolean) => void };
const ConfirmCtx = createContext<((o: ConfirmOptions) => Promise<boolean>) | null>(null);

/** `const confirm = useConfirm(); if (await confirm({...})) …`. One dialog, focus returns to the trigger. */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const [typed, setTyped] = useState("");
  const confirm = useCallback(
    (o: ConfirmOptions) =>
      new Promise<boolean>((resolve) => {
        setTyped("");
        setPending({ ...o, resolve });
      }),
    [],
  );
  const close = (ok: boolean) => {
    pending?.resolve(ok);
    setPending(null);
  };
  const blocked = !!pending?.typeToConfirm && typed !== pending.typeToConfirm;
  return (
    <ConfirmCtx.Provider value={confirm}>
      {children}
      <Dialog
        open={pending !== null}
        title={pending?.title ?? ""}
        onClose={() => close(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => close(false)}>
              {pending?.cancelLabel ?? "Cancel"}
            </Button>
            <Button variant={pending?.tone === "primary" ? "primary" : "danger"} disabled={blocked} onClick={() => close(true)}>
              {pending?.confirmLabel ?? "Confirm"}
            </Button>
          </>
        }
      >
        {pending?.description ? <div className="text-sm text-text-muted">{pending.description}</div> : null}
        {pending?.typeToConfirm ? (
          <label className="mt-3 flex flex-col gap-1 text-sm">
            <span>
              Type <strong className="font-mono">{pending.typeToConfirm}</strong> to confirm
            </span>
            <input
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              className="rounded-md border border-border bg-surface px-3 py-2 text-text"
              autoComplete="off"
            />
          </label>
        ) : null}
      </Dialog>
    </ConfirmCtx.Provider>
  );
}

export function useConfirm(): (o: ConfirmOptions) => Promise<boolean> {
  const ctx = useContext(ConfirmCtx);
  if (!ctx) throw new Error("useConfirm outside ConfirmProvider");
  return ctx;
}

// --- Skeletons --------------------------------------------------------------------------------------------
export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={cx("block animate-skeleton rounded-md bg-border", className ?? "h-4 w-full")} />;
}

/** Placeholder for a page body while its first data loads (announced once to screen readers). */
export function PageSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="flex flex-col gap-4">
      <Skeleton className="h-8 w-64" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-24 w-full rounded-lg" />
        ))}
      </div>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-10 w-full" />
      ))}
    </div>
  );
}
