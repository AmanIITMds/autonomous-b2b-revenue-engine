import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Mail, Plus, Send, ShieldAlert, X } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Badge, Button, Card, CardHeader, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

export function OutboundCampaignsPage() {
  const qc = useQueryClient();
  const [statusTab, setStatusTab] = useState('pending_approval');
  const [editing, setEditing] = useState<any>(null);
  const [editSubject, setEditSubject] = useState('');
  const [editBody, setEditBody] = useState('');
  const [selectedProspectId, setSelectedProspectId] = useState('');
  const [newCampName, setNewCampName] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const campaigns = useQuery({ queryKey: ['campaigns'], queryFn: () => apiFetch('/outbound/campaigns') });
  const drafts = useQuery({
    queryKey: ['drafts', statusTab],
    queryFn: () => apiFetch(`/outbound/drafts${statusTab ? `?status=${statusTab}` : ''}`),
  });
  const prospects = useQuery({ queryKey: ['prospects-mini'], queryFn: () => apiFetch('/prospects?page_size=25') });
  const suppression = useQuery({ queryKey: ['suppression'], queryFn: () => apiFetch('/outbound/suppression') });

  const createCampMut = useMutation({
    mutationFn: () => apiFetch('/outbound/campaigns', { method: 'POST', body: JSON.stringify({ name: newCampName }) }),
    onSuccess: () => { setNewCampName(''); qc.invalidateQueries({ queryKey: ['campaigns'] }); },
    onError: (e: any) => setErr(e.message),
  });

  const genMut = useMutation({
    mutationFn: () =>
      apiFetch('/outbound/generate', {
        method: 'POST',
        body: JSON.stringify({
          prospect_id: selectedProspectId || prospects.data?.items?.[0]?.id,
          campaign_id: campaigns.data?.items?.[0]?.id,
          step_type: 'initial',
        }),
      }),
    onSuccess: () => {
      setErr(null);
      setBanner('Generated personalized draft into the human approval queue.');
      setStatusTab('pending_approval');
      qc.invalidateQueries({ queryKey: ['drafts'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const saveEditMut = useMutation({
    mutationFn: () => apiFetch(`/outbound/${editing.id}`, { method: 'PUT', body: JSON.stringify({ subject: editSubject, body: editBody }) }),
    onSuccess: () => { setEditing(null); qc.invalidateQueries({ queryKey: ['drafts'] }); },
    onError: (e: any) => setErr(e.message),
  });

  const approveMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/outbound/${id}/approve`, { method: 'POST', body: JSON.stringify({ notes: 'Approved in UI' }) }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['drafts'] }); },
    onError: (e: any) => setErr(e.message),
  });

  const rejectMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/outbound/${id}/reject`, { method: 'POST', body: JSON.stringify({ notes: 'Rejected in UI' }) }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['drafts'] }); },
    onError: (e: any) => setErr(e.message),
  });

  const sendMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/outbound/${id}/send`, { method: 'POST' }),
    onSuccess: (res) => {
      setErr(null);
      setBanner(res.status === 'queued' ? 'Uploaded to Smartlead. Awaiting send confirmation.' : 'Simulated send recorded. No email was delivered.');
      qc.invalidateQueries({ queryKey: ['drafts'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  if (campaigns.isLoading) return <LoadingState label="Loading outbound campaigns..." />;

  const campItems = campaigns.data?.items || [];
  const draftItems = drafts.data?.items || [];
  const pItems = prospects.data?.items || [];

  return (
    <div>
      <PageHeader
        title="Personalized Outbound Engine"
        subtitle={`Smartlead mode: ${campaigns.data?.smartlead_mode || 'mock'} · Human approval is mandatory before sending`}
        actions={
          <div className="flex items-center gap-2">
            <select
              value={selectedProspectId || pItems[0]?.id || ''}
              onChange={(e) => setSelectedProspectId(e.target.value)}
              className="px-2.5 py-2 text-xs bg-white border border-slate-300 rounded-md max-w-xs"
            >
              {pItems.map((p: any) => (
                <option key={p.id} value={p.id}>{p.contact.full_name} ({p.company?.name})</option>
              ))}
            </select>
            <Button onClick={() => genMut.mutate()} disabled={genMut.isPending || pItems.length === 0}>
              <Mail className="w-4 h-4" />Generate Personalized Draft
            </Button>
          </div>
        }
      />

      <ErrorBanner message={err} />
      {banner && <div className="mb-4 px-4 py-2.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs">{banner}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <Card>
            <CardHeader
              title="Human Approval Queue & Drafts"
              subtitle="Drafts cannot be sent until explicitly approved; editing resets approval"
              action={
                <div className="flex gap-1 text-xs">
                  {['pending_approval', 'approved', 'queued', 'sent', 'rejected', ''].map((st) => (
                    <button
                      key={st || 'all'}
                      onClick={() => setStatusTab(st)}
                      className={`px-2.5 py-1 rounded cursor-pointer ${statusTab === st ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600'}`}
                    >
                      {st ? st.replace('_', ' ') : 'all'}
                    </button>
                  ))}
                </div>
              }
            />
            <div className="divide-y divide-slate-100">
              {draftItems.length === 0 ? (
                <div className="p-6 text-xs text-slate-500">No drafts in this state.</div>
              ) : (
                draftItems.map((d: any) => (
                  <div key={d.id} className="p-4 text-xs space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-slate-900">{d.prospect_name}</span>
                        <span className="text-slate-400 ml-2">{d.prospect_email} · {d.company_name}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Badge variant="slate">v{d.version}</Badge>
                        <Badge variant={d.status === 'approved' ? 'emerald' : d.status === 'sent' ? 'indigo' : d.status === 'rejected' ? 'rose' : 'amber'}>
                          {d.status}
                        </Badge>
                      </div>
                    </div>
                    <div className="font-medium text-slate-800">Subject: {d.subject}</div>
                    <pre className="whitespace-pre-wrap font-sans text-slate-600 bg-slate-50 p-3 rounded border border-slate-200">{d.body}</pre>
                    <div className="flex items-center gap-2 pt-1">
                      {!['sent', 'queued', 'submitting', 'uncertain'].includes(d.status) && (
                        <Button size="sm" variant="secondary" onClick={() => { setEditing(d); setEditSubject(d.subject || ''); setEditBody(d.body); }}>
                          Edit
                        </Button>
                      )}
                      {d.status === 'pending_approval' && (
                        <>
                          <Button size="sm" onClick={() => approveMut.mutate(d.id)}><Check className="w-3.5 h-3.5" />Approve</Button>
                          <Button size="sm" variant="danger" onClick={() => rejectMut.mutate(d.id)}><X className="w-3.5 h-3.5" />Reject</Button>
                        </>
                      )}
                      {d.status === 'approved' && (
                        <Button size="sm" onClick={() => sendMut.mutate(d.id)} disabled={sendMut.isPending}>
                          <Send className="w-3.5 h-3.5" />Send Approved Message
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>

          {editing && (
            <Card className="p-5">
              <h4 className="text-sm font-semibold text-slate-900 mb-3">Edit Draft (v{editing.version} → v{editing.version + 1})</h4>
              <div className="space-y-3 text-sm">
                <input value={editSubject} onChange={(e) => setEditSubject(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
                <textarea rows={6} value={editBody} onChange={(e) => setEditBody(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-md" />
                <div className="flex gap-2">
                  <Button onClick={() => saveEditMut.mutate()}>Save Revision</Button>
                  <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
                </div>
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Campaigns" />
            <div className="p-4 border-b border-slate-100 flex gap-2">
              <input value={newCampName} onChange={(e) => setNewCampName(e.target.value)} placeholder="New campaign name..."
                     className="flex-1 px-2.5 py-1.5 text-xs border border-slate-300 rounded" />
              <Button size="sm" onClick={() => newCampName && createCampMut.mutate()}><Plus className="w-3.5 h-3.5" /></Button>
            </div>
            <div className="divide-y divide-slate-100 text-xs">
              {campItems.map((c: any) => (
                <div key={c.id} className="p-3.5 flex items-center justify-between">
                  <div>
                    <div className="font-medium text-slate-900">{c.name}</div>
                    <div className="text-slate-400">{c.provider} · Limit {c.daily_send_limit}/day</div>
                  </div>
                  <Badge variant={c.status === 'active' ? 'emerald' : 'slate'}>{c.status}</Badge>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <CardHeader title="Suppression & Opt-Out List" subtitle="Blocked from all outbound sends" />
            <div className="p-4 text-xs space-y-2">
              {(suppression.data?.items || []).length === 0 ? (
                <p className="text-slate-500 flex items-center gap-1.5"><ShieldAlert className="w-4 h-4" />No suppressed emails/domains yet.</p>
              ) : (
                suppression.data.items.map((s: any) => (
                  <div key={s.id} className="flex justify-between py-1 border-b border-slate-100">
                    <span className="font-medium">{s.value}</span>
                    <Badge variant="rose">{s.reason}</Badge>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
