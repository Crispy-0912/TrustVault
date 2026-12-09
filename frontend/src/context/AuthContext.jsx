import { createContext, useCallback, useContext, useEffect, useState } from "react";
import api, { setCsrfToken } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [expiresAt, setExpiresAt] = useState(null);
  const [loading, setLoading] = useState(true);

  const applyAuthData = useCallback((data) => {
    setUser(data.user);
    setExpiresAt(data.expires_at);
    setCsrfToken(data.csrf_token);
  }, []);

  const clearAuth = useCallback(() => {
    setUser(null);
    setExpiresAt(null);
    setCsrfToken("");
  }, []);

  const refreshSession = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      applyAuthData(data);
    } catch {
      clearAuth();
    } finally {
      setLoading(false);
    }
  }, [applyAuthData, clearAuth]);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const register = async (name, email, password) => {
    const { data } = await api.post("/auth/register", { name, email, password });
    applyAuthData(data);
    return data.user;
  };

  const login = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    applyAuthData(data);
    return data.user;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clearAuth();
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        expiresAt,
        loading,
        register,
        login,
        logout,
        refreshSession,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
