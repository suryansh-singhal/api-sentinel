import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import ErrorState from "../components/ErrorState";
import PageHeader from "../components/PageHeader";
import { Spinner } from "../components/Skeleton";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { endpointApi } from "../services/api";
import { getErrorMessage, getFieldErrors } from "../services/http";
import { BODY_METHODS, HTTP_METHODS, type Endpoint, type EndpointInput, type HttpMethod } from "../types";
import { parseTags } from "../utils/format";

interface HeaderRow {
  key: string;
  value: string;
}

interface FormState {
  name: string;
  url: string;
  method: HttpMethod;
  interval_seconds: string;
  timeout_seconds: string;
  expected_status: string;
  failure_threshold: string;
  request_body: string;
  tags: string;
  headers: HeaderRow[];
}

const EMPTY: FormState = {
  name: "",
  url: "https://",
  method: "GET",
  interval_seconds: "60",
  timeout_seconds: "10",
  expected_status: "200-299",
  failure_threshold: "3",
  request_body: "",
  tags: "",
  headers: [],
};

function fromEndpoint(e: Endpoint): FormState {
  return {
    name: e.name,
    url: e.url,
    method: e.method,
    interval_seconds: String(e.interval_seconds),
    timeout_seconds: String(e.timeout_seconds),
    expected_status: e.expected_status,
    failure_threshold: String(e.failure_threshold),
    request_body: e.request_body ?? "",
    tags: e.tags.join(", "),
    // Sensitive values arrive masked; they are sent back unchanged and the server keeps the stored secret.
    headers: Object.entries(e.headers).map(([key, value]) => ({ key, value })),
  };
}

export default function EndpointFormPage() {
  const { id } = useParams();
  const editId = id ? Number(id) : null;
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState<FormState>(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [generalError, setGeneralError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const existing = useAsync(
    () => (editId !== null ? endpointApi.get(editId) : Promise.resolve(null)),
    [editId],
  );

  useEffect(() => {
    if (existing.data) setForm(fromEndpoint(existing.data));
  }, [existing.data]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));
  const err = (name: string): string | undefined =>
    errors[name] ?? Object.entries(errors).find(([k]) => k.startsWith(`${name}.`))?.[1];
  const supportsBody = BODY_METHODS.includes(form.method);

  function validate(): Record<string, string> {
    const out: Record<string, string> = {};
    if (!form.name.trim()) out.name = "Name is required";
    if (!/^https?:\/\//i.test(form.url.trim())) out.url = "URL must start with http:// or https://";
    const interval = Number(form.interval_seconds);
    const timeout = Number(form.timeout_seconds);
    if (!Number.isInteger(interval) || interval <= 0) out.interval_seconds = "Enter a whole number of seconds";
    if (!Number.isInteger(timeout) || timeout <= 0) out.timeout_seconds = "Enter a whole number of seconds";
    if (!out.interval_seconds && !out.timeout_seconds && timeout >= interval)
      out.timeout_seconds = "Timeout must be shorter than the interval";
    const threshold = Number(form.failure_threshold);
    if (!Number.isInteger(threshold) || threshold < 1 || threshold > 10) out.failure_threshold = "Enter a number between 1 and 10";
    if (!form.expected_status.trim()) out.expected_status = "Expected status is required";
    const keys = form.headers.map((h) => h.key.trim().toLowerCase()).filter(Boolean);
    if (new Set(keys).size !== keys.length) out.headers = "Duplicate header names";
    return out;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setGeneralError(null);
    const local = validate();
    setErrors(local);
    if (Object.keys(local).length > 0) return;

    const headers: Record<string, string> = {};
    for (const h of form.headers) if (h.key.trim()) headers[h.key.trim()] = h.value;
    const body: EndpointInput = {
      name: form.name.trim(),
      url: form.url.trim(),
      method: form.method,
      interval_seconds: Number(form.interval_seconds),
      timeout_seconds: Number(form.timeout_seconds),
      expected_status: form.expected_status.trim(),
      failure_threshold: Number(form.failure_threshold),
      headers,
      request_body: supportsBody && form.request_body.trim() ? form.request_body : null,
      tags: parseTags(form.tags),
    };

    setSaving(true);
    try {
      const saved = editId !== null ? await endpointApi.update(editId, body) : await endpointApi.create(body);
      toast.success(editId !== null ? "Endpoint updated" : "Endpoint added — first check is on its way");
      navigate(`/endpoints/${saved.id}`);
    } catch (e2) {
      const fields = getFieldErrors(e2);
      if (fields.length > 0) {
        setErrors(Object.fromEntries(fields.map((f) => [f.field, f.message])));
        if (fields.some((f) => f.field === "request")) setGeneralError(fields.find((f) => f.field === "request")?.message ?? null);
      } else {
        setGeneralError(getErrorMessage(e2));
      }
    } finally {
      setSaving(false);
    }
  }

  if (editId !== null && existing.loading && !existing.data) return <Spinner />;
  if (editId !== null && existing.error) return <ErrorState message={existing.error} onRetry={existing.reload} />;

  return (
    <>
      <PageHeader title={editId !== null ? "Edit endpoint" : "Add endpoint"} subtitle="Configure what to monitor and how often" />
      <form onSubmit={onSubmit} className="card max-w-3xl space-y-6 p-6" noValidate>
        {generalError && (
          <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{generalError}</div>
        )}

        <div className="grid gap-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label htmlFor="name" className="label">Name</label>
            <input id="name" className="input" value={form.name} maxLength={100} onChange={(e) => set("name", e.target.value)} placeholder="Payments API" />
            {err("name") && <p className="field-error">{err("name")}</p>}
          </div>
          <div className="sm:col-span-2 grid gap-5 sm:grid-cols-[8rem_1fr]">
            <div>
              <label htmlFor="method" className="label">Method</label>
              <select id="method" className="input" value={form.method} onChange={(e) => set("method", e.target.value as HttpMethod)}>
                {HTTP_METHODS.map((m) => <option key={m}>{m}</option>)}
              </select>
              {err("method") && <p className="field-error">{err("method")}</p>}
            </div>
            <div>
              <label htmlFor="url" className="label">URL</label>
              <input id="url" className="input font-mono" value={form.url} onChange={(e) => set("url", e.target.value)} placeholder="https://api.example.com/health" />
              {err("url") && <p className="field-error">{err("url")}</p>}
              <p className="mt-1 text-xs text-slate-500">Private, loopback and cloud-metadata addresses are blocked.</p>
            </div>
          </div>
          <div>
            <label htmlFor="interval" className="label">Check interval (seconds)</label>
            <input id="interval" type="number" className="input" value={form.interval_seconds} onChange={(e) => set("interval_seconds", e.target.value)} />
            {err("interval_seconds") && <p className="field-error">{err("interval_seconds")}</p>}
          </div>
          <div>
            <label htmlFor="timeout" className="label">Timeout (seconds)</label>
            <input id="timeout" type="number" className="input" value={form.timeout_seconds} onChange={(e) => set("timeout_seconds", e.target.value)} />
            {err("timeout_seconds") && <p className="field-error">{err("timeout_seconds")}</p>}
          </div>
          <div>
            <label htmlFor="expected" className="label">Expected status</label>
            <input id="expected" className="input font-mono" value={form.expected_status} onChange={(e) => set("expected_status", e.target.value)} placeholder="200-299 or 200,204" />
            {err("expected_status") && <p className="field-error">{err("expected_status")}</p>}
          </div>
          <div>
            <label htmlFor="threshold" className="label">Failures before incident</label>
            <input id="threshold" type="number" min={1} max={10} className="input" value={form.failure_threshold} onChange={(e) => set("failure_threshold", e.target.value)} />
            {err("failure_threshold") && <p className="field-error">{err("failure_threshold")}</p>}
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="tags" className="label">Tags <span className="text-slate-400">(comma separated)</span></label>
            <input id="tags" className="input" value={form.tags} onChange={(e) => set("tags", e.target.value)} placeholder="production, payments" />
            {err("tags") && <p className="field-error">{err("tags")}</p>}
          </div>
        </div>

        <fieldset>
          <div className="mb-2 flex items-center justify-between">
            <legend className="label mb-0">Request headers</legend>
            <button type="button" className="btn-ghost px-2 py-1 text-brand-600" onClick={() => set("headers", [...form.headers, { key: "", value: "" }])}>
              + Add header
            </button>
          </div>
          {form.headers.length === 0 && <p className="text-sm text-slate-500">No custom headers.</p>}
          <div className="space-y-2">
            {form.headers.map((h, i) => (
              <div key={i} className="flex gap-2">
                <input aria-label={`Header name ${i + 1}`} className="input" placeholder="Authorization" value={h.key}
                  onChange={(e) => set("headers", form.headers.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))} />
                <input aria-label={`Header value ${i + 1}`} className="input" placeholder="Bearer …" value={h.value}
                  onChange={(e) => set("headers", form.headers.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))} />
                <button type="button" aria-label={`Remove header ${i + 1}`} className="btn-ghost px-2" onClick={() => set("headers", form.headers.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
          </div>
          {err("headers") && <p className="field-error">{err("headers")}</p>}
          {editId !== null && form.headers.length > 0 && (
            <p className="mt-2 text-xs text-slate-500">Sensitive values are masked. Leave a masked value unchanged to keep the stored secret.</p>
          )}
        </fieldset>

        {supportsBody && (
          <div>
            <label htmlFor="body" className="label">Request body</label>
            <textarea id="body" rows={5} className="input font-mono" value={form.request_body} onChange={(e) => set("request_body", e.target.value)} placeholder='{"ping": true}' />
            {err("request_body") && <p className="field-error">{err("request_body")}</p>}
          </div>
        )}

        <div className="flex justify-end gap-3 border-t border-slate-200 pt-5 dark:border-slate-800">
          <Link to={editId !== null ? `/endpoints/${editId}` : "/endpoints"} className="btn-secondary">Cancel</Link>
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? "Saving…" : editId !== null ? "Save changes" : "Add endpoint"}
          </button>
        </div>
      </form>
    </>
  );
}
