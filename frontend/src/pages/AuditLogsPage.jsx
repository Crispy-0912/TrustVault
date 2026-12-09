import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, History, RefreshCw, ShieldAlert } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { actionBadgeClasses, formatDateTime } from "../services/format";
import { useAuth } from "../context/AuthContext";

const ACTIONS = [
  "",
  "UPLOAD",
  "SHARE",
  "REVOKE",
  "VIEW",
  "DOWNLOAD",
  "DELETE",
  "REGISTER",
  "LOGIN",
  "LOGOUT",
  "ADMIN_ACTION",
];

export function AuditLogsPage() {
  const { user } = useAuth();
  const [logs, setLogs] = useState([]);
  const [verification, setVerification] = useState(null);
  const [actionFilter, setActionFilter] = useState("");
  const [scope, setScope] = useState(user?.role === "admin" ? "all" : "mine");
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [logsRes, verifyRes] = await Promise.all([
        api.get("/audit/logs", {
          params: {
            ...(actionFilter ? { action: actionFilter } : {}),
            scope,
            limit: 200,
          },
        }),
        api.get("/audit/verify"),
      ]);
      setLogs(logsRes.data);
      setVerification(verifyRes.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load audit logs."));
    } finally {
      setLoading(false);
    }
  }, [actionFilter, scope]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleVerifyNow = async () => {
    setVerifying(true);
    try {
      const { data } = await api.get("/audit/verify");
      setVerification(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Verification failed."));
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Tamper-Evident Audit Logs</h1>
          <p className="mt-1 text-sm text-slate-600">
            Append-only SHA-256 hash-chained records. Owners see all activity on their owned documents; admins see system-wide events.
          </p>
        </div>

        <button
          type="button"
          onClick={handleVerifyNow}
          disabled={verifying}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-navy-900 hover:bg-slate-50"
        >
          <RefreshCw className={`h-4 w-4 ${verifying ? "animate-spin" : ""}`} />
          Verify Hash Chain
        </button>
      </div>

      {verification && (
        <div
          className={`flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-2xl border p-4 ${
            verification.valid
              ? "border-teal-200 bg-teal-50 text-teal-900"
              : "border-rose-300 bg-rose-50 text-rose-900"
          }`}
        >
          <div className="flex items-center gap-3">
            {verification.valid ? (
              <CheckCircle2 className="h-5 w-5 text-teal-600 shrink-0" />
            ) : (
              <ShieldAlert className="h-5 w-5 text-rose-600 shrink-0" />
            )}
            <div className="text-sm">
              <p className="font-bold">
                {verification.valid
                  ? "Hash Chain Integrity Verified"
                  : `Tampering Detected at Entry #${verification.broken_entry_id}`}
              </p>
              <p className="text-xs opacity-85">
                Verified {verification.verified_entries} of {verification.total_entries} total append-only ledger entries.
              </p>
            </div>
          </div>
          <span className="rounded-lg bg-white/80 px-3 py-1 text-xs font-mono font-semibold">
            {verification.valid ? "SHA-256 CHAIN VALID" : verification.reason}
          </span>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-navy-900"
        >
          <option value="">All Actions</option>
          {ACTIONS.filter(Boolean).map((act) => (
            <option key={act} value={act}>
              {act}
            </option>
          ))}
        </select>

        {user?.role === "admin" && (
          <select
            value={scope}
            onChange={(e) => setScope(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-navy-900"
          >
            <option value="all">All System Events (Admin)</option>
            <option value="mine">My Owned Documents Only</option>
          </select>
        )}
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading audit trail...</div>
        ) : !logs.length ? (
          <div className="p-12 text-center">
            <History className="mx-auto h-10 w-10 text-slate-300" />
            <p className="mt-3 text-sm text-slate-500">No audit entries match the current filter.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">ID</th>
                  <th className="px-5 py-3.5">Actor</th>
                  <th className="px-5 py-3.5">Action</th>
                  <th className="px-5 py-3.5">Document</th>
                  <th className="px-5 py-3.5">Target Recipient</th>
                  <th className="px-5 py-3.5">Timestamp (UTC/Local)</th>
                  <th className="px-5 py-3.5">Entry Hash</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-500">#{log.id}</td>
                    <td className="px-5 py-3.5">
                      <p className="font-medium text-navy-900">{log.actor_name || "System / Unknown"}</p>
                      <p className="text-xs text-slate-500">{log.actor_email || "—"}</p>
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`inline-flex rounded-lg border px-2.5 py-0.5 text-xs font-semibold ${actionBadgeClasses(
                          log.action
                        )}`}
                      >
                        {log.action}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-slate-700">
                      {log.document_filename || "—"}
                    </td>
                    <td className="px-5 py-3.5 text-slate-600">
                      {log.target_user_email || "—"}
                    </td>
                    <td className="px-5 py-3.5 text-slate-600 whitespace-nowrap">
                      {formatDateTime(log.timestamp)}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-500">
                      <span title={log.entry_hash}>{log.entry_hash.slice(0, 14)}…</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
