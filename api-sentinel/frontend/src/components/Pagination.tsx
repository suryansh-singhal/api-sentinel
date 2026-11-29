interface Props {
  page: number;
  pages: number;
  total: number;
  pageSize: number;
  onChange: (page: number) => void;
}

export default function Pagination({ page, pages, total, pageSize, onChange }: Props) {
  if (total === 0) return null;
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);
  return (
    <nav
      className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-sm dark:border-slate-800"
      aria-label="Pagination"
    >
      <span className="text-slate-500 dark:text-slate-400">
        {from}–{to} of {total}
      </span>
      <div className="flex items-center gap-2">
        <button className="btn-secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          Previous
        </button>
        <span className="px-2 text-slate-600 dark:text-slate-300">
          Page {page} of {Math.max(pages, 1)}
        </span>
        <button className="btn-secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Next
        </button>
      </div>
    </nav>
  );
}
