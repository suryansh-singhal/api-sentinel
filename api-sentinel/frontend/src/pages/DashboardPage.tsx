import { useState } from "react";
import { Link } from "react-router-dom";
import { ResponseTimeChart, UptimeChart } from "../components/Charts";
import EmptyState from "../components/EmptyState";
import ErrorState from "../components/ErrorState";
import PageHeader from "../components/PageHeader";
import RangeSelect from "../components/RangeSelect";
import { Skeleton, TableSkeleton } from "../components/Skeleton";
import StatCard from "../components/StatCard";
import StatusBadge from "../components/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { analyticsApi, incidentApi } from "../services/api";
import type { RangePreset } from "../types";
import { formatDuration, formatMs, formatPercent, formatRelative } from "../utils/format";

export default function DashboardPage() {
  const [range, setRange] = useState<RangePreset>("24h");
  const summary = useAsync(() => analyticsApi.summary(range), [range]);
  const series = useAsync(() => analyticsApi.timeseries(range), [range]);
  const overview = useAsync(() => analyticsApi.overview(range), [range]);
  const incidents = useAsync(() => incidentApi.list({ page: 1, page_size: 5 }), []);

  const s = summary.data;
  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Live health and performance across all your endpoints"
        actions={<RangeSelect value={range} onChange={setRange} />}
      />

      {summary.error ? (
        <ErrorState message={summary.error} onRetry={summary.reload} />
      ) : (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {summary.loading && !s ? (
            Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-28" />)
          ) : s ? (
            <>
              <StatCard label="Total endpoints" value={s.total_endpoints} />
              <StatCard label="Healthy" value={s.healthy_endpoints} accent="green" />
              <StatCard label="Unhealthy" value={s.unhealthy_endpoints} accent={s.unhealthy_endpoints > 0 ? "red" : undefined} />
              <StatCard label="Paused" value={s.paused_endpoints} accent="slate" hint={s.unknown_endpoints ? `${s.unknown_endpoints} awaiting first check` : undefined} />
              <StatCard label="Overall uptime" value={formatPercent(s.uptime_percentage)} accent={s.uptime_percentage !== null && s.uptime_percentage < 99 ? "amber" : "green"} hint={`${s.total_checks.toLocaleString()} checks`} />
              <StatCard label="Avg response time" value={formatMs(s.average_response_time_ms)} />
              <StatCard label="Failed checks" value={s.failed_checks.toLocaleString()} accent={s.failed_checks > 0 ? "red" : undefined} />
              <StatCard label="Open incidents" value={s.open_incidents} accent={s.open_incidents > 0 ? "red" : "green"} hint={`${s.incidents_in_range} in range`} />
            </>
          ) : null}
        </div>
      )}

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <section className="card p-5">
          <h2 className="mb-4 text-base font-semibold">Response time</h2>
          {series.error ? <ErrorState message={series.error} onRetry={series.reload} /> : series.data ? <ResponseTimeChart data={series.data} /> : <Skeleton className="h-64" />}
        </section>
        <section className="card p-5">
          <h2 className="mb-4 text-base font-semibold">Uptime history</h2>
          {series.error ? <ErrorState message={series.error} onRetry={series.reload} /> : series.data ? <UptimeChart data={series.data} /> : <Skeleton className="h-64" />}
        </section>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-5">
        <section className="card overflow-hidden xl:col-span-3">
          <div className="flex items-center justify-between px-5 py-4">
            <h2 className="text-base font-semibold">Endpoint status</h2>
            <Link to="/endpoints" className="text-sm font-medium text-brand-600 hover:underline">View all</Link>
          </div>
          {overview.error ? (
            <div className="p-4"><ErrorState message={overview.error} onRetry={overview.reload} /></div>
          ) : overview.loading && !overview.data ? (
            <TableSkeleton />
          ) : overview.data && overview.data.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800">
                <thead><tr><th className="th">Endpoint</th><th className="th">Status</th><th className="th">Uptime</th><th className="th">Avg</th><th className="th">Last check</th></tr></thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {overview.data.map((e) => (
                    <tr key={e.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="td">
                        <Link to={`/endpoints/${e.id}`} className="font-medium hover:text-brand-600">{e.name}</Link>
                        <div className="max-w-[220px] truncate text-xs text-slate-500">{e.method} {e.url}</div>
                      </td>
                      <td className="td"><StatusBadge status={e.status} /></td>
                      <td className="td">{formatPercent(e.uptime_percentage)}</td>
                      <td className="td">{formatMs(e.avg_response_time_ms)}</td>
                      <td className="td text-slate-500">{formatRelative(e.last_checked_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No endpoints yet" description="Add your first endpoint to start monitoring." action={<Link to="/endpoints/new" className="btn-primary">Add endpoint</Link>} />
          )}
        </section>

        <section className="card overflow-hidden xl:col-span-2">
          <div className="flex items-center justify-between px-5 py-4">
            <h2 className="text-base font-semibold">Recent incidents</h2>
            <Link to="/incidents" className="text-sm font-medium text-brand-600 hover:underline">View all</Link>
          </div>
          {incidents.error ? (
            <div className="p-4"><ErrorState message={incidents.error} onRetry={incidents.reload} /></div>
          ) : incidents.loading && !incidents.data ? (
            <TableSkeleton rows={3} />
          ) : incidents.data && incidents.data.items.length > 0 ? (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {incidents.data.items.map((i) => (
                <li key={i.id} className="px-5 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <Link to={`/endpoints/${i.endpoint_id}`} className="truncate text-sm font-medium hover:text-brand-600">{i.endpoint_name}</Link>
                    <StatusBadge status={i.status} />
                  </div>
                  <p className="mt-1 truncate text-xs text-slate-500">{i.failure_reason ?? "Unknown failure"}</p>
                  <p className="text-xs text-slate-400">{formatRelative(i.started_at)} · {formatDuration(i.duration_seconds)}</p>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No incidents" description="All clear — nothing has gone down." />
          )}
        </section>
      </div>
    </>
  );
}
