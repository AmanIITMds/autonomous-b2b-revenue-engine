import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { PlugZap } from 'lucide-react';
import { apiFetch, fmtDate } from '../lib/api';
import { Badge, Button, Card, LoadingState, PageHeader } from '../components/ui';

export function IntegrationsPage() {
  const qc = useQueryClient();
  const ints = useQuery({ queryKey: ['integrations'], queryFn: () => apiFetch('/integrations') });
  const [testResults, setTestResults] = useState<Record<string, any>>({});

  const testMut = useMutation({
    mutationFn: (provider: string) => apiFetch(`/integrations/${provider}/test`, { method: 'POST' }),
    onSuccess: (res) => {
      setTestResults((prev) => ({ ...prev, [res.provider]: res }));
      qc.invalidateQueries({ queryKey: ['integrations'] });
    },
  });

  if (ints.isLoading) return <LoadingState label="Loading integrations..." />;
  const items = ints.data?.items || [];

  return (
    <div>
      <PageHeader
        title="Integrations"
        subtitle="All credentials live in backend environment variables and are never exposed to the frontend"
      />

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {items.map((it: any) => {
          const res = testResults[it.provider];
          return (
            <Card key={it.provider} className="p-4 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">{it.name}</h3>
                  <Badge variant={it.mode === 'live' ? 'emerald' : it.mode === 'mock' ? 'amber' : 'slate'}>
                    {it.mode}
                  </Badge>
                </div>
                <p className="text-xs text-slate-500 mt-1.5">{it.description}</p>
                <div className="mt-3 text-[11px] text-slate-600">
                  <div className="font-medium text-slate-700">Required env vars:</div>
                  <div className="font-mono text-slate-500 mt-0.5">{it.required_env_vars.join(', ')}</div>
                </div>
                {it.last_success_at && (
                  <div className="mt-2 text-[11px] text-slate-400">Last tested: {fmtDate(it.last_success_at)}</div>
                )}
                {res && (
                  <div className={`mt-2 p-2 rounded text-[11px] ${res.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-rose-50 text-rose-800'}`}>
                    {res.message}
                  </div>
                )}
              </div>
              <Button
                size="sm"
                variant="secondary"
                className="mt-4 w-full"
                onClick={() => testMut.mutate(it.provider)}
                disabled={testMut.isPending}
              >
                <PlugZap className="w-3.5 h-3.5" />Test Connection
              </Button>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
