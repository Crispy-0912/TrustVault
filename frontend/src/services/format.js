export function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function actionBadgeClasses(action) {
  switch (action) {
    case "UPLOAD":
      return "bg-blue-50 text-blue-700 border-blue-200";
    case "SHARE":
      return "bg-teal-50 text-teal-700 border-teal-200";
    case "REVOKE":
      return "bg-amber-50 text-amber-800 border-amber-200";
    case "DELETE":
      return "bg-rose-50 text-rose-700 border-rose-200";
    case "VIEW":
      return "bg-slate-100 text-slate-700 border-slate-200";
    case "DOWNLOAD":
      return "bg-indigo-50 text-indigo-700 border-indigo-200";
    case "LOGIN_FAILED":
      return "bg-rose-100 text-rose-800 border-rose-300";
    case "ADMIN_ACTION":
      return "bg-purple-50 text-purple-700 border-purple-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}
