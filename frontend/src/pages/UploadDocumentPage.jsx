import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, FileUp, Shield } from "lucide-react";
import api, { extractErrorMessage } from "../services/api";
import { formatBytes } from "../services/format";

const MAX_MB = 10;

export function UploadDocumentPage() {
  const navigate = useNavigate();
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [uploadedDoc, setUploadedDoc] = useState(null);

  const handleFileChange = (e) => {
    setError("");
    setUploadedDoc(null);
    const file = e.target.files?.[0];
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`File exceeds the ${MAX_MB} MB limit.`);
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setError("Please select a document to upload.");
      return;
    }

    setUploading(true);
    setError("");
    const formData = new FormData();
    formData.append("file", selectedFile);

    try {
      const { data } = await api.post("/documents/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setUploadedDoc(data);
      setSelectedFile(null);
    } catch (err) {
      setError(extractErrorMessage(err, "Upload failed."));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Upload Private Document</h1>
        <p className="mt-1 text-sm text-slate-600">
          Files are inspected by magic bytes on the backend, assigned randomized storage keys, and kept private by default.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 sm:p-8 shadow-sm">
        {error && (
          <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {uploadedDoc && (
          <div className="mb-5 rounded-xl border border-teal-200 bg-teal-50 p-4 text-sm text-teal-900">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-5 w-5 text-teal-600" />
              Uploaded securely: {uploadedDoc.original_filename}
            </div>
            <p className="mt-1 text-xs text-teal-800">
              Verified type: {uploadedDoc.mime_type} • Size: {formatBytes(uploadedDoc.file_size)}
            </p>
            <div className="mt-3 flex gap-3">
              <button
                type="button"
                onClick={() => navigate(`/documents/${uploadedDoc.id}/share`)}
                className="rounded-lg bg-navy-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-navy-800"
              >
                Share Document
              </button>
              <button
                type="button"
                onClick={() => navigate("/documents")}
                className="rounded-lg border border-teal-300 bg-white px-3 py-1.5 text-xs font-semibold text-teal-900 hover:bg-teal-100"
              >
                View My Documents
              </button>
            </div>
          </div>
        )}

        <form onSubmit={handleUpload} className="space-y-5">
          <label className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center cursor-pointer hover:border-blue-500 hover:bg-blue-50/30 transition">
            <FileUp className="h-10 w-10 text-blue-600" />
            <span className="mt-3 text-sm font-semibold text-navy-900">
              {selectedFile ? selectedFile.name : "Choose a file to upload"}
            </span>
            <span className="mt-1 text-xs text-slate-500">
              {selectedFile
                ? `${formatBytes(selectedFile.size)} selected`
                : `PDF, DOCX, TXT, PNG, JPEG, GIF, WEBP up to ${MAX_MB} MB`}
            </span>
            <input
              type="file"
              onChange={handleFileChange}
              accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.gif,.webp"
              className="hidden"
            />
          </label>

          <div className="flex items-start gap-2.5 rounded-xl bg-slate-50 p-3.5 text-xs text-slate-600 border border-slate-200">
            <Shield className="h-4 w-4 text-teal-600 shrink-0 mt-0.5" />
            <span>
              Security check: Renaming an executable or HTML file to <code>.pdf</code> will be rejected by backend content verification.
            </span>
          </div>

          <button
            type="submit"
            disabled={uploading || !selectedFile}
            className="w-full rounded-xl bg-navy-900 py-3 text-sm font-semibold text-white hover:bg-navy-800 transition disabled:opacity-50"
          >
            {uploading ? "Validating & Encrypting Upload..." : "Upload Privately"}
          </button>
        </form>
      </div>
    </div>
  );
}
