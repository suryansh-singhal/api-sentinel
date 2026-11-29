import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import ConfirmDialog from "../components/ConfirmDialog";
import EmptyState from "../components/EmptyState";
import ErrorState from "../components/ErrorState";
import PageHeader from "../components/PageHeader";
import Pagination from "../components/Pagination";
import { TableSkeleton } from "../components/Skeleton";
import StatusBadge from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { useDebounce } from "../hooks/useDebounce";
import { endpointApi } from "../services/api";
import { getErrorMessage } from "../services/http";
import type { Endpoint } from "../types";
import { formatInterval, formatMs, formatRelative } from "../utils/format";

const PAGE_SIZE = 10;
const STATUSES = [
  { value: "", label: "All statuses" },
  { value: "up", label: "Healthy" },
  { value: "down", label: "Down" },
  { value: "paused", label: "Paused" },
  { value: "unknown", label: "Pending" },
];

export default function EndpointsPage() {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [toDelete, setToDelete] = useState<Endpoint | null>(null);
  const [busy, setBusy] = useState(false);
  const debounced = useDebounce(search);

  useEffect(() => setPage(1), [debounced, status]);

  const list = useAsync(
    () => endpointApi.list({ page, page_size: PAGE_SIZE, search: debounced, status, sort_by: "created_at", order: "desc" }),
    [page, debounced, status],
  );

  async function togglePause(e: Endpoint) {
    try {
      if (e.is_paused) await endpointApi.resume(e.id);
      else await endpointApi.pause(e.id);
      toast.success(e.is_paused ? `Resumed ${e.name}` : `Paused ${e.name}`);
      list.reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  }

  async function confirmDelete() {
    if (!toDelete) return;
    setBusy(true);
    try {
      await endpointApi.remove(toDelete.id);
      toast.success(`Deleted ${toDelete.name}`);
      setToDelete(null);
      if (list.data && list.data.items.length === 1 && page > 1) setPage(page - 1);
      else list.reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const data = list.data;
  const filtered = Boolean(debounced || status);

  return (
    <>
      <PageHeader
        title="Endpoints"
        subtitle="Everything you are monitoring"
        actions={<Link to="/endpoints/new" className="btn-primary">+ Add endpoint</Link>}
      />
      <div className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-200 p-4 dark:border-slate-800 sm:flex-row">
          <input
            className="input sm:max-w-xs"
            placeholder="Search by name or URL…"
            aria-label="Search endpoints"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select className="input sm:w-48" aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => (
              <option key={s.value} value={s.value}>{s.label}</option>
            ))}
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
                  <tr>
                    <th className="th">Name</th><th className="th">Status</th><th className="th">Interval</th>
                    <th className="th">Last response</th><th className="th">Last check</th><th className="th text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.items.map((e) => (
                    <tr key={e.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="td">
                        <Link to={`/endpoints/${e.id}`} className="font-medium hover:text-brand-600">{e.name}</Link>
                        <div className="max-w-xs truncate text-xs text-slate-500">
                          <span className="font-mono">{e.method}</span> {e.url}
                        </div>
                        {e.tags.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {e.tags.map((t) => (
                              <span key={t} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">{t}</span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="td"><StatusBadge status={e.status} /></td>
                      <td className="td">{formatInterval(e.interval_seconds)}</td>
                      <td className="td">{formatMs(e.last_response_time_ms)}{e.last_status_code ? <span className="ml-1 text-xs text-slate-400">({e.last_status_code})</span> : null}</td>
                      <td className="td text-slate-500">{formatRelative(e.last_checked_at)}</td>
                      <td className="td">
                        <div className="flex justify-end gap-1">
                          <button className="btn-ghost px-2 py-1" onClick={() => togglePause(e)}>{e.is_paused ? "Resume" : "Pause"}</button>
                          <Link to={`/endpoints/${e.id}/edit`} className="btn-ghost px-2 py-1">Edit</Link>
                          <button className="btn-ghost px-2 py-1 text-red-600 dark:text-red-400" onClick={() => setToDelete(e)}>Delete</button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={data.page_size} onChange={setPage} />
          </>
        ) : (
          <EmptyState
            title={filtered ? "No matching endpoints" : "No endpoints yet"}
            description={filtered ? "Try changing your search or filters." : "Add an API endpoint and API Sentinel will start checking it right away."}
            action={!filtered ? <Link to="/endpoints/new" className="btn-primary">Add your first endpoint</Link> : undefined}
          />
        )}
      </div>

      <ConfirmDialog
        open={toDelete !== null}
        title="Delete endpoint?"
        message={`This permanently deletes "${toDelete?.name ?? ""}" together with its monitoring history and incidents.`}
        confirmLabel="Delete"
        destructive
        busy={busy}
        onConfirm={confirmDelete}
        onCancel={() => setToDelete(null)}
      />
    </>
  );
}
