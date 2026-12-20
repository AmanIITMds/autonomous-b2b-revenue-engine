import { useQueryClient } from '@tanstack/react-query';
import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiFetch, getToken, setToken } from './api';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

export interface AuthOrg {
  id: string;
  name: string;
  slug: string;
  website?: string;
  industry?: string;
  product_name?: string;
  product_description?: string;
  value_proposition?: string;
  is_demo: boolean;
  settings: Record<string, any>;
}

interface AuthState {
  user: AuthUser | null;
  org: AuthOrg | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: { email: string; password: string; full_name: string; organization_name: string }) => Promise<void>;
  demoLogin: () => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [org, setOrg] = useState<AuthOrg | null>(null);
  const [loading, setLoading] = useState(true);

  const cache = useQueryClient();
  const refresh = async () => {
    const tok = getToken();
    if (!tok) {
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch<{ user: AuthUser; organization: AuthOrg }>('/auth/me');
      setUser(me.user);
      setOrg(me.organization);
    } catch {
      setToken(null);
      setUser(null);
      setOrg(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const applyAuth = (res: { access_token: string; user: AuthUser; organization: AuthOrg }) => {
    cache.clear();
    setToken(res.access_token);
    setUser(res.user);
    setOrg(res.organization);
  };

  const login = async (email: string, password: string) => {
    const res = await apiFetch<any>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) });
    applyAuth(res);
  };

  const register = async (payload: { email: string; password: string; full_name: string; organization_name: string }) => {
    const res = await apiFetch<any>('/auth/register', { method: 'POST', body: JSON.stringify(payload) });
    applyAuth(res);
  };

  const demoLogin = async () => {
    const res = await apiFetch<any>('/auth/demo-login', { method: 'POST' });
    applyAuth(res);
  };

  const logout = () => {
    cache.clear();
    setToken(null);
    setUser(null);
    setOrg(null);
  };

  useEffect(() => {
    window.addEventListener('session-expired', logout);
    return () => window.removeEventListener('session-expired', logout);
  }, [cache]);

  return (
    <AuthContext.Provider value={{ user, org, loading, login, register, demoLogin, logout, refresh }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
