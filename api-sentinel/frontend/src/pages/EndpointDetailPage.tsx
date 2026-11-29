import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ResponseTimeChart, UptimeChart } from "../components/Charts";
import ConfirmDialog from "../components/ConfirmDialog";
import EmptyState from "../components/EmptyState";
import ErrorState from "../components/ErrorState";
import PageHeader from "../components/PageHeader";
import Pagination from "../components/Pagination";
import RangeSelect from "../components/RangeSelect";
import { Skeleton, Spinner, TableSkeleton } from "../components/Skeleton";
import StatCard from "../components/StatCard";
import StatusBadge from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { analyticsApi, endpointApi } from "../services/api";
import { getErrorMessage } from "../services/http";
import type { RangePreset } from "../types";
import { formatDateTime, formatInterval, formatMs, formatPercent } from "../utils/format";

const PAGE_SIZE = 15;

export default function EndpointDetailPage() {
  const { id } = useParams();
  const endpointId = Number(id);
  const navigate = useNavigate();
  const toast = useToast();
  const [range, setRange] = useState<RangePreset>("24h");
  const [successFilter, setSuccessFilter] = useState<"" | "true" | "false">("");
  const [page, setPage] = useState(1);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => setPage(1), [successFilter, range]);

  const endpoint = useAsync(() => endpointApi.get(endpointId), [endpointId]);
  const stats = useAsync(() => endpointApi.stats(endpointId, range), [endpointId, range]);
  const series = useAsync(() => analyticsApi.timeseries(range, endpointId), [endpointId, range]);
  const results = useAsync(
    () =>
      endpointApi.results(endpointId, {
        page,
        page_size: PAGE_SIZE,
        range,
        success: successFilter === "" ? undefined : successFilter === "true",
      }),
    [endpointId, page, range, successFilter],
  );

  function reloadAll() {
    endpoint.reload();
    stats.reload();
    series.reload();
    results.reload();
  }

  async function checkNow() {
    try {
      await endpointApi.checkNow(endpointId);
      toast.info("Check queued — results will appear shortly");
      setTimeout(reloadAll, 3000);
    } catch (e) {
      toast.error(getErrorMessage(e));
    }
  }

  async function togglePause() {
    if (!endpoint.data) return;
    try {
      if (endpoint.data.is_paused) await endpointApi.resume(endpointId);
      else await endpointApi.pause(endpointId);
      toast.success(endpoint.data.is_paused ? "Monitoring resumed" : "Monitoring paused");
      endpoint.reload();
    } catch (e) {
      toast.error(getErrorMessage(e));
    }
  }

  async function doDelete() {
    setBusy(true);
    try {
      await endpointApi.remove(endpointId);
      toast.success("Endpoint deleted");
      navigate("/endpoints", { replace: true });
    } catch (e) {
      toast.error(getErrorMessage(e));
      setBusy(false);
    }
  }

  if (Number.isNaN(endpointId)) return <ErrorState message="Invalid endpoint" />;
  if (endpoint.loading && !endpoint.data) return <Spinner />;
  if (endpoint.error || !endpoint.data) return <ErrorState message={endpoint.error ?? "Endpoint not found"} onRetry={endpoint.reload} />;

  const e = endpoint.data;
  const st = stats.data;

  return (
    <>
      <div className="mb-3 text-sm"><Link to="/endpoints" className="text-slate-500 hover:text-brand-600">← Endpoints</Link></div>
      <PageHeader
        title={e.name}
        subtitle={`${e.method} ${e.url}`}
        actions={
          <>
            <StatusBadge status={e.status} />
            <button className="btn-secondary" onClick={checkNow} disabled={e.is_paused}>Check now</button>
            <button className="btn-secondary" onClick={togglePause}>{e.is_paused ? "Resume" : "Pause"}</button>
            <Link to={`/endpoints/${e.id}/edit`} className="btn-secondary">Edit</Link>
            <button className="btn-danger" onClick={() => setConfirmDelete(true)}>Delete</button>
          </>
        }
      />

      <div className="card mb-6 grid gap-4 p-5 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div><p className="text-slate-500">Interval</p><p className="font-medium">{formatInterval(e.interval_seconds)}</p></div>
        <div><p className="text-slate-500">Timeout</p><p className="font-medium">{e.timeout_seconds}s</p></div>
        <div><p className="text-slate-500">Expected status</p><p className="font-mono font-medium">{e.expected_status}</p></div>
        <div><p className="text-slate-500">Incident after</p><p className="font-medium">{e.failure_threshold} failures</p></div>
        <div><p className="text-slate-500">Last check</p><p className="font-medium">{formatDateTime(e.last_checked_at)}</p></div>
        <div><p className="text-slate-500">Next check</p><p className="font-medium">{e.is_paused ? "Paused" : formatDateTime(e.next_check_at)}</p></div>
        <div><p className="text-slate-500">Consecutive failures</p><p className="font-medium">{e.consecutive_failures}</p></div>
        <div>
          <p className="text-slate-500">Tags</p>
          <p className="font-medium">{e.tags.length ? e.tags.join(", ") : "—"}</p>
        </div>
      </div>

      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Performance</h2>
        <RangeSelect value={range} onChange={setRange} />
      </div>

      {stats.error ? (
        <ErrorState message={stats.error} onRetry={stats.reload} />
      ) : (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {st ? (
            <>
              <StatCard label="Uptime" value={formatPercent(st.uptime_percentage)} accent={st.uptime_percentage !== null && st.uptime_percentage < 99 ? "amber" : "green"} hint={`${st.total_checks} checks, ${st.failed_checks} failed`} />
              <StatCard label="Avg response" value={formatMs(st.avg_response_time_ms)} hint={`min ${formatMs(st.min_response_time_ms)} · max ${formatMs(st.max_response_time_ms)}`} />
              <StatCard label="p95 response" value={formatMs(st.p95_response_time_ms)} />
              <StatCard label="Incidents" value={st.incidents} accent={st.incidents > 0 ? "red" : undefined} />
            </>
          ) : (
            Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-28" />)
          )}
        </div>
      )}

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <section className="card p-5">
          <h3 className="mb-4 text-base font-semibold">Response time</h3>
          {series.error ? <ErrorState message={series.error} onRetry={series.reload} /> : series.data ? <ResponseTimeChart data={series.data} /> : <Skeleton className="h-64" />}
        </section>
        <section className="card p-5">
          <h3 className="mb-4 text-base font-semibold">Uptime</h3>
          {series.error ? <ErrorState message={series.error} onRetry={series.reload} /> : series.data ? <UptimeChart data={series.data} /> : <Skeleton className="h-64" />}
        </section>
      </div>

      <section className="card mt-6 overflow-hidden">
        <div className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <h3 className="text-base font-semibold">Monitoring history</h3>
          <select className="input sm:w-44" aria-label="Filter by result" value={successFilter} onChange={(ev) => setSuccessFilter(ev.target.value as "" | "true" | "false")}>
            <option value="">All results</option>
            <option value="true">Successful</option>
            <option value="false">Failed</option>
          </select>
        </div>
        {results.error ? (
          <div className="p-4"><ErrorState message={results.error} onRetry={results.reload} /></div>
        ) : results.loading && !results.data ? (
          <TableSkeleton />
        ) : results.data && results.data.items.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800">
                <thead><tr><th className="th">Time</th><th className="th">Result</th><th className="th">Status</th><th className="th">Response</th><th className="th">Error</th></tr></thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {results.data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="td whitespace-nowrap">{formatDateTime(r.checked_at)}</td>
                      <td className="td"><StatusBadge status={r.success ? "up" : "down"} /></td>
                      <td className="td font-mono">{r.status_code ?? "—"}</td>
                      <td className="td">{formatMs(r.response_time_ms)}</td>
                      <td className="td max-w-xs truncate text-slate-500" title={r.error_message ?? undefined}>{r.error_message ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={results.data.page} pages={results.data.pages} total={results.data.total} pageSize={results.data.page_size} onChange={setPage} />
          </>
        ) : (
          <EmptyState title="No results" description="No checks match this range and filter yet." />
        )}
      </section>

      <ConfirmDialog
        open={confirmDelete}
        title="Delete endpoint?"
        message={`This permanently deletes "${e.name}" with its history and incidents.`}
        confirmLabel="Delete"
        destructive
        busy={busy}
        onConfirm={doDelete}
        onCancel={() => setConfirmDelete(false)}
      />
    </>
  );
}
