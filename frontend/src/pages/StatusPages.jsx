import { Link } from "react-router-dom";
import { FileQuestion, ShieldAlert } from "lucide-react";

export function UnauthorizedPage() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-rose-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-600">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <h1 className="mt-4 text-2xl font-bold text-navy-900">403 — Unauthorized</h1>
        <p className="mt-2 text-sm text-slate-600">
          You do not have permission to view this resource. Access is enforced by server-side authorization.
        </p>
        <Link
          to="/dashboard"
          className="mt-6 inline-block rounded-xl bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-800"
        >
          Return to Dashboard
        </Link>
      </div>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-navy-900">
          <FileQuestion className="h-6 w-6" />
        </div>
        <h1 className="mt-4 text-2xl font-bold text-navy-900">404 — Page Not Found</h1>
        <p className="mt-2 text-sm text-slate-600">
          The page or document route you requested does not exist.
        </p>
        <Link
          to="/"
          className="mt-6 inline-block rounded-xl bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-800"
        >
          Go Home
        </Link>
      </div>
    </div>
  );
}
