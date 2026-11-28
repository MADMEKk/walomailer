import { useState, type FormEvent } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, RefreshCw, Power, Trash2, Server } from 'lucide-react';
import { api } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';

interface GmailAccount {
  id: number;
  email: string;
  display_name: string | null;
  profile_picture: string | null;
  connection_status: string;
  is_enabled: boolean;
  daily_target: number;
  daily_sent_count: number;
  pending_jobs: number;
  failed_jobs: number;
  token_valid: boolean;
  last_error: string | null;
}

export function AccountsPage() {
  const qc = useQueryClient();
  const [showSmtp, setShowSmtp] = useState(false);
  const [smtpEmail, setSmtpEmail] = useState('');
  const [smtpHost, setSmtpHost] = useState('');
  const [smtpPort, setSmtpPort] = useState('465');
  const [smtpPassword, setSmtpPassword] = useState('');

  const { data, isLoading } = useQuery({
    queryKey: ['accounts'],
    queryFn: () => api.get<{ accounts: GmailAccount[] }>('/api/v1/accounts'),
  });

  const addSmtpMutation = useMutation({
    mutationFn: () =>
      api.post('/api/v1/accounts/smtp', {
        email: smtpEmail,
        smtp_host: smtpHost,
        smtp_port: Number(smtpPort),
        smtp_password: smtpPassword,
      }),
    onSuccess: () => {
      setShowSmtp(false);
      setSmtpEmail('');
      setSmtpHost('');
      setSmtpPassword('');
      qc.invalidateQueries({ queryKey: ['accounts'] });
    },
  });

  const connectGoogle = async () => {
    const res = await api.get<{ authorization_url: string }>('/api/oauth/connect');
    window.location.href = res.authorization_url;
  };

  const toggleMutation = useMutation({
    mutationFn: (acc: GmailAccount) =>
      api.post(`/api/v1/accounts/${acc.id}/${acc.is_enabled ? 'disable' : 'enable'}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['accounts'] }),
  });

  const testMutation = useMutation({
    mutationFn: (id: number) => api.post(`/api/v1/accounts/${id}/test`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['accounts'] }),
  });

  const disconnectMutation = useMutation({
    mutationFn: (id: number) => api.delete(`/api/v1/accounts/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['accounts'] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Gmail Accounts</h1>
          <p className="text-sm text-slate-500">Connect and manage up to 10 Gmail accounts via Google OAuth 2.0</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowSmtp(!showSmtp)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            <Server className="w-4 h-4" /> Add Domain / SMTP
          </button>
          <button
            onClick={connectGoogle}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
          >
            <Plus className="w-4 h-4" /> Connect Gmail Account
          </button>
        </div>
      </div>

      {showSmtp && (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            addSmtpMutation.mutate();
          }}
          className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4"
        >
          <h2 className="font-semibold text-sm">Connect Custom Domain Email (e.g. LWS.fr / SMTP)</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              type="email"
              required
              value={smtpEmail}
              onChange={(e) => setSmtpEmail(e.target.value)}
              placeholder="contact@yourdomain.fr"
              className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
            <input
              type="text"
              required
              value={smtpHost}
              onChange={(e) => setSmtpHost(e.target.value)}
              placeholder="mail.yourdomain.fr"
              className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
            <input
              type="number"
              required
              value={smtpPort}
              onChange={(e) => setSmtpPort(e.target.value)}
              placeholder="465"
              className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
            <input
              type="password"
              required
              value={smtpPassword}
              onChange={(e) => setSmtpPassword(e.target.value)}
              placeholder="Email password"
              className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={addSmtpMutation.isPending}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
            >
              Save SMTP Account
            </button>
            <button
              type="button"
              onClick={() => setShowSmtp(false)}
              className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-sm"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Account</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Daily Sent</th>
                <th className="px-5 py-3 font-medium">Pending / Failed</th>
                <th className="px-5 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {isLoading ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">Loading...</td>
                </tr>
              ) : !data?.accounts.length ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">
                    No Gmail accounts connected yet. Click "Connect Gmail Account" to get started.
                  </td>
                </tr>
              ) : (
                data.accounts.map((acc) => (
                  <tr key={acc.id}>
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        {acc.profile_picture ? (
                          <img src={acc.profile_picture} alt="" className="w-8 h-8 rounded-full" />
                        ) : (
                          <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-700 flex items-center justify-center font-medium">
                            {acc.email[0].toUpperCase()}
                          </div>
                        )}
                        <div>
                          <div className="font-medium">{acc.email}</div>
                          {acc.last_error && <div className="text-xs text-red-500">{acc.last_error}</div>}
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge status={acc.connection_status} />
                    </td>
                    <td className="px-5 py-3">
                      {acc.daily_sent_count} / {acc.daily_target}
                    </td>
                    <td className="px-5 py-3">
                      {acc.pending_jobs} / <span className="text-red-500">{acc.failed_jobs}</span>
                    </td>
                    <td className="px-5 py-3 text-right space-x-2">
                      <button
                        onClick={() => testMutation.mutate(acc.id)}
                        className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                        title="Test connection"
                      >
                        <RefreshCw className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => toggleMutation.mutate(acc)}
                        className={`p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 ${
                          acc.is_enabled ? 'text-emerald-600' : 'text-slate-400'
                        }`}
                        title={acc.is_enabled ? 'Disable sending' : 'Enable sending'}
                      >
                        <Power className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => {
                          if (confirm(`Disconnect ${acc.email}?`)) disconnectMutation.mutate(acc.id);
                        }}
                        className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
                        title="Disconnect"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
