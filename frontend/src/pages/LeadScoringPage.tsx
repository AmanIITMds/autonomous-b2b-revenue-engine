import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Brain, Calculator } from 'lucide-react';
import { apiFetch, fmtPct } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

export function LeadScoringPage() {
  const qc = useQueryClient();
  const [priority, setPriority] = useState('');
  const [selected, setSelected] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  const results = useQuery({
    queryKey: ['scoring-results', priority],
    queryFn: () => apiFetch(`/scoring/results${priority ? `?priority=${priority}` : ''}`),
  });
  const models = useQuery({ queryKey: ['scoring-models'], queryFn: () => apiFetch('/scoring/models') });

  const recalcMut = useMutation({
    mutationFn: () => apiFetch('/scoring/calculate', { method: 'POST', body: JSON.stringify({}) }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['scoring-results'] }); },
    onError: (e: any) => setErr(e.message),
  });

  const trainMut = useMutation({
    mutationFn: () => apiFetch('/scoring/train?use_simulated_if_sparse=true', { method: 'POST' }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['scoring-models'] }); },
    onError: (e: any) => setErr(e.message),
  });

  if (results.isLoading) return <LoadingState label="Loading lead scores..." />;

  const items = results.data?.items || [];
  const dist = results.data?.distribution || { high: 0, medium: 0, low: 0, disqualified: 0 };
  const chartData = [
    { band: 'High (80-100)', count: dist.high },
    { band: 'Medium (60-79)', count: dist.medium },
    { band: 'Low (40-59)', count: dist.low },
    { band: 'Disqualified', count: dist.disqualified },
  ];
  const activeModel = (models.data?.items || [])[0];

  return (
    <div>
      <PageHeader
        title="Hybrid Lead-Scoring Engine"
        subtitle="Explainable heuristic scoring (0-100) paired with scikit-learn conversion propensity"
        actions={
          <>
            <Button variant="secondary" onClick={() => trainMut.mutate()} disabled={trainMut.isPending}>
              <Brain className="w-4 h-4" />Train ML Model
            </Button>
            <Button onClick={() => recalcMut.mutate()} disabled={recalcMut.isPending}>
              <Calculator className="w-4 h-4" />Recalculate All
            </Button>
          </>
        }
      />

      <ErrorBanner message={err} />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <Card>
          <CardHeader title="Score Distribution" />
          <div className="p-4 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="band" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Predictive Conversion Model (scikit-learn)"
            subtitle={activeModel ? `v${activeModel.version} · Training source: ${activeModel.training_data_source.toUpperCase()}` : 'Not trained yet'}
          />
          {activeModel ? (
            <div className="p-4 text-xs space-y-3">
              <div className="flex flex-wrap gap-2">
                <Badge variant={activeModel.training_data_source === 'historical' ? 'emerald' : 'amber'}>
                  {activeModel.training_data_source === 'historical' ? 'Historical Data' : 'SIMULATED TRAINING DATA'}
                </Badge>
                <Badge variant={activeModel.is_calibrated ? 'emerald' : 'slate'}>
                  {activeModel.is_calibrated ? 'Calibrated' : 'Uncalibrated (Heuristic + Propensity)'}
                </Badge>
                <span className="text-slate-500">Train: {activeModel.n_train} · Test: {activeModel.n_test}</span>
              </div>
              <p className="text-slate-600">{activeModel.notes}</p>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-1">
                {['roc_auc', 'precision', 'recall', 'f1', 'brier_score'].map((k) => (
                  <div key={k} className="p-2.5 rounded bg-slate-50 border border-slate-200">
                    <div className="text-[11px] text-slate-500 uppercase">{k.replace('_', ' ')}</div>
                    <div className="text-sm font-semibold text-slate-900">{activeModel.metrics?.[k] ?? '—'}</div>
                    <div className="text-[10px] text-slate-400">Baseline: {activeModel.baseline_metrics?.[k] ?? '—'}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="p-6 text-xs text-slate-500">Click "Train ML Model" to run train/test split evaluation.</div>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Scored Prospects"
            action={
              <select value={priority} onChange={(e) => setPriority(e.target.value)} className="px-2.5 py-1 text-xs border border-slate-300 rounded">
                <option value="">All Priorities</option>
                <option value="high">High (80-100)</option>
                <option value="medium">Medium (60-79)</option>
                <option value="low">Low (40-59)</option>
                <option value="disqualified">Disqualified</option>
              </select>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="p-3">Prospect</th>
                  <th className="p-3">ICP</th>
                  <th className="p-3">Intent</th>
                  <th className="p-3">Growth</th>
                  <th className="p-3">Tech</th>
                  <th className="p-3">Eng</th>
                  <th className="p-3">Total</th>
                  <th className="p-3">ML Prob</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((s: any) => (
                  <tr key={s.id} onClick={() => setSelected(s)} className="hover:bg-slate-50 cursor-pointer">
                    <td className="p-3">
                      <div className="font-medium text-slate-900">{s.prospect_name}</div>
                      <div className="text-slate-400">{s.company_name}</div>
                    </td>
                    <td className="p-3">{s.icp_fit}</td>
                    <td className="p-3">{s.buying_intent}</td>
                    <td className="p-3">{s.company_growth}</td>
                    <td className="p-3">{s.technology}</td>
                    <td className="p-3">{s.engagement}</td>
                    <td className="p-3 font-semibold text-slate-900">
                      {s.total} <Badge variant={s.priority === 'high' ? 'emerald' : s.priority === 'medium' ? 'indigo' : 'slate'}>{s.priority}</Badge>
                    </td>
                    <td className="p-3 text-slate-600">{s.ml_probability !== null ? fmtPct(s.ml_probability) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader title="Score Breakdown" subtitle="Click any row to inspect factor weights" />
          <div className="p-4 text-xs">
            {selected ? (
              <div className="space-y-3">
                <div className="font-semibold text-sm text-slate-900">{selected.prospect_name} — {selected.total}/100</div>
                {['icp_fit', 'buying_intent', 'company_growth', 'technology', 'engagement'].map((k) => {
                  const b = selected.breakdown?.[k];
                  return (
                    <div key={k} className="p-2.5 rounded bg-slate-50 border border-slate-200">
                      <div className="flex justify-between font-medium text-slate-800">
                        <span className="capitalize">{k.replace('_', ' ')}</span>
                        <span>{b?.score ?? 0} / {b?.max ?? 0}</span>
                      </div>
                      <pre className="mt-1 text-[11px] text-slate-500 whitespace-pre-wrap">{JSON.stringify(b?.details, null, 2)}</pre>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-slate-500">Select a scored prospect from the table to inspect exact point attribution.</p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
