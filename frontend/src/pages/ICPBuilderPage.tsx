import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Copy, Plus, Trash2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

const splitCsv = (s: string) => s.split(',').map((x) => x.trim()).filter(Boolean);

export function ICPBuilderPage() {
  const qc = useQueryClient();
  const icps = useQuery({ queryKey: ['icps'], queryFn: () => apiFetch('/icp') });
  const [editingId, setEditingId] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [industries, setIndustries] = useState('Software & SaaS, Fintech, Healthcare');
  const [geographies, setGeographies] = useState('United States, United Kingdom, Germany, Canada');
  const [roles, setRoles] = useState('Chief People Officer, VP of People, Head of HR, HR Director');
  const [technologies, setTechnologies] = useState('Slack, Microsoft 365, Okta, Salesforce');
  const [empMin, setEmpMin] = useState(200);
  const [empMax, setEmpMax] = useState(5000);
  const [weights, setWeights] = useState({ icp_fit: 30, buying_intent: 30, company_growth: 15, technology: 15, engagement: 10 });
  const [isActive, setIsActive] = useState(true);

  const loadForEdit = (icp: any) => {
    setEditingId(icp.id);
    setName(icp.name);
    setDescription(icp.description || '');
    setIndustries((icp.target_industries || []).join(', '));
    setGeographies((icp.geographies || []).join(', '));
    setRoles((icp.decision_maker_roles || []).join(', '));
    setTechnologies((icp.technologies || []).join(', '));
    setEmpMin(icp.employee_min ?? 200);
    setEmpMax(icp.employee_max ?? 5000);
    setWeights(icp.scoring_weights || { icp_fit: 30, buying_intent: 30, company_growth: 15, technology: 15, engagement: 10 });
    setIsActive(Boolean(icp.is_active));
  };

  const resetForm = () => {
    setEditingId(null);
    setName('');
    setDescription('');
  };

  const saveMut = useMutation({
    mutationFn: () => {
      const payload = {
        name,
        description,
        is_active: isActive,
        target_industries: splitCsv(industries),
        geographies: splitCsv(geographies),
        decision_maker_roles: splitCsv(roles),
        technologies: splitCsv(technologies),
        employee_min: Number(empMin),
        employee_max: Number(empMax),
        scoring_weights: weights,
      };
      return editingId
        ? apiFetch(`/icp/${editingId}`, { method: 'PUT', body: JSON.stringify(payload) })
        : apiFetch('/icp', { method: 'POST', body: JSON.stringify(payload) });
    },
    onSuccess: () => {
      setErr(null);
      resetForm();
      qc.invalidateQueries({ queryKey: ['icps'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const activateMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/icp/${id}/activate`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['icps'] }),
  });

  const dupMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/icp/${id}/duplicate`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['icps'] }),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/icp/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['icps'] }),
  });

  if (icps.isLoading) return <LoadingState label="Loading ICP profiles..." />;

  const items = icps.data?.items || [];
  const weightSum = Object.values(weights).reduce((a, b) => a + Number(b || 0), 0);

  return (
    <div>
      <PageHeader
        title="ICP Builder"
        subtitle="Define Ideal Customer Profiles and transparent lead-scoring weights"
        actions={editingId && <Button variant="secondary" onClick={resetForm}><Plus className="w-4 h-4" />New Profile</Button>}
      />

      <ErrorBanner message={err} />

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <Card className="lg:col-span-3">
          <CardHeader title={editingId ? 'Edit ICP Profile' : 'Create ICP Profile'} subtitle="Weights are normalized to 100 on save" />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              saveMut.mutate();
            }}
            className="p-5 space-y-4 text-sm"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Profile Name</label>
                <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Mid-Market HRTech"
                       className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
              <div className="flex items-end pb-2">
                <label className="flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                  <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
                  Set as active ICP for scoring
                </label>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
              <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)}
                        className="w-full px-3 py-2 border border-slate-300 rounded-md" />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Target Industries (comma-separated)</label>
                <input value={industries} onChange={(e) => setIndustries(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Geographies</label>
                <input value={geographies} onChange={(e) => setGeographies(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Decision-Maker Roles</label>
                <input value={roles} onChange={(e) => setRoles(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Preferred Technologies</label>
                <input value={technologies} onChange={(e) => setTechnologies(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Min Employees</label>
                <input type="number" value={empMin} onChange={(e) => setEmpMin(Number(e.target.value))} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Max Employees</label>
                <input type="number" value={empMax} onChange={(e) => setEmpMax(Number(e.target.value))} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
              </div>
            </div>

            <div className="pt-2 border-t border-slate-100">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold text-slate-800">Scoring Weights</span>
                <span className="text-xs text-slate-500">Sum: {weightSum} (auto-normalized to 100)</span>
              </div>
              <div className="grid grid-cols-5 gap-2">
                {(Object.keys(weights) as Array<keyof typeof weights>).map((k) => (
                  <div key={k}>
                    <label className="block text-[11px] text-slate-500 capitalize mb-1">{k.replace('_', ' ')}</label>
                    <input
                      type="number" min={0} max={100} value={weights[k]}
                      onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })}
                      className="w-full px-2 py-1.5 text-xs border border-slate-300 rounded"
                    />
                  </div>
                ))}
              </div>
            </div>

            <Button type="submit" disabled={saveMut.isPending}>
              {editingId ? 'Save Changes' : 'Create ICP Profile'}
            </Button>
          </form>
        </Card>

        <div className="lg:col-span-2 space-y-3">
          {items.map((icp: any) => (
            <Card key={icp.id} className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h4 className="text-sm font-semibold text-slate-900">{icp.name}</h4>
                    {icp.is_active && <Badge variant="emerald">Active</Badge>}
                  </div>
                  <p className="text-xs text-slate-500 mt-1">{icp.description}</p>
                </div>
              </div>
              <div className="mt-3 text-xs text-slate-600 space-y-1">
                <div><strong>Industries:</strong> {(icp.target_industries || []).join(', ')}</div>
                <div><strong>Headcount:</strong> {icp.employee_min ?? '—'} – {icp.employee_max ?? '—'}</div>
                <div><strong>Roles:</strong> {(icp.decision_maker_roles || []).slice(0, 4).join(', ')}</div>
              </div>
              <div className="mt-3 pt-3 border-t border-slate-100 flex items-center gap-2 flex-wrap">
                <Button size="sm" variant="secondary" onClick={() => loadForEdit(icp)}>Edit</Button>
                {!icp.is_active && (
                  <Button size="sm" variant="secondary" onClick={() => activateMut.mutate(icp.id)}>
                    <Check className="w-3.5 h-3.5" />Activate
                  </Button>
                )}
                <Button size="sm" variant="ghost" onClick={() => dupMut.mutate(icp.id)}><Copy className="w-3.5 h-3.5" /></Button>
                <Button size="sm" variant="ghost" onClick={() => delMut.mutate(icp.id)}><Trash2 className="w-3.5 h-3.5 text-rose-600" /></Button>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
