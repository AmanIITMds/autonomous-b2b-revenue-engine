import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play, RotateCcw } from 'lucide-react';
import { apiFetch, fmtDate } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

export function AutomationCenterPage() {
  const qc = useQueryClient();
  const [err, setErr] = useState<string | null>(null);

  const workflows = useQuery({ queryKey: ['workflows'], queryFn: () => apiFetch('/automation/workflows') });
  const executions = useQuery({ queryKey: ['executions'], queryFn: () => apiFetch('/automation/executions') });

  const prospects = useQuery({ queryKey: ['workflow-prospects'], queryFn: () => apiFetch('/prospects?page_size=100') });
  const [pid, setPid] = useState('');
  const target = prospects.data?.items?.find((p: any) => p.id === pid);
  const needsTarget = ['crm_synchronization', 'ai_account_research', 'outbound_draft_generation'];
  const dedicated: Record<string, string> = {
    approved_campaign_execution: 'Use the approval queue',
    prospect_ingestion: 'Use Prospect Discovery',
    reply_tracking: 'Signed webhook',
  };
  const triggerMut = useMutation({
    mutationFn: (workflow_key: string) => apiFetch('/automation/trigger', { method: 'POST', body: JSON.stringify({ workflow_key, payload: workflow_key === "ai_account_research" ? {company_id: target?.company?.id} : pid && workflow_key !== "analytics_refresh" ? {prospect_id: pid} : {} }) }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['executions'] }); },
    onError: (e: any) => setErr(e.message),
  });

  const retryMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/automation/${id}/retry`, { method: 'POST' }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['executions'] }); },
    onError: (e: any) => setErr(e.message),
  });

  if (workflows.isLoading) return <LoadingState label="Loading automation workflows..." />;

  const wfItems = workflows.data?.items || [];
  const exItems = executions.data?.items || [];

  return (
    <div>
      <PageHeader
        title="Automation Center (n8n + Internal Orchestrator)"
        subtitle={workflows.data?.n8n_configured ? 'n8n webhook execution active' : 'Running on internal job orchestrator (n8n optional)'}
      />

      <ErrorBanner message={err} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader title="Workflow Catalog" subtitle="Choose a prospect for account-specific actions" />
          <select className="m-3 p-2 text-sm border rounded max-w-xs" aria-label="Workflow prospect" value={pid} onChange={e => setPid(e.target.value)}>
            <option value="">Batch mode</option>
            {prospects.data?.items?.map((p: any) => <option key={p.id} value={p.id}>{p.contact.full_name} · {p.company?.name}</option>)}
          </select>
          <div className="divide-y divide-slate-100 text-xs">
            {wfItems.map((w: any) => (
              <div key={w.id} className="p-4 flex items-center justify-between gap-3">
                <div>
                  <div className="font-semibold text-slate-900">{w.name}</div>
                  <p className="text-slate-500 mt-0.5">{w.description}</p>
                  <div className="text-[11px] text-slate-400 mt-1">Executor: {w.executor} · Trigger: {w.trigger_type}</div>
                </div>
                {dedicated[w.key] ? <span className="text-slate-500">{dedicated[w.key]}</span> :
                <Button size="sm" variant="secondary" onClick={() => triggerMut.mutate(w.key)} disabled={!w.is_enabled || (w.executor === 'n8n' && !pid) || triggerMut.isPending || (needsTarget.includes(w.key) && !target) || (w.key === 'ai_account_research' && !target?.company?.id)}>
                  <Play className="w-3.5 h-3.5" />Run
                </Button>}
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Execution History & Retries" subtitle="Idempotent job logs with failure details" />
          <div className="divide-y divide-slate-100 text-xs max-h-[640px] overflow-y-auto">
            {exItems.map((ex: any) => (
              <div key={ex.id} className="p-4 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{ex.workflow_key} (attempt {ex.attempt})</span>
                  <div className="flex items-center gap-2">
                    <Badge variant={ex.status === 'succeeded' ? 'emerald' : ex.status === 'failed' ? 'rose' : 'amber'}>
                      {ex.status}
                    </Badge>
                    {ex.status === 'failed' && (
                      <Button size="sm" variant="secondary" onClick={() => retryMut.mutate(ex.id)}>
                        <RotateCcw className="w-3 h-3" />Retry
                      </Button>
                    )}
                  </div>
                </div>
                <div className="text-slate-400">{ex.executor} · {ex.trigger_source} · {ex.duration_ms ? `${ex.duration_ms}ms` : ''} · {fmtDate(ex.created_at)}</div>
                {ex.error && <div className="p-2 rounded bg-rose-50 text-rose-700">{ex.error}</div>}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
