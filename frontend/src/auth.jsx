import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, clearStoredToken, getStoredToken, setStoredToken } from './api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const expire = () => {
      clearStoredToken();
      setUser(null);
    };
    window.addEventListener('auth:expired', expire);

    (async () => {
      const token = getStoredToken();
      if (token) {
        try {
          const data = await api('/auth/me');
          if (!cancelled) setUser(data.user);
        } catch {
          if (!cancelled) {
            clearStoredToken();
            setUser(null);
          }
        }
      }
      if (!cancelled) setBooting(false);
    })();

    return () => {
      cancelled = true;
      window.removeEventListener('auth:expired', expire);
    };
  }, []);

  const login = useCallback(async (username, password) => {
    const data = await api('/auth/login', {
      method: 'POST',
      body: { username, password },
      auth: false,
    });
    setStoredToken(data.token);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api('/auth/logout', { method: 'POST' });
    } catch {
      // 即使网络失败也清理本地会话
    } finally {
      clearStoredToken();
      setUser(null);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const data = await api('/auth/me');
      setUser(data.user);
      return data.user;
    } catch {
      return null;
    }
  }, []);

  const value = useMemo(
    () => ({ user, booting, login, logout, refreshUser }),
    [user, booting, login, logout, refreshUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth 必须在 AuthProvider 内使用');
  return context;
}
