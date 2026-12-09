import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Search, Share2, ShieldOff, UserCheck } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { formatDateTime } from "../services/format";
import { ConfirmModal } from "../components/ConfirmModal";

export function ShareDocumentPage() {
  const { documentId } = useParams();
  const navigate = useNavigate();

  const [myDocs, setMyDocs] = useState([]);
  const [selectedDocId, setSelectedDocId] = useState(documentId || "");
  const [shares, setShares] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [recipientEmail, setRecipientEmail] = useState("");
  const [permission, setPermission] = useState("view");

  const [loadingDocs, setLoadingDocs] = useState(true);
  const [loadingShares, setLoadingShares] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [revokeTarget, setRevokeTarget] = useState(null);
  const [revoking, setRevoking] = useState(false);

  useEffect(() => {
    api
      .get("/documents/mine")
      .then(({ data }) => {
        setMyDocs(data);
        if (!documentId && data.length > 0) {
          setSelectedDocId(data[0].id);
        }
      })
      .catch((err) => setError(extractErrorMessage(err, "Failed to load your documents.")))
      .finally(() => setLoadingDocs(false));
  }, [documentId]);

  useEffect(() => {
    if (documentId) {
      setSelectedDocId(documentId);
    }
  }, [documentId]);

  const loadShares = useCallback(async (docId) => {
    if (!docId) {
      setShares([]);
      return;
    }
    setLoadingShares(true);
    setError("");
    try {
      const { data } = await api.get(`/documents/${docId}/shares`);
      setShares(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load document recipients."));
      setShares([]);
    } finally {
      setLoadingShares(false);
    }
  }, []);

  useEffect(() => {
    loadShares(selectedDocId);
  }, [selectedDocId, loadShares]);

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (trimmed.length < 3) {
      setSearchResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get("/users/search", { params: { email: trimmed } });
        setSearchResults(data);
      } catch {
        setSearchResults([]);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const handleGrantShare = async (e) => {
    e.preventDefault();
    if (!selectedDocId) {
      setError("Please select a document first.");
      return;
    }
    setSubmitting(true);
    setError("");
    setSuccess("");
    try {
      await api.post(`/documents/${selectedDocId}/shares`, {
        recipient_email: recipientEmail.trim(),
        permission,
      });
      setSuccess(`Granted ${permission.toUpperCase()} access to ${recipientEmail.trim()}.`);
      setRecipientEmail("");
      setSearchQuery("");
      setSearchResults([]);
      await loadShares(selectedDocId);
    } catch (err) {
      setError(extractErrorMessage(err, "Could not share document."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleChangePermission = async (share, newPermission) => {
    setError("");
    setSuccess("");
    try {
      await api.patch(`/documents/${selectedDocId}/shares/${share.id}`, {
        permission: newPermission,
      });
      setSuccess(`Updated ${share.recipient_email} to ${newPermission.toUpperCase()}.`);
      await loadShares(selectedDocId);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update permission."));
    }
  };

  const handleRevokeConfirm = async () => {
    if (!revokeTarget) return;
    setRevoking(true);
    setError("");
    setSuccess("");
    try {
      await api.post(`/documents/${selectedDocId}/shares/${revokeTarget.id}/revoke`);
      setSuccess(`Immediately revoked access for ${revokeTarget.recipient_email}.`);
      setRevokeTarget(null);
      await loadShares(selectedDocId);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to revoke access."));
    } finally {
      setRevoking(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Share &amp; Access Control</h1>
        <p className="mt-1 text-sm text-slate-600">
          Grant VIEW or DOWNLOAD access to registered users, update permissions, or revoke access immediately.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}
      {success && (
        <div className="rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-800">
          {success}
        </div>
      )}

      {!loadingDocs && myDocs.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm text-slate-600">
            You do not own any documents yet. Upload a document before sharing.
          </p>
          <button
            type="button"
            onClick={() => navigate("/upload")}
            className="mt-4 rounded-xl bg-navy-900 px-4 py-2 text-sm font-semibold text-white"
          >
            Upload Document
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          {/* Grant Access Form */}
          <form
            onSubmit={handleGrantShare}
            className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-4 h-fit"
          >
            <div className="flex items-center gap-2 text-navy-900">
              <Share2 className="h-5 w-5 text-blue-600" />
              <h2 className="text-base font-bold">Grant Access</h2>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">Document</label>
              <select
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm focus:border-blue-600 focus:outline-none"
              >
                {myDocs.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.original_filename}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">
                Search Registered User by Email
              </label>
              <div className="relative mt-1.5">
                <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setRecipientEmail(e.target.value);
                  }}
                  placeholder="Type at least 3 characters..."
                  className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2.5 text-sm focus:border-blue-600 focus:outline-none"
                />
              </div>
              {searchResults.length > 0 && (
                <div className="mt-1.5 rounded-xl border border-slate-200 bg-slate-50 divide-y divide-slate-200 max-h-40 overflow-y-auto">
                  {searchResults.map((u) => (
                    <button
                      key={u.id}
                      type="button"
                      onClick={() => {
                        setRecipientEmail(u.email);
                        setSearchQuery(u.email);
                        setSearchResults([]);
                      }}
                      className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-blue-50"
                    >
                      <span className="font-semibold text-navy-900">{u.email}</span>
                      <span className="text-slate-500">{u.name}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">Recipient Email</label>
              <input
                type="email"
                required
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
                placeholder="bob@company.com"
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-blue-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">Permission Level</label>
              <div className="mt-2 grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => setPermission("view")}
                  className={`rounded-xl border px-3 py-2.5 text-left text-xs transition ${
                    permission === "view"
                      ? "border-blue-600 bg-blue-50 text-navy-900 font-semibold"
                      : "border-slate-200 text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <div className="font-bold">VIEW ONLY</div>
                  <div className="mt-0.5 text-[11px] opacity-80">Preview allowed; download blocked</div>
                </button>
                <button
                  type="button"
                  onClick={() => setPermission("download")}
                  className={`rounded-xl border px-3 py-2.5 text-left text-xs transition ${
                    permission === "download"
                      ? "border-blue-600 bg-blue-50 text-navy-900 font-semibold"
                      : "border-slate-200 text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <div className="font-bold">DOWNLOAD</div>
                  <div className="mt-0.5 text-[11px] opacity-80">Preview &amp; file download allowed</div>
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting || !selectedDocId}
              className="w-full rounded-xl bg-navy-900 py-2.5 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-50"
            >
              {submitting ? "Granting Access..." : "Grant Access"}
            </button>
          </form>

          {/* Recipients Table */}
          <div className="lg:col-span-3 rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div className="flex items-center gap-2">
                <UserCheck className="h-5 w-5 text-teal-600" />
                <h2 className="text-base font-bold text-navy-900">Recipients &amp; History</h2>
              </div>
            </div>

            {loadingShares ? (
              <div className="p-8 text-center text-sm text-slate-500">Loading recipients...</div>
            ) : !shares.length ? (
              <div className="p-10 text-center text-sm text-slate-500">
                No recipients yet. This document is strictly private.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {shares.map((share) => (
                  <div
                    key={share.id}
                    className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 px-6 py-4"
                  >
                    <div>
                      <p className="text-sm font-semibold text-navy-900">
                        {share.recipient_name}{" "}
                        <span className="font-normal text-slate-500">({share.recipient_email})</span>
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        Shared {formatDateTime(share.created_at)}
                        {share.revoked_at ? ` • Revoked ${formatDateTime(share.revoked_at)}` : ""}
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      {share.is_active ? (
                        <>
                          <select
                            value={share.permission}
                            onChange={(e) => handleChangePermission(share, e.target.value)}
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-navy-900"
                          >
                            <option value="view">VIEW</option>
                            <option value="download">DOWNLOAD</option>
                          </select>
                          <button
                            type="button"
                            onClick={() => setRevokeTarget(share)}
                            className="inline-flex items-center gap-1 rounded-lg bg-rose-50 border border-rose-200 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                          >
                            <ShieldOff className="h-3.5 w-3.5" />
                            Revoke
                          </button>
                        </>
                      ) : (
                        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-500">
                          REVOKED
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(revokeTarget)}
        title="Revoke recipient access immediately?"
        message={`${revokeTarget?.recipient_email} will immediately lose all preview and download access, and old API links will fail with HTTP 403.`}
        confirmLabel="Revoke Access"
        loading={revoking}
        onConfirm={handleRevokeConfirm}
        onCancel={() => setRevokeTarget(null)}
      />
    </div>
  );
}
