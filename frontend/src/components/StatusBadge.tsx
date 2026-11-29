import type { EndpointStatus } from "../types";

const CONFIG: Record<string, { label: string; dot: string; classes: string }> = {
  up: {
    label: "Healthy",
    dot: "bg-emerald-500",
    classes: "bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-950 dark:text-emerald-300",
  },
  down: {
    label: "Down",
    dot: "bg-red-500",
    classes: "bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-950 dark:text-red-300",
  },
  paused: {
    label: "Paused",
    dot: "bg-slate-400",
    classes: "bg-slate-100 text-slate-700 ring-slate-500/20 dark:bg-slate-800 dark:text-slate-300",
  },
  unknown: {
    label: "Pending",
    dot: "bg-amber-400",
    classes: "bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-950 dark:text-amber-300",
  },
  open: {
    label: "Open",
    dot: "bg-red-500",
    classes: "bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-950 dark:text-red-300",
  },
  resolved: {
    label: "Resolved",
    dot: "bg-emerald-500",
    classes: "bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-950 dark:text-emerald-300",
  },
};

export default function StatusBadge({ status }: { status: EndpointStatus | "open" | "resolved" | string }) {
  const cfg = CONFIG[status] ?? CONFIG.unknown;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${cfg.classes}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} aria-hidden="true" />
      {cfg.label}
    </span>
  );
}
