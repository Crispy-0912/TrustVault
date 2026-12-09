import { useCallback, useEffect, useState } from "react";
import { ShieldAlert, Trash2, UserCheck, UserX } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { formatBytes, formatDateTime } from "../services/format";
import { useAuth } from "../context/AuthContext";
import { ConfirmModal } from "../components/ConfirmModal";

export function AdminDashboardPage() {
  const { user: currentUser } = useAuth();
  const [stats, setStats] = useState(null);
  const [users, setUsers] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadAdminData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [statsRes, usersRes, docsRes] = await Promise.all([
        api.get("/admin/stats"),
        api.get("/admin/users"),
        api.get("/admin/documents"),
      ]);
      setStats(statsRes.data);
      setUsers(usersRes.data);
      setDocuments(docsRes.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load admin console."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAdminData();
  }, [loadAdminData]);

  const toggleUserStatus = async (targetUser) => {
    setError("");
    try {
      await api.patch(`/admin/users/${targetUser.id}/status`, {
        is_active: !targetUser.is_active,
      });
      await loadAdminData();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update user status."));
    }
  };

  const handleDeleteDocument = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setError("");
    try {
      await api.delete(`/documents/${deleteTarget.id}`);
      setDeleteTarget(null);
      await loadAdminData();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to delete document."));
    } finally {
      setDeleting(false);
    }
  };

  if (loading) {
    return <div className="p-8 text-center text-sm text-slate-500">Loading admin console...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-900 text-teal-400">
          <ShieldAlert className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Administrator Governance Console</h1>
          <p className="text-sm text-slate-600">
            Manage account status, inspect document metadata, and monitor audit chain integrity. Every action is logged.
          </p>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {stats && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase text-slate-500">Users</p>
            <p className="mt-2 text-2xl font-bold text-navy-900">
              {stats.active_users} / {stats.total_users}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase text-slate-500">Active Docs</p>
            <p className="mt-2 text-2xl font-bold text-navy-900">{stats.total_documents}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase text-slate-500">Active Shares</p>
            <p className="mt-2 text-2xl font-bold text-navy-900">{stats.active_shares}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase text-slate-500">Audit Events</p>
            <p className="mt-2 text-2xl font-bold text-navy-900">{stats.total_audit_logs}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase text-slate-500">Audit Chain</p>
            <p
              className={`mt-2 text-lg font-bold ${
                stats.chain_valid ? "text-teal-600" : "text-rose-600"
              }`}
            >
              {stats.chain_valid ? "VERIFIED" : "BROKEN"}
            </p>
          </div>
        </div>
      )}

      {/* Users Management */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-bold text-navy-900">Registered Users</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-6 py-3">Name</th>
                <th className="px-6 py-3">Email</th>
                <th className="px-6 py-3">Role</th>
                <th className="px-6 py-3">Status</th>
                <th className="px-6 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-6 py-3.5 font-medium text-navy-900">{u.name}</td>
                  <td className="px-6 py-3.5 text-slate-600">{u.email}</td>
                  <td className="px-6 py-3.5 uppercase text-xs font-semibold text-slate-700">
                    {u.role}
                  </td>
                  <td className="px-6 py-3.5">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        u.is_active
                          ? "bg-teal-50 text-teal-700"
                          : "bg-rose-50 text-rose-700"
                      }`}
                    >
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td className="px-6 py-3.5 text-right">
                    {u.id !== currentUser?.id && (
                      <button
                        type="button"
                        onClick={() => toggleUserStatus(u)}
                        className={`inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-xs font-semibold ${
                          u.is_active
                            ? "border-rose-200 text-rose-700 hover:bg-rose-50"
                            : "border-teal-200 text-teal-700 hover:bg-teal-50"
                        }`}
                      >
                        {u.is_active ? (
                          <>
                            <UserX className="h-3.5 w-3.5" /> Disable
                          </>
                        ) : (
                          <>
                            <UserCheck className="h-3.5 w-3.5" /> Enable
                          </>
                        )}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Document Governance Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-bold text-navy-900">Document Metadata Registry</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-6 py-3">Filename</th>
                <th className="px-6 py-3">Owner</th>
                <th className="px-6 py-3">Size</th>
                <th className="px-6 py-3">Active Shares</th>
                <th className="px-6 py-3">State</th>
                <th className="px-6 py-3">Created</th>
                <th className="px-6 py-3 text-right">Moderation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {documents.map((doc) => (
                <tr key={doc.id}>
                  <td className="px-6 py-3.5 font-medium text-navy-900">
                    {doc.original_filename}
                  </td>
                  <td className="px-6 py-3.5 text-slate-600">{doc.owner_email}</td>
                  <td className="px-6 py-3.5 text-slate-600">{formatBytes(doc.file_size)}</td>
                  <td className="px-6 py-3.5 text-slate-700">{doc.active_shares_count}</td>
                  <td className="px-6 py-3.5">
                    {doc.is_deleted ? (
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-500">
                        Deleted
                      </span>
                    ) : (
                      <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-semibold text-teal-700">
                        Active
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-3.5 text-slate-600 whitespace-nowrap">
                    {formatDateTime(doc.created_at)}
                  </td>
                  <td className="px-6 py-3.5 text-right">
                    {!doc.is_deleted && (
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(doc)}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Remove
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Admin: Remove document?"
        message={`Remove "${deleteTarget?.original_filename}" owned by ${deleteTarget?.owner_email}? This immediately revokes all access and records a DELETE audit entry.`}
        confirmLabel="Remove Document"
        loading={deleting}
        onConfirm={handleDeleteDocument}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
