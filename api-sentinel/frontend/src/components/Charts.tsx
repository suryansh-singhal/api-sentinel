import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Timeseries } from "../types";
import { formatChartTime, formatMs } from "../utils/format";
import EmptyState from "./EmptyState";

function rangeSeconds(ts: Timeseries): number {
  return (new Date(ts.range_end).getTime() - new Date(ts.range_start).getTime()) / 1000;
}

const AXIS = { fontSize: 12, fill: "#94a3b8" };
const TOOLTIP_STYLE = {
  borderRadius: 8,
  border: "1px solid #e2e8f0",
  fontSize: 12,
  background: "var(--tooltip-bg, #fff)",
  color: "var(--tooltip-fg, #0f172a)",
};

export function ResponseTimeChart({ data, height = 260 }: { data: Timeseries; height?: number }) {
  const span = rangeSeconds(data);
  const points = data.points.map((p) => ({
    label: formatChartTime(p.timestamp, span),
    value: p.avg_response_time_ms === null ? null : Math.round(p.avg_response_time_ms),
  }));
  if (points.every((p) => p.value === null)) {
    return <EmptyState title="No response-time data yet" description="Data appears after the first checks complete." />;
  }
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <AreaChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="rtFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6366f1" stopOpacity={0.35} />
              <stop offset="100%" stopColor="#6366f1" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.25} />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={false} minTickGap={32} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={56} tickFormatter={(v) => `${v} ms`} />
          <Tooltip
            contentStyle={TOOLTIP_STYLE}
            formatter={(v) => [formatMs(Number(v)), "Avg response"]}
          />
          <Area type="monotone" dataKey="value" stroke="#6366f1" strokeWidth={2} fill="url(#rtFill)" connectNulls />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function UptimeChart({ data, height = 260 }: { data: Timeseries; height?: number }) {
  const span = rangeSeconds(data);
  const points = data.points.map((p) => ({
    label: formatChartTime(p.timestamp, span),
    uptime: Number(p.uptime_percentage.toFixed(2)),
    checks: p.checks,
    failures: p.failures,
  }));
  if (points.every((p) => p.checks === 0)) {
    return <EmptyState title="No uptime data yet" description="Uptime history appears once checks have run." />;
  }
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <BarChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.25} />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={false} minTickGap={32} />
          <YAxis domain={[0, 100]} tick={AXIS} tickLine={false} axisLine={false} width={48} tickFormatter={(v) => `${v}%`} />
          <Tooltip
            contentStyle={TOOLTIP_STYLE}
            formatter={(v, _name, item) => [
              `${Number(v)}% (${item?.payload?.failures ?? 0} failed of ${item?.payload?.checks ?? 0})`,
              "Uptime",
            ]}
          />
          <Bar dataKey="uptime" fill="#10b981" radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
