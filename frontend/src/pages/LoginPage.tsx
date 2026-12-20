import { apiFetch } from '../lib/api';
import React, { useEffect, useState } from 'react';
import { Building2, Sparkles } from 'lucide-react';
import { useAuth } from '../lib/auth';
import { Button, Card, ErrorBanner } from '../components/ui';

export function LoginPage() {
  const { login, register, demoLogin } = useAuth();
  const [sandbox, setSandbox] = useState(false);
  useEffect(() => {
    apiFetch('/access').then(data => setSandbox(data.sandbox === true))
      .catch(() => setErr('Cannot connect to the server. Refresh to retry.'));
  }, []);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [orgName, setOrgName] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      if (mode === 'login') await login(email, password);
      else await register({ email, password, full_name: fullName, organization_name: orgName });
    } catch (e: any) {
      setErr(e?.message || 'Authentication failed');
    } finally {
      setBusy(false);
    }
  };

  const onDemo = async () => {
    setErr(null);
    setBusy(true);
    try {
      await demoLogin();
    } catch (e: any) {
      setErr(e?.message || 'Demo login failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <div className="inline-flex items-center gap-2 text-white font-semibold text-xl">
            <Building2 className="w-6 h-6 text-indigo-400" />
            <span>Autonomous B2B Revenue Engine</span>
          </div>
          <p className="text-slate-400 text-xs mt-1.5">
            Research accounts, prioritize leads and review outreach.
          </p>
        </div>

        <Card className="p-6">
          {sandbox && <div className="mb-5 p-3.5 rounded-md bg-indigo-50 border border-indigo-200">
            <div className="text-xs font-semibold text-indigo-950 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
              Instant Demo Workspace (No API Keys Required)
            </div>
            <p className="text-xs text-indigo-800 mt-1">
              Explore 60 fictional HRTech target accounts, enrichment waterfalls, evidence-backed buying signals, lead scoring, and simulated HubSpot/Smartlead flows.
            </p>
            <Button onClick={onDemo} disabled={busy} className="w-full mt-3">
              Launch Demo Workspace
            </Button>
          </div>}

          <div className="flex border-b border-slate-200 mb-4 text-xs font-medium">
            <button
              type="button"
              onClick={() => setMode('login')}
              className={`pb-2 px-3 border-b-2 cursor-pointer ${mode === 'login' ? 'border-slate-900 text-slate-900' : 'border-transparent text-slate-500'}`}
            >
              Sign In
            </button>
            {sandbox && <button
              type="button"
              onClick={() => setMode('register')}
              className={`pb-2 px-3 border-b-2 cursor-pointer ${mode === 'register' ? 'border-slate-900 text-slate-900' : 'border-transparent text-slate-500'}`}
            >
              Create Organization
            </button>}
          </div>

          <ErrorBanner message={err} />

          <form onSubmit={onSubmit} className="space-y-3">
            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Full Name</label>
                  <input
                    required value={fullName} onChange={(e) => setFullName(e.target.value)}
                    placeholder="Alex Rivera"
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Organization Name</label>
                  <input
                    required value={orgName} onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Acme HRTech"
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
                  />
                </div>
              </>
            )}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
              <input
                type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                placeholder="demo@revenueengine.example"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
              <input
                type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
              />
            </div>
            <Button type="submit" variant="secondary" disabled={busy} className="w-full">
              {mode === 'login' ? 'Sign In' : 'Create Account'}
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
