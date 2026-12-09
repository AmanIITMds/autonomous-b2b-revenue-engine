import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Search, Sparkles, Upload } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Badge, Button, Card, CardHeader, DemoBadge, ErrorBanner, LoadingState, PageHeader } from '../components/ui';

export function ProspectDiscoveryPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const q = new URLSearchParams({ page: String(page), page_size: '20' });
  if (search) q.set('search', search);
  if (status) q.set('status', status);
  if (priority) q.set('priority', priority);

  const prospects = useQuery({ queryKey: ['prospects', search, status, priority, page], queryFn: () => apiFetch(`/prospects?${q}`) });
  const batches = useQuery({ queryKey: ['import-batches'], queryFn: () => apiFetch('/prospects/import-batches') });

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return apiFetch('/prospects/import', { method: 'POST', body: fd });
    },
    onSuccess: (res) => {
      setErr(null);
      setBanner(`Imported ${res.created_count} new prospect(s), ${res.duplicate_count} duplicate(s), ${res.invalid_count} invalid.`);
      qc.invalidateQueries({ queryKey: ['prospects'] });
      qc.invalidateQueries({ queryKey: ['import-batches'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const apolloMut = useMutation({
    mutationFn: () =>
      apiFetch('/prospects/apollo-search', {
        method: 'POST',
        body: JSON.stringify({ titles: ['VP of People', 'Chief People Officer', 'Head of HR'], limit: 10, import_results: true }),
      }),
    onSuccess: (res) => {
      setErr(null);
      setBanner(`Apollo (${res.mode}) returned ${res.count} contacts: imported ${res.imported} new, ${res.duplicates} already in DB.`);
      qc.invalidateQueries({ queryKey: ['prospects'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const bulkEnrichMut = useMutation({
    mutationFn: (ids: string[]) => apiFetch('/prospects/bulk-enrich', { method: 'POST', body: JSON.stringify({ prospect_ids: ids }) }),
    onSuccess: (res) => {
      setBanner(`Enriched ${res.processed} prospect(s) through waterfall.`);
      setSelected({});
      qc.invalidateQueries({ queryKey: ['prospects'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const bulkScoreMut = useMutation({
    mutationFn: (ids: string[]) => apiFetch('/scoring/calculate', { method: 'POST', body: JSON.stringify({ prospect_ids: ids }) }),
    onSuccess: (res) => {
      setBanner(`Calculated lead scores for ${res.calculated} prospect(s).`);
      setSelected({});
      qc.invalidateQueries({ queryKey: ['prospects'] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const selectedIds = Object.keys(selected).filter((k) => selected[k]);
  const items = prospects.data?.items || [];
  const total = prospects.data?.total || 0;

  return (
    <div>
      <PageHeader
        title="Prospect Discovery"
        subtitle="Import CSV lists, search via Apollo, deduplicate records, and trigger enrichment"
        actions={
          <>
            <label className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-medium bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer">
              <Upload className="w-4 h-4" />
              <span>Import CSV</span>
              <input
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) uploadMut.mutate(f);
                  e.target.value = '';
                }}
              />
            </label>
            <Button onClick={() => apolloMut.mutate()} disabled={apolloMut.isPending}>
              <Search className="w-4 h-4" />
              Apollo ICP Search
            </Button>
          </>
        }
      />

      <ErrorBanner message={err} />
      {banner && (
        <div className="mb-4 px-4 py-2.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs flex justify-between">
          <span>{banner}</span>
          <button onClick={() => setBanner(null)} className="underline cursor-pointer">Dismiss</button>
        </div>
      )}

      <Card className="mb-6">
        <div className="p-4 border-b border-slate-100 flex flex-wrap items-center gap-3">
          <input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder="Search name, email, title, company..."
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-md w-72"
          />
          <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="px-3 py-1.5 text-sm border border-slate-300 rounded-md">
            <option value="">All Statuses</option>
            <option value="new">New</option>
            <option value="enriched">Enriched</option>
            <option value="qualified">Qualified</option>
            <option value="crm_synced">CRM Synced</option>
            <option value="contacted">Contacted</option>
            <option value="replied">Replied</option>
            <option value="meeting_booked">Meeting Booked</option>
          </select>
          <select value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1); }} className="px-3 py-1.5 text-sm border border-slate-300 rounded-md">
            <option value="">All Priorities</option>
            <option value="high">High (80-100)</option>
            <option value="medium">Medium (60-79)</option>
            <option value="low">Low (40-59)</option>
            <option value="disqualified">Disqualified</option>
          </select>

          {selectedIds.length > 0 && (
            <div className="ml-auto flex items-center gap-2">
              <span className="text-xs text-slate-600">{selectedIds.length} selected</span>
              <Button size="sm" variant="secondary" onClick={() => bulkEnrichMut.mutate(selectedIds)} disabled={bulkEnrichMut.isPending}>
                <Sparkles className="w-3.5 h-3.5" />Enrich Selected
              </Button>
              <Button size="sm" onClick={() => bulkScoreMut.mutate(selectedIds)} disabled={bulkScoreMut.isPending}>
                Score Selected
              </Button>
            </div>
          )}
        </div>

        {prospects.isLoading ? (
          <LoadingState label="Loading prospects..." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="p-3 w-8">
                    <input
                      type="checkbox"
                      checked={items.length > 0 && items.every((p: any) => selected[p.id])}
                      onChange={(e) => {
                        const next: Record<string, boolean> = {};
                        if (e.target.checked) items.forEach((p: any) => { next[p.id] = true; });
                        setSelected(next);
                      }}
                    />
                  </th>
                  <th className="p-3 font-medium">Contact</th>
                  <th className="p-3 font-medium">Company</th>
                  <th className="p-3 font-medium">Industry / Size</th>
                  <th className="p-3 font-medium">Source</th>
                  <th className="p-3 font-medium">Enrichment</th>
                  <th className="p-3 font-medium">Score</th>
                  <th className="p-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((p: any) => (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="p-3">
                      <input type="checkbox" checked={Boolean(selected[p.id])}
                             onChange={(e) => setSelected({ ...selected, [p.id]: e.target.checked })} />
                    </td>
                    <td className="p-3">
                      <div className="font-medium text-slate-900 flex items-center gap-1.5">
                        {p.contact.full_name}
                        {p.is_demo && <DemoBadge />}
                      </div>
                      <div className="text-slate-500">{p.contact.job_title || '—'} · {p.contact.email || '—'}</div>
                    </td>
                    <td className="p-3">
                      {p.company ? (
                        <Link to={`/intelligence?company=${p.company.id}`} className="font-medium text-indigo-600 hover:underline">
                          {p.company.name}
                        </Link>
                      ) : '—'}
                      <div className="text-slate-400">{p.company?.country || ''}</div>
                    </td>
                    <td className="p-3 text-slate-600">
                      <div>{p.company?.industry || '—'}</div>
                      <div className="text-slate-400">{p.company?.employee_count ? `${p.company.employee_count.toLocaleString()} emp` : '—'}</div>
                    </td>
                    <td className="p-3 text-slate-600">{p.discovery_source}</td>
                    <td className="p-3">
                      <Badge variant={p.enrichment_status === 'enriched' ? 'emerald' : p.enrichment_status === 'partial' ? 'amber' : 'slate'}>
                        {p.enrichment_status}
                      </Badge>
                    </td>
                    <td className="p-3 font-semibold text-slate-900 tabular-nums">
                      {p.overall_score !== null && p.overall_score !== undefined ? `${p.overall_score}/100` : '—'}
                      {p.priority && <div className="text-[11px] font-normal text-slate-500 capitalize">{p.priority}</div>}
                    </td>
                    <td className="p-3"><Badge variant="sky">{p.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="p-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <span>Showing {items.length} of {total} prospects</span>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button size="sm" variant="secondary" disabled={page * 20 >= total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader title="Ingestion History" subtitle="Recent CSV and Apollo import batches" />
        <div className="divide-y divide-slate-100">
          {(batches.data?.items || []).slice(0, 6).map((b: any) => (
            <div key={b.id} className="px-4 py-2.5 text-xs flex items-center justify-between">
              <div>
                <span className="font-medium text-slate-800">{b.filename || b.source}</span>
                <span className="text-slate-400 ml-2">({b.source})</span>
              </div>
              <div className="text-slate-600">
                {b.created_count} created · {b.duplicate_count} duplicates · {b.invalid_count} invalid
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
