import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { apiFetch, fmtCurrency, fmtDate } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader, StatCard } from '../components/ui';

export function CRMManagementPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState('');
  const [banner, setBanner] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const status = useQuery({ queryKey: ['crm-status'], queryFn: () => apiFetch('/crm/status') });
  const history = useQuery({
    queryKey: ['crm-history', statusFilter],
    queryFn: () => apiFetch(`/crm/history${statusFilter ? `?status=${statusFilter}` : ''}`),
  });
  const deals = useQuery({ queryKey: ['crm-deals'], queryFn: () => apiFetch('/crm/deals') });
  const qualified = useQuery({ queryKey: ['qualified-for-crm'], queryFn: () => apiFetch('/prospects?priority=high&page_size=10') });

  const syncMut = useMutation({
    mutationFn: (ids: string[]) => apiFetch('/crm/sync', { method: 'POST', body: JSON.stringify({ prospect_ids: ids, create_deal: true }) }),
    onSuccess: (res) => {
      setErr(null);
      setBanner(`Processed ${res.synced_count} CRM sync record(s).`);
      qc.invalidateQueries({ queryKey: ['crm-status'] });
      qc.invalidateQueries({ queryKey: ['crm-history'] });
      qc.invalidateQueries({ queryKey: ['crm-deals'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  if (status.isLoading) return <LoadingState label="Loading CRM status..." />;
  const st = status.data;
  const highIds = (qualified.data?.items || []).slice(0, 5).map((p: any) => p.id);

  return (
    <div>
      <PageHeader
        title="CRM Management (HubSpot)"
        subtitle="Contact/company deduplication, lifecycle sync, deal creation, and error logs"
        actions={
          <Button onClick={() => highIds.length && syncMut.mutate(highIds)} disabled={!highIds.length || syncMut.isPending}>
            <RefreshCw className="w-4 h-4" />Sync Top 5 Qualified Leads
          </Button>
        }
      />

      <ErrorBanner message={err} />
      {banner && <div className="mb-4 px-4 py-2.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs">{banner}</div>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="HubSpot Mode" value={st.mode === 'live' ? 'Live Connected' : 'Simulated (Demo)'} sub={`Provider: ${st.provider}`} />
        <StatCard label="Successful Syncs" value={st.successful_records} sub={st.last_success_at ? `Last: ${fmtDate(st.last_success_at)}` : 'No syncs yet'} />
        <StatCard label="Failed Syncs" value={st.failed_records} sub="Review in history below" />
        <StatCard label="Sync Mode" value={st.auto_sync ? 'Automatic' : 'Manual Approval'} sub="Configurable in Settings" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Synchronization History"
            action={
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-2.5 py-1 text-xs border border-slate-300 rounded">
                <option value="">All</option>
                <option value="success">Success</option>
                <option value="failed">Failed</option>
              </select>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="p-3">Prospect / Company</th>
                  <th className="p-3">Object</th>
                  <th className="p-3">Operation</th>
                  <th className="p-3">Provider</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">External ID / Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(history.data?.items || []).map((r: any) => (
                  <tr key={r.id}>
                    <td className="p-3">
                      <div className="font-medium text-slate-900">{r.prospect_name || '—'}</div>
                      <div className="text-slate-400">{r.company_name || ''}</div>
                    </td>
                    <td className="p-3">{r.object_type}</td>
                    <td className="p-3">{r.operation}</td>
                    <td className="p-3 text-slate-500">{r.provider}</td>
                    <td className="p-3"><Badge variant={r.status === 'success' ? 'emerald' : 'rose'}>{r.status}</Badge></td>
                    <td className="p-3 text-slate-600">{r.error_message || r.external_id || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader title="CRM Deals" />
          <div className="divide-y divide-slate-100 text-xs">
            {(deals.data?.items || []).map((d: any) => (
              <div key={d.id} className="p-3.5">
                <div className="font-medium text-slate-900">{d.name}</div>
                <div className="flex justify-between mt-1 text-slate-500">
                  <span>{d.stage} · {d.provider}</span>
                  <strong className="text-slate-900">{fmtCurrency(d.amount)}</strong>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
