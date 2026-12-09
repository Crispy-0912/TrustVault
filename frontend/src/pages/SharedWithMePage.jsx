import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Eye, Users } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { triggerAuthenticatedDownload } from "../services/downloadHelper";
import { formatBytes, formatDateTime } from "../services/format";

export function SharedWithMePage() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get("/documents/shared-with-me")
      .then(({ data }) => {
        if (active) setItems(data);
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err, "Failed to load shared documents."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleDownload = async (item) => {
    setError("");
    try {
      await triggerAuthenticatedDownload(item.id, item.original_filename);
    } catch (err) {
      setError(extractErrorMessage(err, "Download denied or failed."));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Shared With Me</h1>
        <p className="mt-1 text-sm text-slate-600">
          Documents other users have shared with you. Permissions are verified live by the backend on every request.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading shared documents...</div>
        ) : !items.length ? (
          <div className="p-12 text-center">
            <Users className="mx-auto h-10 w-10 text-slate-300" />
            <h3 className="mt-3 text-base font-semibold text-navy-900">
              No documents shared with you
            </h3>
            <p className="mt-1 text-sm text-slate-500">
              When another user shares a document with your email, it will appear here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3.5">Document Name</th>
                  <th className="px-6 py-3.5">Owner</th>
                  <th className="px-6 py-3.5">Size</th>
                  <th className="px-6 py-3.5">Permission</th>
                  <th className="px-6 py-3.5">Shared Date</th>
                  <th className="px-6 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70">
                    <td className="px-6 py-4 font-medium text-navy-900">
                      {item.original_filename}
                    </td>
                    <td className="px-6 py-4">
                      <p className="font-medium text-slate-800">{item.owner_name}</p>
                      <p className="text-xs text-slate-500">{item.owner_email}</p>
                    </td>
                    <td className="px-6 py-4 text-slate-600">{formatBytes(item.file_size)}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase ${
                          item.permission === "download"
                            ? "bg-blue-50 text-blue-700 border-blue-200"
                            : "bg-amber-50 text-amber-800 border-amber-200"
                        }`}
                      >
                        {item.permission}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-600 whitespace-nowrap">
                      {formatDateTime(item.shared_at)}
                    </td>
                    <td className="px-6 py-4 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          to={`/documents/${item.id}/preview`}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-navy-900 hover:bg-slate-100"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          Preview
                        </Link>
                        {item.permission === "download" && (
                          <button
                            type="button"
                            onClick={() => handleDownload(item)}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </button>
                        )}
                      </div>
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
