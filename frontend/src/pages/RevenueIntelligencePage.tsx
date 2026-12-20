import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Download } from 'lucide-react';
import { apiFetch, fmtCurrency, fmtPct, getToken } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader, StatCard } from '../components/ui';

export function RevenueIntelligencePage() {
  const overview = useQuery({ queryKey: ['overview-rev'], queryFn: () => apiFetch('/analytics/overview') });
  const funnel = useQuery({ queryKey: ['funnel-rev'], queryFn: () => apiFetch('/analytics/funnel') });
  const rev = useQuery({ queryKey: ['revenue'], queryFn: () => apiFetch('/analytics/revenue') });

  const [downloadError, setDownloadError] = React.useState<string | null>(null);
  const downloadFile = async (endpoint: string, filename: string) => {
    setDownloadError(null);
    try {
      const resp = await fetch(`/api/v1${endpoint}`, { headers: { Authorization: `Bearer ${getToken()}` } });
      if (!resp.ok) throw new Error();
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setDownloadError('Export failed. Check your connection and sign in again if needed.');
    }
  };

  if (overview.isLoading || rev.isLoading) return <LoadingState label="Loading revenue intelligence..." />;

  if (!overview.data || !rev.data || funnel.error) return <ErrorBanner message="Unable to load revenue data. Refresh to retry." />;
  const ov = overview.data;
  const r = rev.data;
  const stages = funnel.data?.stages || [];

  return (
    <div>
      <ErrorBanner message={downloadError} />
      <PageHeader
        title="Revenue Intelligence"
        subtitle={r.attribution_rule}
        actions={
          <>
            <Button variant="secondary" onClick={() => downloadFile('/analytics/export/csv', 'prospects_export.csv')}>
              <Download className="w-4 h-4" />Export CSV
            </Button>
            <Button onClick={() => downloadFile('/analytics/export/powerbi', 'revenue_engine_powerbi.xlsx')}>
              <Download className="w-4 h-4" />Power BI Workbook (.xlsx)
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="Open Pipeline" value={fmtCurrency(ov.pipeline_value)} sub={`${ov.opportunities_created} total opps`} />
        <StatCard label="Won Revenue" value={fmtCurrency(ov.won_revenue)} sub={`${ov.lost_opportunities} closed lost`} />
        <StatCard label="Cost / Enriched Lead" value={fmtCurrency(ov.cost_per_enriched_lead)} sub="Based on waterfall cost" />
        <StatCard label="Cost / Qualified Lead" value={fmtCurrency(ov.cost_per_qualified_lead)} sub="Enrichment + campaign spend" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <Card>
          <CardHeader title="Full-Funnel Conversion" subtitle="Step-by-step progression & conversion rates" />
          <div className="divide-y divide-slate-100 text-xs">
            {stages.map((s: any) => (
              <div key={s.stage} className="px-4 py-2.5 flex items-center justify-between">
                <span className="font-medium text-slate-900">{s.stage}</span>
                <div className="flex items-center gap-4 tabular-nums">
                  <span className="font-semibold text-slate-900">{s.count}</span>
                  <span className="text-slate-400 w-24 text-right">Step: {fmtPct(s.step_conversion_rate)}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Opportunity Pipeline by Stage" />
          <div className="p-4 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={r.stages || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="amount" fill="#059669" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Opportunities & Attribution" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="p-3">Opportunity</th>
                <th className="p-3">Stage</th>
                <th className="p-3">Amount</th>
                <th className="p-3">Attributed Source</th>
                <th className="p-3">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(r.opportunities || []).map((o: any) => (
                <tr key={o.id}>
                  <td className="p-3 font-medium text-slate-900">{o.name}</td>
                  <td className="p-3">
                    <Badge variant={o.stage === 'closed_won' ? 'emerald' : o.stage === 'closed_lost' ? 'rose' : 'indigo'}>
                      {o.stage}
                    </Badge>
                  </td>
                  <td className="p-3 font-semibold">{fmtCurrency(o.amount)}</td>
                  <td className="p-3 text-slate-600">{o.source || '—'}</td>
                  <td className="p-3 text-slate-400">{o.lost_reason || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
