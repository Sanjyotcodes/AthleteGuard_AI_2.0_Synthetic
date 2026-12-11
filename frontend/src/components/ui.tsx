import React, { useEffect, useState } from "react";
import { AlertTriangle, Check, Copy, Info, RefreshCw } from "lucide-react";
import { api } from "../services/api";
import { statusNames } from "../lib/format";
import type { Status } from "../types";

export function Badge({ status }: { status: Status }) {
  return (
    <span className={`badge ${status.toLowerCase()}`}>
      <span className="status-mark" aria-hidden="true" />
      {statusNames[status]}
    </span>
  );
}
export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="empty">
      <Info size={28} aria-hidden="true" />
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}
export function ErrorBox({ error, retry }: { error: string; retry?: () => void }) {
  return (
    <div role="alert" className="error">
      <AlertTriangle size={20} aria-hidden="true" />
      <div>
        <strong>Unable to load this view</strong>
        <p>{error}</p>
        {retry && (
          <button className="button ghost small" onClick={retry}>
            Try again
          </button>
        )}
      </div>
    </div>
  );
}
export function Panel({
  title,
  sub,
  action,
  children,
  className = "",
  id,
  step,
}: {
  title: string;
  sub?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  id?: string;
  /** Optional reading-order step number shown before the title. */
  step?: number;
}) {
  return (
    <section className={`panel ${className}`} id={id} tabIndex={id ? -1 : undefined}>
      <div className="panel-head">
        <div>
          <h2>
            {step != null && (
              <span className="step-num" aria-label={`Step ${step}:`}>
                {step}
              </span>
            )}
            {title}
          </h2>
          {sub && <p>{sub}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
export function useResource<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) {
      setData(null);
      return;
    }
    // Stale-request cancellation: a team/date change aborts the previous fetch and clears old data.
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setData(null);
    api<T>(path, { signal: controller.signal })
      .then(setData)
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [path, tick]);
  return { data, error, loading, reload: () => setTick((v) => v + 1) };
}
export function Loading({ label = "Loading recorded data…" }: { label?: string }) {
  return (
    <div className="loading" role="status">
      <RefreshCw size={18} className="spin" aria-hidden="true" /> {label}
    </div>
  );
}
export function Stat({
  label,
  value,
  note,
  kind,
  icon,
}: {
  label: string;
  value: React.ReactNode;
  note: string;
  kind?: string;
  icon?: React.ReactNode;
}) {
  return (
    <article className={`stat ${kind || ""}`}>
      <div className="stat-top">
        <span>{label}</span>
        {icon}
      </div>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}
export function CopyId({ id }: { id: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="copy-id"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(id);
          setDone(true);
          setTimeout(() => setDone(false), 1600);
        } catch {
          setDone(false);
        }
      }}
      aria-label={`Copy full source ID ${id}`}
    >
      <span className="mono">{id}</span>
      {done ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
      <span className="sr-only" aria-live="polite">
        {done ? "Copied" : ""}
      </span>
    </button>
  );
}
