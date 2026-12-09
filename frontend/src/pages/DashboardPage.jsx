import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, Share2, ShieldCheck, Upload, Users } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { actionBadgeClasses, formatDateTime } from "../services/format";
import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get("/dashboard/summary")
      .then(({ data }) => {
        if (active) setSummary(data);
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, "Failed to load dashboard."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-24 rounded-2xl bg-slate-200/70 animate-pulse" />
        <div className="grid gap-5 sm:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-32 rounded-2xl bg-slate-200/70 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-2xl bg-navy-900 p-6 text-white shadow-sm">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-400">
            Security Overview
          </p>
          <h1 className="mt-1 text-2xl font-bold">Welcome back, {user?.name}</h1>
          <p className="mt-1 text-sm text-slate-300">
            All files are private by default and streamed through authenticated access checks.
          </p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-xl bg-teal-500 px-4 py-2.5 text-sm font-semibold text-navy-950 hover:bg-teal-400 transition"
        >
          <Upload className="h-4 w-4" />
          Upload Document
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="grid gap-5 sm:grid-cols-3">
        <Link
          to="/documents"
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm hover:border-blue-300 transition"
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Total Documents Owned</span>
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
              <FileText className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-4 text-3xl font-bold text-navy-900">
            {summary?.owned_documents_count ?? 0}
          </p>
        </Link>

        <Link
          to="/share"
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm hover:border-teal-300 transition"
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Shared With Others</span>
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
              <Share2 className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-4 text-3xl font-bold text-navy-900">
            {summary?.shared_by_me_count ?? 0}
          </p>
        </Link>

        <Link
          to="/shared"
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm hover:border-indigo-300 transition"
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Shared With Me</span>
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <Users className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-4 text-3xl font-bold text-navy-900">
            {summary?.shared_with_me_count ?? 0}
          </p>
        </Link>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-teal-600" />
            <h2 className="text-base font-bold text-navy-900">Recent Security Activity</h2>
          </div>
          <Link to="/audit" className="text-sm font-semibold text-blue-600 hover:text-blue-700">
            View Audit Logs
          </Link>
        </div>

        {!summary?.recent_activities?.length ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No security activity recorded yet. Upload a document to get started.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {summary.recent_activities.map((item) => (
              <div
                key={item.id}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-6 py-3.5 text-sm"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span
                    className={`shrink-0 rounded-lg border px-2.5 py-0.5 text-xs font-semibold ${actionBadgeClasses(
                      item.action
                    )}`}
                  >
                    {item.action}
                  </span>
                  <span className="truncate font-medium text-slate-800">
                    {item.document_filename || "Account Security Event"}
                  </span>
                  {item.actor_email && (
                    <span className="hidden md:inline truncate text-xs text-slate-500">
                      by {item.actor_email}
                    </span>
                  )}
                </div>
                <span className="text-xs text-slate-500 shrink-0">
                  {formatDateTime(item.timestamp)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
