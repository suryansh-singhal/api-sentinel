import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import ErrorState from "../components/ErrorState";
import PageHeader from "../components/PageHeader";
import Pagination from "../components/Pagination";
import { TableSkeleton } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { notificationApi, userApi } from "../services/api";
import { getErrorMessage, getFieldErrors } from "../services/http";
import { formatDateTime } from "../utils/format";

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <section className="card p-6">
      <h2 className="text-base font-semibold">{title}</h2>
      {description && <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{description}</p>}
      <div className="mt-5">{children}</div>
    </section>
  );
}

export default function SettingsPage() {
  const { user, setUser } = useAuth();
  const { theme, setTheme } = useTheme();
  const toast = useToast();

  const [fullName, setFullName] = useState("");
  const [alertEmail, setAlertEmail] = useState("");
  const [alertsEnabled, setAlertsEnabled] = useState(true);
  const [profileErrors, setProfileErrors] = useState<Record<string, string>>({});
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const [savingPw, setSavingPw] = useState(false);

  const [sendingTest, setSendingTest] = useState(false);
  const [logPage, setLogPage] = useState(1);

  const status = useAsync(() => notificationApi.status(), []);
  const logs = useAsync(() => notificationApi.logs(logPage, 8), [logPage]);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name ?? "");
      setAlertEmail(user.alert_email ?? "");
      setAlertsEnabled(user.email_alerts_enabled);
    }
  }, [user]);

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    setProfileErrors({});
    setSavingProfile(true);
    try {
      const updated = await userApi.update({
        full_name: fullName.trim() || null,
        alert_email: alertEmail.trim() || null,
        email_alerts_enabled: alertsEnabled,
      });
      setUser(updated);
      toast.success("Settings saved");
      status.reload();
    } catch (err) {
      const fields = getFieldErrors(err);
      if (fields.length) setProfileErrors(Object.fromEntries(fields.map((f) => [f.field, f.message])));
      else toast.error(getErrorMessage(err));
    } finally {
      setSavingProfile(false);
    }
  }

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    setPwError(null);
    if (newPw.length < 8 || !/[A-Za-z]/.test(newPw) || !/\d/.test(newPw)) {
      setPwError("New password needs at least 8 characters, including a letter and a digit");
      return;
    }
    setSavingPw(true);
    try {
      await userApi.changePassword(currentPw, newPw);
      setCurrentPw("");
      setNewPw("");
      toast.success("Password changed");
    } catch (err) {
      setPwError(getFieldErrors(err)[0]?.message ?? getErrorMessage(err));
    } finally {
      setSavingPw(false);
    }
  }

  async function sendTest() {
    setSendingTest(true);
    try {
      const res = await notificationApi.sendTest();
      if (res.status === "sent") toast.success("Test email sent");
      else if (res.status === "skipped") toast.info(res.detail ?? "SMTP is not configured on the server");
      else toast.error(res.detail ?? "Test email failed");
      logs.reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSendingTest(false);
    }
  }

  const smtp = status.data;
  return (
    <>
      <PageHeader title="Settings" subtitle="Account, alerts and appearance" />
      <div className="max-w-3xl space-y-6">
        <Section title="Profile & alerts" description="Choose where incident emails are delivered.">
          <form onSubmit={saveProfile} className="space-y-5" noValidate>
            <div>
              <label htmlFor="full_name" className="label">Full name</label>
              <input id="full_name" className="input" value={fullName} maxLength={100} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <label htmlFor="account_email" className="label">Account email</label>
              <input id="account_email" className="input" value={user?.email ?? ""} disabled readOnly />
            </div>
            <div>
              <label htmlFor="alert_email" className="label">Alert email <span className="text-slate-400">(optional)</span></label>
              <input id="alert_email" type="email" className="input" placeholder={user?.email} value={alertEmail} onChange={(e) => setAlertEmail(e.target.value)} />
              {profileErrors.alert_email && <p className="field-error">{profileErrors.alert_email}</p>}
              <p className="mt-1 text-xs text-slate-500">Leave blank to use your account email.</p>
            </div>
            <label className="flex items-center gap-3 text-sm">
              <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-brand-600" checked={alertsEnabled} onChange={(e) => setAlertsEnabled(e.target.checked)} />
              Send me email alerts when an endpoint goes down or recovers
            </label>
            <button type="submit" className="btn-primary" disabled={savingProfile}>{savingProfile ? "Saving…" : "Save changes"}</button>
          </form>
        </Section>

        <Section title="Email delivery" description="SMTP is configured by the server administrator through environment variables.">
          {status.error ? (
            <ErrorState message={status.error} onRetry={status.reload} />
          ) : smtp ? (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="text-sm">
                <p>
                  Status:{" "}
                  <span className={smtp.smtp_configured ? "font-medium text-emerald-600" : "font-medium text-amber-600"}>
                    {smtp.smtp_configured ? "SMTP configured" : "SMTP not configured — alerts are skipped"}
                  </span>
                </p>
                <p className="mt-1 text-slate-500">Alerts go to {smtp.recipient}</p>
              </div>
              <button className="btn-secondary" onClick={sendTest} disabled={sendingTest}>{sendingTest ? "Sending…" : "Send test email"}</button>
            </div>
          ) : (
            <p className="text-sm text-slate-500">Loading…</p>
          )}

          <h3 className="mb-2 mt-8 text-sm font-semibold">Recent notifications</h3>
          {logs.error ? (
            <ErrorState message={logs.error} onRetry={logs.reload} />
          ) : logs.loading && !logs.data ? (
            <TableSkeleton rows={3} />
          ) : logs.data && logs.data.items.length > 0 ? (
            <div className="overflow-hidden rounded-lg border border-slate-200 dark:border-slate-800">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800">
                  <thead><tr><th className="th">When</th><th className="th">Event</th><th className="th">Endpoint</th><th className="th">Status</th></tr></thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {logs.data.items.map((l) => (
                      <tr key={l.id}>
                        <td className="td whitespace-nowrap">{formatDateTime(l.created_at)}</td>
                        <td className="td">{l.event.replace("_", " ")}</td>
                        <td className="td">{l.endpoint_name ?? "—"}</td>
                        <td className="td" title={l.error ?? undefined}>{l.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={logs.data.page} pages={logs.data.pages} total={logs.data.total} pageSize={logs.data.page_size} onChange={setLogPage} />
            </div>
          ) : (
            <p className="text-sm text-slate-500">No notifications have been sent yet.</p>
          )}
        </Section>

        <Section title="Appearance">
          <div className="inline-flex rounded-lg border border-slate-300 p-0.5 dark:border-slate-700" role="group" aria-label="Theme">
            {(["light", "dark"] as const).map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={theme === t}
                onClick={() => setTheme(t)}
                className={`rounded-md px-4 py-1.5 text-sm font-medium capitalize ${theme === t ? "bg-brand-600 text-white" : "text-slate-600 dark:text-slate-300"}`}
              >
                {t}
              </button>
            ))}
          </div>
        </Section>

        <Section title="Change password">
          <form onSubmit={changePassword} className="space-y-5" noValidate>
            {pwError && <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{pwError}</div>}
            <div>
              <label htmlFor="current_pw" className="label">Current password</label>
              <input id="current_pw" type="password" autoComplete="current-password" className="input" value={currentPw} onChange={(e) => setCurrentPw(e.target.value)} />
            </div>
            <div>
              <label htmlFor="new_pw" className="label">New password</label>
              <input id="new_pw" type="password" autoComplete="new-password" className="input" value={newPw} onChange={(e) => setNewPw(e.target.value)} />
            </div>
            <button type="submit" className="btn-primary" disabled={savingPw || !currentPw || !newPw}>{savingPw ? "Updating…" : "Update password"}</button>
          </form>
        </Section>
      </div>
    </>
  );
}
