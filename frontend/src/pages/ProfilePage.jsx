import { useNavigate } from "react-router-dom";
import { LogOut, ShieldCheck, User } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { formatDateTime } from "../services/format";

export function ProfilePage() {
  const { user, expiresAt, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Account &amp; Session Profile</h1>
        <p className="mt-1 text-sm text-slate-600">
          Your session is stored as a SHA-256 token hash in PostgreSQL and transmitted via an HTTP-only cookie.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
        <div className="flex items-center gap-4 border-b border-slate-100 pb-5">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-navy-900 text-teal-400">
            <User className="h-7 w-7" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-navy-900">{user?.name}</h2>
            <p className="text-sm text-slate-600">{user?.email}</p>
          </div>
        </div>

        <dl className="grid gap-4 sm:grid-cols-2 text-sm">
          <div className="rounded-xl bg-slate-50 p-4 border border-slate-200">
            <dt className="text-xs font-semibold uppercase text-slate-500">Role</dt>
            <dd className="mt-1 font-bold text-navy-900 uppercase">{user?.role}</dd>
          </div>
          <div className="rounded-xl bg-slate-50 p-4 border border-slate-200">
            <dt className="text-xs font-semibold uppercase text-slate-500">Account Status</dt>
            <dd className="mt-1 font-semibold text-teal-700 flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4" />
              {user?.is_active ? "Active" : "Disabled"}
            </dd>
          </div>
          <div className="rounded-xl bg-slate-50 p-4 border border-slate-200">
            <dt className="text-xs font-semibold uppercase text-slate-500">Member Since</dt>
            <dd className="mt-1 font-medium text-slate-800">{formatDateTime(user?.created_at)}</dd>
          </div>
          <div className="rounded-xl bg-slate-50 p-4 border border-slate-200">
            <dt className="text-xs font-semibold uppercase text-slate-500">Current Session Expires</dt>
            <dd className="mt-1 font-medium text-slate-800">{formatDateTime(expiresAt)}</dd>
          </div>
        </dl>

        <div className="pt-2">
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-700 transition"
          >
            <LogOut className="h-4 w-4" />
            Invalidate Session &amp; Sign Out
          </button>
        </div>
      </div>
    </div>
  );
}
