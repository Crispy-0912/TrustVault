import api from "./api";

export async function triggerAuthenticatedDownload(docId, fallbackFilename) {
  const response = await api.get(`/documents/${docId}/download`, {
    responseType: "blob",
  });
  const blobUrl = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.setAttribute("download", fallbackFilename || "document");
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}
