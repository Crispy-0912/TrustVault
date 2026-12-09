import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Download, FileText, Lock, ShieldAlert } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { triggerAuthenticatedDownload } from "../services/downloadHelper";
import { formatBytes, formatDateTime } from "../services/format";

export function DocumentPreviewPage() {
  const { documentId } = useParams();
  const [doc, setDoc] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [textPreview, setTextPreview] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl = "";

    async function load() {
      setLoading(true);
      setError("");
      setForbidden(false);
      setTextPreview("");
      setPreviewUrl("");

      try {
        const metaRes = await api.get(`/documents/${documentId}`);
        if (!active) return;
        setDoc(metaRes.data);

        const previewRes = await api.get(`/documents/${documentId}/preview`, {
          responseType: "blob",
        });
        if (!active) return;

        const mime = metaRes.data.mime_type;
        if (mime === "text/plain") {
          const text = await previewRes.data.text();
          if (active) setTextPreview(text);
        } else if (mime === "application/pdf" || mime.startsWith("image/")) {
          objectUrl = window.URL.createObjectURL(
            new Blob([previewRes.data], { type: mime })
          );
          if (active) setPreviewUrl(objectUrl);
        }
      } catch (err) {
        if (!active) return;
        const statusCode = err?.response?.status;
        if (statusCode === 403 || statusCode === 404) {
          setForbidden(true);
        }
        setError(extractErrorMessage(err, "Unable to load document preview."));
      } finally {
        if (active) setLoading(false);
      }
    }

    load();
    return () => {
      active = false;
      if (objectUrl) window.URL.revokeObjectURL(objectUrl);
    };
  }, [documentId]);

  const handleDownload = async () => {
    if (!doc) return;
    setError("");
    try {
      await triggerAuthenticatedDownload(doc.id, doc.original_filename);
    } catch (err) {
      setError(extractErrorMessage(err, "Download failed."));
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-500">
        Authorizing and streaming private preview...
      </div>
    );
  }

  if (forbidden || (!doc && error)) {
    return (
      <div className="max-w-lg mx-auto rounded-2xl border border-rose-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-600">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <h1 className="mt-4 text-xl font-bold text-navy-900">Access Denied</h1>
        <p className="mt-2 text-sm text-slate-600">{error}</p>
        <Link
          to="/dashboard"
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2 text-sm font-semibold text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Dashboard
        </Link>
      </div>
    );
  }

  const canDownload = doc.is_owner || doc.permission === "download";

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="min-w-0">
          <Link
            to={doc.is_owner ? "/documents" : "/shared"}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:text-blue-700"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to documents
          </Link>
          <h1 className="mt-1 truncate text-xl font-bold text-navy-900">
            {doc.original_filename}
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Owner: {doc.owner_name} ({doc.owner_email}) • {formatBytes(doc.file_size)} • Updated{" "}
            {formatDateTime(doc.updated_at)}
          </p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <span
            className={`rounded-full border px-3 py-1 text-xs font-semibold uppercase ${
              canDownload
                ? "bg-blue-50 text-blue-700 border-blue-200"
                : "bg-amber-50 text-amber-800 border-amber-200"
            }`}
          >
            {doc.is_owner ? "OWNER" : `${doc.permission} ACCESS`}
          </span>

          {canDownload ? (
            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800"
            >
              <Download className="h-4 w-4" />
              Download
            </button>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-100 px-3 py-2 text-xs font-medium text-slate-600">
              <Lock className="h-3.5 w-3.5" />
              View-Only
            </span>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-6 shadow-sm">
        {doc.mime_type === "text/plain" && (
          <pre className="max-h-[70vh] overflow-auto rounded-xl bg-slate-50 p-5 text-sm text-slate-800 whitespace-pre-wrap font-mono border border-slate-200">
            {textPreview}
          </pre>
        )}

        {doc.mime_type.startsWith("image/") && previewUrl && (
          <div className="flex justify-center bg-slate-50 rounded-xl p-4 border border-slate-200">
            <img
              src={previewUrl}
              alt={doc.original_filename}
              className="max-h-[70vh] rounded-lg object-contain"
            />
          </div>
        )}

        {doc.mime_type === "application/pdf" && previewUrl && (
          <iframe
            src={canDownload ? previewUrl : `${previewUrl}#toolbar=0&navpanes=0`}
            title={doc.original_filename}
            className="h-[75vh] w-full rounded-xl border border-slate-200"
          />
        )}

        {doc.mime_type ===
          "application/vnd.openxmlformats-officedocument.wordprocessingml.document" && (
          <div className="p-10 text-center">
            <FileText className="mx-auto h-10 w-10 text-blue-600" />
            <h3 className="mt-3 text-base font-semibold text-navy-900">
              DOCX Document Verified
            </h3>
            <p className="mt-1 text-sm text-slate-600">
              Your VIEW access was authorized and logged. Word (.docx) files cannot render natively inside browser iframes.
              {canDownload
                ? " Use the Download button above to open it locally."
                : " Download is disabled for your VIEW-only permission."}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
