import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import EmptyState from "../components/EmptyState";
import ErrorState from "../components/ErrorState";
import PageHeader from "../components/PageHeader";
import Pagination from "../components/Pagination";
import { TableSkeleton } from "../components/Skeleton";
import StatusBadge from "../components/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { incidentApi } from "../services/api";
import { formatDateTime, formatDuration } from "../utils/format";

const PAGE_SIZE = 15;

export default function IncidentsPage() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [status]);

  const list = useAsync(() => incidentApi.list({ page, page_size: PAGE_SIZE, status }), [page, status]);
  const data = list.data;

  return (
    <>
      <PageHeader title="Incidents" subtitle="Outages detected after consecutive failed checks" />
      <div className="card overflow-hidden">
        <div className="border-b border-slate-200 p-4 dark:border-slate-800">
          <select className="input sm:w-48" aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All incidents</option>
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
          </select>
        </div>
        {list.error ? (
          <div className="p-4"><ErrorState message={list.error} onRetry={list.reload} /></div>
        ) : list.loading && !data ? (
          <TableSkeleton />
        ) : data && data.items.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800">
                <thead>
                  <tr><th className="th">Endpoint</th><th className="th">Status</th><th className="th">Started</th><th className="th">Duration</th><th className="th">Failed checks</th><th className="th">Reason</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.items.map((i) => (
                    <tr key={i.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="td">
                        <Link to={`/endpoints/${i.endpoint_id}`} className="font-medium hover:text-brand-600">{i.endpoint_name}</Link>
                        <div className="max-w-[220px] truncate text-xs text-slate-500">{i.endpoint_url}</div>
                      </td>
                      <td className="td"><StatusBadge status={i.status} /></td>
                      <td className="td whitespace-nowrap">{formatDateTime(i.started_at)}</td>
                      <td className="td whitespace-nowrap">{formatDuration(i.duration_seconds)}{i.status === "open" && <span className="ml-1 text-xs text-slate-400">(ongoing)</span>}</td>
                      <td className="td">{i.failed_checks}</td>
                      <td className="td max-w-xs truncate text-slate-500" title={i.failure_reason ?? undefined}>
                        {i.failure_reason ?? "—"}{i.last_status_code ? ` (HTTP ${i.last_status_code})` : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={data.page_size} onChange={setPage} />
          </>
        ) : (
          <EmptyState title={status ? "No matching incidents" : "No incidents"} description="When an endpoint fails repeatedly, an incident will be opened here." />
        )}
      </div>
    </>
  );
}
