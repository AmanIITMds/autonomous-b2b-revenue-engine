import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { CheckCircle2, ExternalLink, Radar, Sparkles, XCircle } from 'lucide-react';
import { apiFetch, fmtCurrency, fmtDate } from '../lib/api';
import { Badge, Button, Card, CardHeader, DemoBadge, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

export function ProspectIntelligencePage() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const companies = useQuery({ queryKey: ['companies'], queryFn: () => apiFetch('/companies') });
  const selectedId = params.get('company') || companies.data?.items?.[0]?.id || '';
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!params.get('company') && companies.data?.items?.[0]?.id) {
      setParams({ company: companies.data.items[0].id }, { replace: true });
    }
  }, [companies.data, params, setParams]);

  const intel = useQuery({
    queryKey: ['company-intel', selectedId],
    queryFn: () => apiFetch(`/research/${selectedId}`),
    enabled: Boolean(selectedId),
  });
  const enrichHist = useQuery({
    queryKey: ['enrichment-hist', selectedId],
    queryFn: () => apiFetch(`/enrichment/history?company_id=${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const source = useMutation({
    mutationFn: (body: Record<string, FormDataEntryValue>) => apiFetch(`/research/${selectedId}/sources`, {
      method: 'POST', body: JSON.stringify(body),
    }),
    onSuccess: () => {
      setErr(null);
      qc.invalidateQueries({ queryKey: ['company-intel', selectedId] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const enrichMut = useMutation({
    mutationFn: () => apiFetch('/enrichment/run', { method: 'POST', body: JSON.stringify({ company_id: selectedId, force_refresh: true }) }),
    onSuccess: () => {
      setErr(null);
      qc.invalidateQueries({ queryKey: ['company-intel', selectedId] });
      qc.invalidateQueries({ queryKey: ['enrichment-hist', selectedId] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const researchMut = useMutation({
    mutationFn: () => apiFetch(`/research/${selectedId}`, { method: 'POST' }),
    onSuccess: () => {
      setErr(null);
      qc.invalidateQueries({ queryKey: ['company-intel', selectedId] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const reviewSigMut = useMutation({
    mutationFn: ({ id, review_status }: { id: string; review_status: string }) =>
      apiFetch(`/signals/${id}/review`, { method: 'POST', body: JSON.stringify({ review_status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['company-intel', selectedId] }),
  });

  const compList = companies.data?.items || [];
  const data = intel.data;
  const latestEnrich = enrichHist.data?.items?.[0];

  return (
    <div>
      <PageHeader
        title="Prospect Intelligence"
        subtitle="Enrichment waterfall attribution, AI account research, and evidence-backed buying signals"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedId}
              onChange={(e) => setParams({ company: e.target.value })}
              className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-md max-w-xs"
            >
              {compList.map((c: any) => (
                <option key={c.id} value={c.id}>{c.name} ({c.industry || 'Pending'})</option>
              ))}
            </select>
            <Button variant="secondary" onClick={() => enrichMut.mutate()} disabled={!selectedId || enrichMut.isPending}>
              <Sparkles className="w-4 h-4" />Run Enrichment
            </Button>
            <Button onClick={() => researchMut.mutate()} disabled={!selectedId || researchMut.isPending}>
              <Radar className="w-4 h-4" />Run AI Research
            </Button>
          </div>
        }
      />

      <ErrorBanner message={err || intel.error?.message || companies.error?.message} />
      {selectedId && <details className="bg-white border border-slate-200 rounded-lg p-4 mb-4 text-sm">
        <summary className="cursor-pointer font-medium">Add a research source</summary>
        <form key={selectedId} className="grid gap-3 mt-3" onSubmit={event => {
          event.preventDefault();
          const form = event.currentTarget;
          source.mutate(Object.fromEntries(new FormData(form)), {onSuccess: () => form.reset()});
        }}>
          <p>Paste permitted public text for this account. Research checks quotes against the saved text. The URL is for attribution.</p>
          <input className="border p-2 rounded" name="url" type="url" placeholder="https://company.com/news" aria-label="Source URL" required />
          <textarea className="border p-2 rounded" name="content" minLength={40} maxLength={20000} required aria-label="Source text" placeholder="Paste the source text here" />
          <button className="bg-slate-900 text-white rounded p-2" disabled={source.isPending}>Save source</button>
          {source.isSuccess && <span role="status">Source saved. Run research to refresh signals.</span>}
        </form>
      </details>}

      {!companies.isLoading && !selectedId ? <p>Import prospects with company information to begin research.</p> : intel.isLoading || !data ? (
        <LoadingState label="Loading account intelligence..." />
      ) : (
        <div className="space-y-6">
          {/* Company overview */}
          <Card className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-lg font-semibold text-slate-900">{data.company.name}</h2>
                  {data.company.is_demo && <DemoBadge />}
                  <Badge variant={data.company.enrichment_status === 'enriched' ? 'emerald' : 'amber'}>
                    {data.company.enrichment_status}
                  </Badge>
                </div>
                <p className="text-xs text-slate-500 mt-1">{data.company.domain} · {data.company.headquarters || 'Location unknown'}</p>
                <p className="text-sm text-slate-700 mt-2 max-w-3xl">{data.company.description || 'No description enriched yet.'}</p>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
                <div><div className="text-slate-400">Industry</div><div className="font-semibold text-slate-900">{data.company.industry || '—'}</div></div>
                <div><div className="text-slate-400">Employees</div><div className="font-semibold text-slate-900">{data.company.employee_count?.toLocaleString() || '—'}</div></div>
                <div><div className="text-slate-400">Est. Revenue</div><div className="font-semibold text-slate-900">{fmtCurrency(data.company.estimated_revenue)}</div></div>
                <div><div className="text-slate-400">Open Roles</div><div className="font-semibold text-slate-900">{data.company.open_roles ?? '—'}</div></div>
              </div>
            </div>
            {(data.company.technologies || []).length > 0 && (
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center gap-1.5 flex-wrap">
                <span className="text-xs text-slate-500 mr-1">Tech Stack:</span>
                {data.company.technologies.map((t: string) => <Badge key={t} variant="slate">{t}</Badge>)}
              </div>
            )}
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Evidence-backed buying signals */}
            <Card>
              <CardHeader title="Buying-Intent Signals" subtitle="Every factual signal requires a stored source URL & verbatim excerpt" />
              <div className="divide-y divide-slate-100">
                {data.signals.length === 0 ? (
                  <div className="p-6 text-xs text-slate-500">No active signals yet. Click "Run AI Research" above to analyze public sources.</div>
                ) : (
                  data.signals.map((s: any) => (
                    <div key={s.id} className="p-4 text-xs space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <Badge variant="indigo">{s.category}</Badge>
                          <Badge variant={s.review_status === 'confirmed' ? 'emerald' : s.review_status === 'rejected' ? 'rose' : 'slate'}>
                            {s.review_status}
                          </Badge>
                        </div>
                        <span className="text-slate-500">Strength {(s.signal_strength * 100).toFixed(0)}% · Conf {(s.confidence * 100).toFixed(0)}%</span>
                      </div>
                      <p className="text-slate-800 font-medium">{s.description}</p>
                      {s.evidence_excerpt && (
                        <blockquote className="pl-3 border-l-2 border-slate-300 text-slate-600 italic">
                          "{s.evidence_excerpt}"
                        </blockquote>
                      )}
                      <div className="flex items-center justify-between pt-1">
                        {s.evidence_url && (
                          <a href={s.evidence_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline inline-flex items-center gap-1">
                            <ExternalLink className="w-3 h-3" />{s.evidence_url}
                          </a>
                        )}
                        <div className="flex items-center gap-1">
                          <button onClick={() => reviewSigMut.mutate({ id: s.id, review_status: 'confirmed' })}
                                  title="Confirm signal" className="p-1 text-emerald-600 hover:bg-emerald-50 rounded cursor-pointer">
                            <CheckCircle2 className="w-4 h-4" />
                          </button>
                          <button onClick={() => reviewSigMut.mutate({ id: s.id, review_status: 'rejected' })}
                                  title="Reject signal" className="p-1 text-rose-600 hover:bg-rose-50 rounded cursor-pointer">
                            <XCircle className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                      {s.recommended_action && (
                        <div className="text-[11px] text-slate-500">Recommended: {s.recommended_action}</div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </Card>

            {/* Enrichment Waterfall Visualizer */}
            <Card>
              <CardHeader
                title="Enrichment Waterfall Visualizer"
                subtitle={latestEnrich ? `Confidence ${((latestEnrich.confidence || 0) * 100).toFixed(0)}% · Est. cost $${latestEnrich.total_cost_usd}` : 'Run enrichment to inspect provider attribution'}
              />
              <div className="p-4 space-y-3">
                {latestEnrich ? (
                  <>
                    <div className="space-y-2">
                      {(latestEnrich.steps || []).map((st: any, idx: number) => (
                        <div key={idx} className="p-3 rounded-md border border-slate-200 bg-slate-50 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900 uppercase">{idx + 1}. {st.provider} ({st.mode})</span>
                            <Badge variant={st.status === 'hit' ? 'emerald' : st.status === 'miss' ? 'slate' : 'rose'}>
                              {st.status}
                            </Badge>
                          </div>
                          {st.fields?.length > 0 && (
                            <div className="text-slate-600 mt-1">Supplied: {st.fields.join(', ')}</div>
                          )}
                          {st.error && <div className="text-rose-600 mt-1">{st.error}</div>}
                        </div>
                      ))}
                    </div>

                    <div className="pt-2 border-t border-slate-100">
                      <div className="text-xs font-semibold text-slate-800 mb-2">Field-Level Source Attribution</div>
                      <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                        {Object.entries(latestEnrich.field_results || {}).map(([field, info]: [string, any]) => (
                          <div key={field} className="px-2 py-1 bg-slate-50 rounded flex justify-between">
                            <span className="text-slate-600">{field}</span>
                            <span className="font-medium text-slate-900">{info.provider}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                ) : (
                  <p className="text-xs text-slate-500">No enrichment runs recorded for this company yet.</p>
                )}
              </div>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card>
              <CardHeader title="Contacts at Account" />
              <div className="divide-y divide-slate-100 text-xs">
                {data.contacts.map((ct: any) => (
                  <div key={ct.id} className="p-3.5 flex items-center justify-between">
                    <div>
                      <div className="font-medium text-slate-900">{ct.full_name}</div>
                      <div className="text-slate-500">{ct.job_title || '—'}</div>
                    </div>
                    <div className="text-slate-600">{ct.email || '—'}</div>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <CardHeader title="Research History" />
              <div className="divide-y divide-slate-100 text-xs">
                {data.research_history.map((r: any) => (
                  <div key={r.id} className="p-3.5">
                    <div className="flex justify-between">
                      <span className="font-semibold text-slate-900">Provider: {r.provider}</span>
                      <span className="text-slate-400">{fmtDate(r.completed_at || r.started_at)}</span>
                    </div>
                    <p className="text-slate-600 mt-1">{r.summary}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
