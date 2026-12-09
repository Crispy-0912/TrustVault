import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AppLayout } from "./layouts/AppLayout";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { MyDocumentsPage } from "./pages/MyDocumentsPage";
import { SharedWithMePage } from "./pages/SharedWithMePage";
import { UploadDocumentPage } from "./pages/UploadDocumentPage";
import { ShareDocumentPage } from "./pages/ShareDocumentPage";
import { DocumentPreviewPage } from "./pages/DocumentPreviewPage";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { NotFoundPage, UnauthorizedPage } from "./pages/StatusPages";

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/unauthorized" element={<UnauthorizedPage />} />

          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/documents" element={<MyDocumentsPage />} />
            <Route path="/shared" element={<SharedWithMePage />} />
            <Route path="/upload" element={<UploadDocumentPage />} />
            <Route path="/share" element={<ShareDocumentPage />} />
            <Route path="/documents/:documentId/share" element={<ShareDocumentPage />} />
            <Route path="/documents/:documentId/preview" element={<DocumentPreviewPage />} />
            <Route path="/audit" element={<AuditLogsPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route
              path="/admin"
              element={
                <ProtectedRoute requireAdmin>
                  <AdminDashboardPage />
                </ProtectedRoute>
              }
            />
          </Route>

          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
