import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { api } from "../api/client";
import type { AuthUserOut } from "../api/types";
import {
  clearAccessToken,
  setAccessToken,
  setSessionExpiredListener,
} from "../lib/authToken";

interface AuthContextValue {
  user: AuthUserOut | null;
  loading: boolean;
  sessionExpired: boolean;
  clearSessionExpired: () => void;
  login: (email: string, password: string) => Promise<AuthUserOut>;
  logout: () => Promise<void>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<AuthUserOut>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUserOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  useEffect(() => {
    setSessionExpiredListener(() => {
      setUser(null);
      setSessionExpired(true);
    });
    return () => setSessionExpiredListener(null);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await api.refresh();
        if (!active) return;
        setAccessToken(data.access_token);
        setUser(data.user);
      } catch {
        if (!active) return;
        clearAccessToken();
        setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<AuthUserOut> => {
    const res = await api.login(email, password);
    setAccessToken(res.access_token);
    setSessionExpired(false);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(async (): Promise<void> => {
    try {
      await api.logout();
    } catch {
      // Clear client state regardless
    } finally {
      clearAccessToken();
      setUser(null);
      setSessionExpired(false);
    }
  }, []);

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string): Promise<AuthUserOut> => {
      const res = await api.changePassword(currentPassword, newPassword);
      setAccessToken(res.access_token);
      setUser(res.user);
      return res.user;
    },
    []
  );

  const clearSessionExpired = useCallback(() => setSessionExpired(false), []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        sessionExpired,
        clearSessionExpired,
        login,
        logout,
        changePassword,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
