import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Calendar, CheckCircle2, DollarSign, Mail, Radar, Target, Users } from 'lucide-react';
import { apiFetch, fmtCurrency, fmtDate, fmtPct } from '../lib/api';
import { Badge, Card, CardHeader, ErrorBanner, LoadingState, PageHeader, StatCard } from '../components/ui';

export function OverviewPage() {
  const [days, setDays] = useState<string>('');
  const qParam = days ? `?days=${days}` : '';

  const overview = useQuery({ queryKey: ['overview', days], queryFn: () => apiFetch(`/analytics/overview${qParam}`) });
  const funnel = useQuery({ queryKey: ['funnel'], queryFn: () => apiFetch('/analytics/funnel') });
  const campaigns = useQuery({ queryKey: ['analytics-campaigns'], queryFn: () => apiFetch('/analytics/campaigns') });
  const signals = useQuery({ queryKey: ['signals-top'], queryFn: () => apiFetch('/signals') });
  const integrations = useQuery({ queryKey: ['integrations'], queryFn: () => apiFetch('/integrations') });

  if (overview.isLoading) return <LoadingState label="Loading revenue overview..." />;
  if (overview.error) return <ErrorBanner message={(overview.error as Error).message} />;

  const d = overview.data;
  const funnelStages = funnel.data?.stages || [];
  const campItems = campaigns.data?.items || [];
  const topSignals = (signals.data?.items || []).slice(0, 5);
  const intItems = integrations.data?.items || [];

  return (
    <div>
      <PageHeader
        title="Revenue Overview"
        subtitle="Live pipeline, qualification funnel, buying signals, and integration health"
        actions={
          <select
            value={days}
            onChange={(e) => setDays(e.target.value)}
            aria-label="Date range"
            className="px-3 py-1.5 text-xs bg-white border border-slate-300 rounded-md"
          >
            <option value="">All Time</option>
            <option value="7">Last 7 Days</option>
            <option value="30">Last 30 Days</option>
            <option value="90">Last 90 Days</option>
          </select>
        }
      />

      <div className="grid grid-cols-2 lg:grid-cols-6 gap-4 mb-6">
        <StatCard label="Total Prospects" value={d.total_prospects} sub={`${d.enriched_prospects} enriched`} icon={<Users className="w-4 h-4" />} />
        <StatCard label="Qualified Leads" value={d.qualified_leads} sub={`${d.high_priority_leads} high priority`} icon={<Target className="w-4 h-4" />} />
        <StatCard label="Active Signals" value={d.active_signals} sub="Evidence-backed" icon={<Radar className="w-4 h-4" />} />
        <StatCard label="Meetings Booked" value={d.meetings_booked} sub={`${fmtPct(d.campaign_conversion_rate)} conv.`} icon={<Calendar className="w-4 h-4" />} />
        <StatCard label="Pipeline Value" value={fmtCurrency(d.pipeline_value)} sub={`${d.opportunities_created} opportunities`} icon={<DollarSign className="w-4 h-4" />} />
        <StatCard label="Won Revenue" value={fmtCurrency(d.won_revenue)} sub={`${d.messages_sent} outbound sent`} icon={<CheckCircle2 className="w-4 h-4" />} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <Card className="lg:col-span-2">
          <CardHeader title="Lead Qualification & Revenue Funnel" subtitle="Counts across lifecycle stages from PostgreSQL" />
          <div className="p-5 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnelStages} margin={{ top: 10, right: 16, left: 0, bottom: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} angle={-20} textAnchor="end" interval={0} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0f172a" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Integration & Automation Health" subtitle="Configured modes and execution counts" />
          <div className="p-4 space-y-2.5">
            {intItems.map((it: any) => (
              <div key={it.provider} className="flex items-center justify-between text-xs py-1 border-b border-slate-100 last:border-0">
                <span className="font-medium text-slate-800">{it.name}</span>
                <Badge variant={it.mode === 'live' ? 'emerald' : it.mode === 'mock' ? 'amber' : 'slate'}>
                  {it.mode}
                </Badge>
              </div>
            ))}
            <div className="pt-2 text-xs text-slate-500 flex justify-between">
              <span>Workflow executions:</span>
              <span className="font-medium text-slate-800">
                {d.automation_health?.succeeded || 0} ok / {d.automation_health?.failed || 0} failed
              </span>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <CardHeader title="Top Buying Signals" subtitle="Verified with stored source excerpts" />
          <div className="divide-y divide-slate-100">
            {topSignals.map((s: any) => (
              <div key={s.id} className="p-4 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">{s.company_name}</span>
                  <Badge variant="indigo">{s.category}</Badge>
                </div>
                <p className="text-slate-600 mt-1 line-clamp-2">{s.description}</p>
                <div className="mt-1.5 flex items-center justify-between text-slate-400">
                  <span>Strength {(s.signal_strength * 100).toFixed(0)}%</span>
                  {s.evidence_url && (
                    <a href={s.evidence_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline">
                      Source
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Campaign Performance" subtitle="Outbound reply & meeting rates" />
          <div className="divide-y divide-slate-100">
            {campItems.map((c: any) => (
              <div key={c.campaign_id} className="p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{c.name}</span>
                  <Badge variant={c.status === 'active' ? 'emerald' : 'slate'}>{c.status}</Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 mt-2 text-slate-600">
                  <div>Sent: <strong className="text-slate-900">{c.sent}</strong></div>
                  <div>Reply: <strong className="text-slate-900">{fmtPct(c.reply_rate)}</strong></div>
                  <div>Meetings: <strong className="text-slate-900">{c.meetings}</strong></div>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Recent Activity" subtitle="Latest system & GTM events" />
          <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {(d.recent_activity || []).map((a: any) => (
              <div key={a.id} className="px-4 py-2.5 text-xs">
                <div className="text-slate-800">{a.message}</div>
                <div className="text-[11px] text-slate-400 mt-0.5">{a.action} · {fmtDate(a.created_at)}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
