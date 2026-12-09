import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Save } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Button, Card, CardHeader, ErrorBanner, PageHeader } from '../components/ui';

export function SettingsPage() {
  const { user, org, refresh } = useAuth();
  const [orgName, setOrgName] = useState(org?.name || '');
  const [productName, setProductName] = useState(org?.product_name || '');
  const [valueProp, setValueProp] = useState(org?.value_proposition || '');
  const [autoCrm, setAutoCrm] = useState(Boolean(org?.settings?.auto_crm_sync));
  const [dailyLimit, setDailyLimit] = useState(Number(org?.settings?.daily_send_limit || 50));
  const [saved, setSaved] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch('/settings', {
        method: 'PUT',
        body: JSON.stringify({
          name: orgName,
          product_name: productName,
          value_proposition: valueProp,
          settings: { auto_crm_sync: autoCrm, daily_send_limit: dailyLimit },
        }),
      }),
    onSuccess: async () => {
      setErr(null);
      setSaved(true);
      await refresh();
    },
    onError: (e: any) => setErr(e.message),
  });

  return (
    <div>
      <PageHeader title="Settings" subtitle="Organization, product positioning, CRM sync mode, and outbound safeguards" />
      <ErrorBanner message={err} />
      {saved && <div className="mb-4 px-4 py-2 rounded bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs">Settings saved.</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader title="Organization & Product Positioning" subtitle="Used by AI research & personalized outbound generation" />
          <form
            onSubmit={(e) => { e.preventDefault(); saveMut.mutate(); }}
            className="p-5 space-y-4 text-sm"
          >
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Organization Name</label>
              <input value={orgName} onChange={(e) => setOrgName(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Product Name</label>
              <input value={productName} onChange={(e) => setProductName(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Core Value Proposition</label>
              <textarea rows={3} value={valueProp} onChange={(e) => setValueProp(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
            </div>
            <div className="pt-2 border-t border-slate-100 space-y-3 text-xs">
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={autoCrm} onChange={(e) => setAutoCrm(e.target.checked)} />
                <span>Enable automatic HubSpot CRM sync for high-priority leads</span>
              </label>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Daily Outbound Send Limit</label>
                <input type="number" min={1} max={500} value={dailyLimit} onChange={(e) => setDailyLimit(Number(e.target.value))}
                       className="w-32 px-3 py-1.5 border border-slate-300 rounded-md" />
              </div>
            </div>
            <Button type="submit" disabled={saveMut.isPending}>
              <Save className="w-4 h-4" />Save Settings
            </Button>
          </form>
        </Card>

        <Card>
          <CardHeader title="User Profile & Security" />
          <div className="p-5 text-xs space-y-2.5 text-slate-600">
            <div><strong>Name:</strong> {user?.full_name}</div>
            <div><strong>Email:</strong> {user?.email}</div>
            <div><strong>Role:</strong> {user?.role}</div>
            <div><strong>Workspace Mode:</strong> {org?.is_demo ? 'Demo Mode (fictional .example data)' : 'Standard'}</div>
            <div className="pt-3 border-t border-slate-100 text-slate-500">
              API secrets are managed strictly via server-side environment variables (<code>.env</code>) and never transmitted to the browser.
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
