import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FlaskConical } from 'lucide-react';
import { apiFetch, fmtCurrency, fmtPct } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

export function CampaignAnalyticsPage() {
  const qc = useQueryClient();
  const campaigns = useQuery({ queryKey: ['analytics-campaigns'], queryFn: () => apiFetch('/analytics/campaigns') });
  const experiments = useQuery({ queryKey: ['experiments'], queryFn: () => apiFetch('/analytics/experiments') });
  const [name, setName] = useState('');
  const [hypothesis, setHypothesis] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const createExpMut = useMutation({
    mutationFn: () => apiFetch('/analytics/experiments', { method: 'POST', body: JSON.stringify({ name, hypothesis }) }),
    onSuccess: () => { setName(''); setHypothesis(''); setErr(null); qc.invalidateQueries({ queryKey: ['experiments'] }); },
    onError: (e: any) => setErr(e.message),
  });

  if (campaigns.isLoading) return <LoadingState label="Loading campaign analytics..." />;
  const campItems = campaigns.data?.items || [];
  const expItems = experiments.data?.items || [];

  return (
    <div>
      <PageHeader
        title="Campaign Analytics & A/B Experimentation"
        subtitle="Compare outbound performance and evaluate statistical significance"
      />

      <ErrorBanner message={err} />

      <Card className="mb-6">
        <CardHeader title="Campaign Comparison" subtitle="Reply rates, positive replies, meetings booked, and pipeline contribution" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="p-3">Campaign</th>
                <th className="p-3">Status</th>
                <th className="p-3">Sent</th>
                <th className="p-3">Reply Rate</th>
                <th className="p-3">Positive Rate</th>
                <th className="p-3">Meetings</th>
                <th className="p-3">Meeting Rate</th>
                <th className="p-3">Pipeline</th>
                <th className="p-3">Won Revenue</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {campItems.map((c: any) => (
                <tr key={c.campaign_id}>
                  <td className="p-3 font-medium text-slate-900">{c.name}</td>
                  <td className="p-3"><Badge variant={c.status === 'active' ? 'emerald' : 'slate'}>{c.status}</Badge></td>
                  <td className="p-3">{c.sent}</td>
                  <td className="p-3">{fmtPct(c.reply_rate)}</td>
                  <td className="p-3">{fmtPct(c.positive_reply_rate)}</td>
                  <td className="p-3">{c.meetings}</td>
                  <td className="p-3">{fmtPct(c.meeting_rate)}</td>
                  <td className="p-3">{fmtCurrency(c.pipeline_value)}</td>
                  <td className="p-3 font-semibold text-emerald-700">{fmtCurrency(c.won_revenue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader title="A/B Experiments" subtitle="Two-proportion z-test with explicit assumption checks" />
          <div className="divide-y divide-slate-100 text-xs">
            {expItems.map((e: any) => {
              const r = e.latest_result;
              return (
                <div key={e.id} className="p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-sm text-slate-900">{e.name}</span>
                    <Badge variant={r?.is_significant ? 'emerald' : 'amber'}>
                      {r?.is_significant ? 'Statistically Significant' : 'Inconclusive / Collecting'}
                    </Badge>
                  </div>
                  <p className="text-slate-600">Hypothesis: {e.hypothesis}</p>
                  {r && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
                      <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                        <div className="text-slate-400">{e.control_label}</div>
                        <div className="font-semibold text-slate-900">{fmtPct(r.control_rate)} ({r.control_conversions}/{r.control_n})</div>
                      </div>
                      <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                        <div className="text-slate-400">{e.treatment_label}</div>
                        <div className="font-semibold text-slate-900">{fmtPct(r.treatment_rate)} ({r.treatment_conversions}/{r.treatment_n})</div>
                      </div>
                      <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                        <div className="text-slate-400">Absolute Lift</div>
                        <div className="font-semibold text-slate-900">{(r.absolute_lift * 100).toFixed(1)} pp</div>
                      </div>
                      <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                        <div className="text-slate-400">p-value</div>
                        <div className="font-semibold text-slate-900">{r.p_value ?? '—'}</div>
                      </div>
                    </div>
                  )}
                  {r?.notes && <div className="text-[11px] text-slate-500">{r.notes}</div>}
                </div>
              );
            })}
          </div>
        </Card>

        <Card>
          <CardHeader title="Create Experiment" />
          <form
            onSubmit={(e) => { e.preventDefault(); createExpMut.mutate(); }}
            className="p-4 space-y-3 text-xs"
          >
            <div>
              <label className="block font-medium text-slate-700 mb-1">Experiment Name</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Short CTA vs Calendar Link"
                     className="w-full px-3 py-2 border border-slate-300 rounded-md" />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Hypothesis</label>
              <textarea required rows={3} value={hypothesis} onChange={(e) => setHypothesis(e.target.value)}
                        placeholder="Using a soft question CTA increases reply rate..."
                        className="w-full px-3 py-2 border border-slate-300 rounded-md" />
            </div>
            <Button type="submit" disabled={createExpMut.isPending} className="w-full">
              <FlaskConical className="w-4 h-4" />Create Experiment
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
