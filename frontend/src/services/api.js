import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api";

let inMemoryCsrfToken = "";

export function setCsrfToken(token) {
  inMemoryCsrfToken = token || "";
}

export function getCsrfToken() {
  return inMemoryCsrfToken;
}

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const method = (config.method || "get").toUpperCase();
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && inMemoryCsrfToken) {
    config.headers["X-CSRF-Token"] = inMemoryCsrfToken;
  }
  return config;
});

export function extractErrorMessage(err, fallback = "An unexpected error occurred.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join(", ");
  }
  return err?.message || fallback;
}

export { API_BASE_URL };
export default api;
