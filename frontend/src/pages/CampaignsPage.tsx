import { useState, type FormEvent } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Play, Pause, Square, Plus } from 'lucide-react';
import { api } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';

interface Campaign {
  id: number;
  name: string;
  status: string;
  stats: {
    total_recipients: number;
    submitted: number;
    failed: number;
    remaining: number;
    progress_percent: number;
  };
}

export function CampaignsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState('');
  const [templateId, setTemplateId] = useState('');

  const { data } = useQuery({
    queryKey: ['campaigns'],
    queryFn: () => api.get<{ campaigns: Campaign[] }>('/api/v1/campaigns'),
  });

  const { data: tplData } = useQuery({
    queryKey: ['templates'],
    queryFn: () => api.get<{ templates: Array<{ id: number; name: string }> }>('/api/v1/templates'),
  });

  const { data: contactData } = useQuery({
    queryKey: ['contacts'],
    queryFn: () => api.get<{ contacts: Array<{ id: number }> }>('/api/v1/contacts'),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.post('/api/v1/campaigns', {
        name,
        template_id: templateId ? Number(templateId) : undefined,
        contact_ids: contactData?.contacts.map((c) => c.id) || [],
      }),
    onSuccess: () => {
      setName('');
      qc.invalidateQueries({ queryKey: ['campaigns'] });
    },
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: number; action: string }) =>
      api.post(`/api/v1/campaigns/${id}/${action}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['campaigns'] }),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Campaigns</h1>
        <p className="text-sm text-slate-500">Create, schedule, and monitor email campaigns</p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex flex-wrap gap-3 items-end"
      >
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs font-medium mb-1">Campaign Name</label>
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Q4 Outreach"
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <div className="w-56">
          <label className="block text-xs font-medium mb-1">Template</label>
          <select
            required
            value={templateId}
            onChange={(e) => setTemplateId(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          >
            <option value="">Select template...</option>
            {tplData?.templates.map((t) => (
              <option key={t.id} value={t.id}>{t.name}</option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
        >
          <Plus className="w-4 h-4" /> Create Campaign
        </button>
      </form>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
            <tr>
              <th className="px-5 py-3 font-medium">Campaign</th>
              <th className="px-5 py-3 font-medium">Status</th>
              <th className="px-5 py-3 font-medium">Recipients</th>
              <th className="px-5 py-3 font-medium">Progress</th>
              <th className="px-5 py-3 font-medium text-right">Controls</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {!data?.campaigns.length ? (
              <tr>
                <td colSpan={5} className="px-5 py-8 text-center text-slate-500">No campaigns yet.</td>
              </tr>
            ) : (
              data.campaigns.map((c) => (
                <tr key={c.id}>
                  <td className="px-5 py-3 font-medium">{c.name}</td>
                  <td className="px-5 py-3"><StatusBadge status={c.status} /></td>
                  <td className="px-5 py-3">
                    {c.stats.submitted} / {c.stats.total_recipients} sent ({c.stats.failed} failed)
                  </td>
                  <td className="px-5 py-3">{c.stats.progress_percent}%</td>
                  <td className="px-5 py-3 text-right space-x-1.5">
                    {c.status === 'draft' && (
                      <button
                        onClick={() => actionMutation.mutate({ id: c.id, action: 'start' })}
                        className="p-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                        title="Start"
                      >
                        <Play className="w-4 h-4" />
                      </button>
                    )}
                    {c.status === 'running' && (
                      <button
                        onClick={() => actionMutation.mutate({ id: c.id, action: 'pause' })}
                        className="p-1.5 rounded-lg bg-amber-50 text-amber-700 hover:bg-amber-100"
                        title="Pause"
                      >
                        <Pause className="w-4 h-4" />
                      </button>
                    )}
                    {c.status === 'paused' && (
                      <button
                        onClick={() => actionMutation.mutate({ id: c.id, action: 'resume' })}
                        className="p-1.5 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100"
                        title="Resume"
                      >
                        <Play className="w-4 h-4" />
                      </button>
                    )}
                    {['draft', 'running', 'paused', 'scheduled'].includes(c.status) && (
                      <button
                        onClick={() => actionMutation.mutate({ id: c.id, action: 'cancel' })}
                        className="p-1.5 rounded-lg bg-red-50 text-red-700 hover:bg-red-100"
                        title="Cancel"
                      >
                        <Square className="w-4 h-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
