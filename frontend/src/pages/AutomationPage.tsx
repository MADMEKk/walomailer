import { useState, type FormEvent } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Key, Webhook, Plus, Trash2, Ban } from 'lucide-react';
import { api } from '../lib/api';

export function AutomationPage() {
  const qc = useQueryClient();
  const [keyName, setKeyName] = useState('');
  const [newRawKey, setNewRawKey] = useState('');
  const [whName, setWhName] = useState('');
  const [whUrl, setWhUrl] = useState('');

  const { data: keysData } = useQuery({
    queryKey: ['api-keys'],
    queryFn: () => api.get<{ api_keys: Array<{ id: number; name: string; key_prefix: string; is_active: boolean }> }>('/api/v1/api-keys'),
  });

  const { data: whData } = useQuery({
    queryKey: ['webhooks'],
    queryFn: () => api.get<{ webhooks: Array<{ id: number; name: string; url: string; is_active: boolean }> }>('/api/v1/webhooks'),
  });

  const createKeyMutation = useMutation({
    mutationFn: () => api.post<{ raw_key: string }>('/api/v1/api-keys', { name: keyName }),
    onSuccess: (res) => {
      setNewRawKey(res.raw_key);
      setKeyName('');
      qc.invalidateQueries({ queryKey: ['api-keys'] });
    },
  });

  const revokeKeyMutation = useMutation({
    mutationFn: (id: number) => api.post(`/api/v1/api-keys/${id}/revoke`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['api-keys'] }),
  });

  const createWhMutation = useMutation({
    mutationFn: () => api.post('/api/v1/webhooks', { name: whName, url: whUrl }),
    onSuccess: () => {
      setWhName('');
      setWhUrl('');
      qc.invalidateQueries({ queryKey: ['webhooks'] });
    },
  });

  const deleteWhMutation = useMutation({
    mutationFn: (id: number) => api.delete(`/api/v1/webhooks/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['webhooks'] }),
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Automation & n8n API</h1>
          <p className="text-sm text-slate-500">Manage REST API keys and outgoing webhooks for n8n & AI agents</p>
        </div>
        <a
          href="/api/v1/openapi.json"
          target="_blank"
          rel="noreferrer"
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
        >
          OpenAPI Spec (JSON)
        </a>
      </div>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
        <div className="flex items-center gap-2 font-semibold">
          <Key className="w-4 h-4 text-blue-600" /> API Keys
        </div>
        {newRawKey && (
          <div className="p-3 rounded-lg bg-amber-50 dark:bg-amber-950/50 text-amber-800 dark:text-amber-200 text-sm">
            Copy your new API key now (it won&apos;t be shown again):{' '}
            <code className="font-mono font-semibold">{newRawKey}</code>
          </div>
        )}
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            createKeyMutation.mutate();
          }}
          className="flex gap-2"
        >
          <input
            required
            value={keyName}
            onChange={(e) => setKeyName(e.target.value)}
            placeholder="n8n-production"
            className="flex-1 max-w-xs px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
          >
            <Plus className="w-4 h-4" /> Create Key
          </button>
        </form>
        <div className="divide-y divide-slate-200 dark:divide-slate-800 text-sm">
          {keysData?.api_keys.map((k) => (
            <div key={k.id} className="py-2.5 flex items-center justify-between">
              <div>
                <span className="font-medium">{k.name}</span>{' '}
                <code className="text-xs text-slate-500 ml-2">{k.key_prefix}...</code>
                {!k.is_active && <span className="ml-2 text-xs text-red-500">(Revoked)</span>}
              </div>
              {k.is_active && (
                <button
                  onClick={() => revokeKeyMutation.mutate(k.id)}
                  className="inline-flex items-center gap-1 text-xs text-red-600 hover:underline"
                >
                  <Ban className="w-3.5 h-3.5" /> Revoke
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
        <div className="flex items-center gap-2 font-semibold">
          <Webhook className="w-4 h-4 text-blue-600" /> Outgoing Webhooks
        </div>
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            createWhMutation.mutate();
          }}
          className="flex flex-wrap gap-2"
        >
          <input
            required
            value={whName}
            onChange={(e) => setWhName(e.target.value)}
            placeholder="n8n Webhook"
            className="w-48 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
          <input
            required
            type="url"
            value={whUrl}
            onChange={(e) => setWhUrl(e.target.value)}
            placeholder="https://n8n.example.com/webhook/gmail-manager"
            className="flex-1 min-w-[240px] px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
          >
            <Plus className="w-4 h-4" /> Add Webhook
          </button>
        </form>
        <div className="divide-y divide-slate-200 dark:divide-slate-800 text-sm">
          {whData?.webhooks.map((w) => (
            <div key={w.id} className="py-2.5 flex items-center justify-between">
              <div>
                <span className="font-medium">{w.name}</span>{' '}
                <span className="text-xs text-slate-500 ml-2">{w.url}</span>
              </div>
              <button
                onClick={() => deleteWhMutation.mutate(w.id)}
                className="p-1.5 rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
