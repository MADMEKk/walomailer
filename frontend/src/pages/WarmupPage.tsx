import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Flame, Play, Plus, Trash2, CheckCircle2, Activity, Mail, Shield, FileText } from 'lucide-react';
import { api } from '../lib/api';
import { DnsHealthCard, type DnsStatus } from '../components/DnsHealthCard';
import { WarmupLogsModal } from '../components/WarmupLogsModal';

interface WarmupProfile {
  account_id: number;
  is_enabled: boolean;
  mode: 'gradual' | 'aggressive' | 'maintenance' | 'recovery';
  start_volume: number;
  daily_increment: number;
  max_daily_volume: number;
  reply_rate_target: number;
  current_day: number;
  today_target: number;
  daily_sent: number;
  daily_replied: number;
  total_sent: number;
  total_replied: number;
  health_score: number;
  dns_status: DnsStatus;
}

interface WarmupAccountItem {
  id: number;
  email: string;
  provider: string;
  connection_status: string;
  warmup: WarmupProfile;
}

interface SeedEmail {
  id: number;
  email: string;
  provider_label: string;
}

interface ChartPoint {
  date: string;
  sent: number;
  replied: number;
  failed: number;
}

interface WarmupLogItem {
  id: number;
  sender_email: string;
  recipient_email: string;
  subject: string;
  action_type: string;
  error_message: string | null;
  created_at: string;
}

interface WarmupOverview {
  auto_warmup?: {
    running: boolean;
    paused?: boolean;
    next_run_at: string | null;
    interval_minutes: number;
  };
  summary: {
    active_accounts: number;
    total_accounts: number;
    sent_today: number;
    target_today: number;
    replied_today: number;
    avg_health_score: number;
    seed_count: number;
  };
  accounts: WarmupAccountItem[];
  seeds: SeedEmail[];
  daily_chart: ChartPoint[];
  recent_logs: WarmupLogItem[];
}

export function WarmupPage() {
  const qc = useQueryClient();
  const [seedEmail, setSeedEmail] = useState('');
  const [seedLabel, setSeedLabel] = useState('Gmail / External');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [expandedDns, setExpandedDns] = useState<Record<number, boolean>>({});
  const [detailsOpen, setDetailsOpen] = useState(false);

  const { data, isLoading } = useQuery<WarmupOverview>({
    queryKey: ['warmup-overview'],
    queryFn: () => api.get('/api/v1/warmup/overview'),
    refetchInterval: 30000,
  });

  const updateProfile = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Partial<WarmupProfile> }) =>
      api.put(`/api/v1/warmup/accounts/${id}`, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['warmup-overview'] }),
  });

  const runAccount = useMutation({
    mutationFn: (id: number) =>
      api.post<{ sent: number; replied: number; skipped?: string }>(`/api/v1/warmup/accounts/${id}/run`, {
        batch_limit: 3,
      }),
    onSuccess: (res) => {
      setStatusMsg(res.skipped ? res.skipped : `Warmup batch sent ${res.sent} email(s), ${res.replied} thread reply(ies).`);
      qc.invalidateQueries({ queryKey: ['warmup-overview'] });
    },
    onError: (err: Error) => setStatusMsg(err.message),
  });

  const runAll = useMutation({
    mutationFn: () =>
      api.post<{
        processed: number;
        results: { account_id: number; sent: number; replied?: number; skipped?: string; error?: string }[];
      }>('/api/v1/warmup/run-all', { batch_limit: 2 }),
    onSuccess: (res) => {
      if (res.processed === 0) {
        setStatusMsg('No accounts have Warmup enabled yet. Click "Warmup OFF" on an account below to turn it ON first.');
      } else {
        const totalSent = res.results.reduce((s, r) => s + (r.sent || 0), 0);
        const totalReplied = res.results.reduce((s, r) => s + (r.replied || 0), 0);
        const errs = res.results.map((r) => r.error || r.skipped).filter(Boolean);
        const suffix = errs.length ? ` (${errs.join('; ')})` : '';
        setStatusMsg(`Warmup cycle ran on ${res.processed} account(s): ${totalSent} sent, ${totalReplied} replies.${suffix}`);
      }
      qc.invalidateQueries({ queryKey: ['warmup-overview'] });
    },
    onError: (err: Error) => setStatusMsg(err.message),
  });

  const checkDns = useMutation({
    mutationFn: ({ id, selector }: { id: number; selector?: string }) =>
      api.post(`/api/v1/warmup/accounts/${id}/dns-check`, { dkim_selector: selector }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['warmup-overview'] }),
  });

  const rescueAccount = useMutation({
    mutationFn: (id: number) => api.post<{ rescued: number; skipped?: string; error?: string }>(`/api/v1/warmup/accounts/${id}/rescue`),
    onSuccess: (res) => {
      if (res.skipped) setStatusMsg(`Rescue skipped: ${res.skipped}`);
      else if (res.error) setStatusMsg(`Rescue error: ${res.error}`);
      else setStatusMsg(`Spam rescue complete: ${res.rescued} email(s) moved from spam to inbox.`);
      qc.invalidateQueries({ queryKey: ['warmup-overview'] });
    },
  });

  const rescueAll = useMutation({
    mutationFn: () => api.post<{ processed: number; results: { rescued: number; error?: string }[] }>('/api/v1/warmup/rescue-all'),
    onSuccess: (res) => {
      const total = res.results.reduce((s, r) => s + (r.rescued || 0), 0);
      const errs = res.results.map((r) => r.error).filter(Boolean);
      const suffix = errs.length ? ` (Errors: ${errs.slice(0, 2).join('; ')})` : '';
      setStatusMsg(`Spam rescue ran on ${res.processed} account(s): ${total} email(s) rescued from spam.${suffix}`);
      qc.invalidateQueries({ queryKey: ['warmup-overview'] });
    },
  });

  const toggleAutoWarmup = useMutation({
    mutationFn: (start: boolean) =>
      api.post(`/api/v1/warmup/auto/${start ? 'start' : 'stop'}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['warmup-overview'] }),
  });

  const addSeed = useMutation({
    mutationFn: () => api.post('/api/v1/warmup/seeds', { email: seedEmail, provider_label: seedLabel }),
    onSuccess: () => {
      setSeedEmail('');
      qc.invalidateQueries({ queryKey: ['warmup-overview'] });
    },
  });

  const deleteSeed = useMutation({
    mutationFn: (id: number) => api.delete(`/api/v1/warmup/seeds/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['warmup-overview'] }),
  });

  if (isLoading || !data) {
    return <div className="text-sm text-slate-500">Loading Email Warmup Engine...</div>;
  }

  const maxChartVal = Math.max(1, ...data.daily_chart.map((d) => d.sent + d.replied));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Flame className="w-6 h-6 text-orange-500" />
            Email Warmup & Reputation
          </h1>
          <p className="text-sm text-slate-500">
            Progressive daily ramp-up, natural P2P thread replies, and DNS authentication health.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setDetailsOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <FileText className="w-4 h-4" />
            Details & Logs
          </button>
          <button
            onClick={() => runAll.mutate()}
            disabled={runAll.isPending}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-orange-600 text-white text-sm font-medium hover:bg-orange-700 disabled:opacity-50"
          >
            <Play className="w-4 h-4" />
            {runAll.isPending ? 'Sending...' : 'Run Warmup Batch'}
          </button>
          <button
            onClick={() => rescueAll.mutate()}
            disabled={rescueAll.isPending}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-600 text-white text-sm font-medium hover:bg-red-700 disabled:opacity-50"
            title="Scan spam folders of all Gmail accounts and move warmup messages to inbox"
          >
            <Shield className="w-4 h-4" />
            {rescueAll.isPending ? 'Rescuing...' : 'Rescue Spam Now'}
          </button>
        </div>
      </div>

      {data.auto_warmup && (
        <div className={`p-3 rounded-lg border text-xs flex flex-wrap items-center justify-between gap-2 ${data.auto_warmup.running ? 'bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200' : 'bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400'}`}>
          <div className="flex flex-wrap items-center gap-3">
            <span>
              <strong>Auto-Warmup:</strong>{' '}
              {data.auto_warmup.running
                ? `Active — sends 1 email per enabled account every ${data.auto_warmup.interval_minutes} minutes automatically.`
                : data.auto_warmup.paused
                  ? 'Paused — automatic warmup is stopped.'
                  : 'Background scheduler is not running.'}
            </span>
            {data.auto_warmup.next_run_at && (
              <span className="font-mono">
                Next run: {new Date(data.auto_warmup.next_run_at).toLocaleTimeString()}
              </span>
            )}
          </div>
          {(data.auto_warmup.running || data.auto_warmup.paused) && (
            <button
              onClick={() => toggleAutoWarmup.mutate(!data.auto_warmup?.running)}
              disabled={toggleAutoWarmup.isPending}
              className={`px-3 py-1 rounded-md text-xs font-semibold transition-colors disabled:opacity-50 ${
                data.auto_warmup.running
                  ? 'bg-red-600 text-white hover:bg-red-700'
                  : 'bg-emerald-600 text-white hover:bg-emerald-700'
              }`}
            >
              {data.auto_warmup.running ? 'Stop Auto-Warmup' : 'Start Auto-Warmup'}
            </button>
          )}
        </div>
      )}

      {data.summary.active_accounts === 0 && (
        <div className="p-3.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-sm text-amber-800 dark:text-amber-200">
          No accounts are warming up yet. Click <strong>Enable Warmup</strong> on one of your accounts below to start.
        </div>
      )}

      {statusMsg && (
        <div className="p-3 rounded-lg bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800 text-sm text-blue-800 dark:text-blue-200 flex justify-between">
          <span>{statusMsg}</span>
          <button onClick={() => setStatusMsg(null)} className="text-xs underline">Dismiss</button>
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Active Warming', value: `${data.summary.active_accounts} / ${data.summary.total_accounts}`, icon: Flame },
          { label: 'Sent Today / Cap', value: `${data.summary.sent_today} / ${data.summary.target_today}`, icon: Mail },
          { label: 'Replies Today', value: data.summary.replied_today, icon: CheckCircle2 },
          { label: 'Avg Health Score', value: `${data.summary.avg_health_score}/100`, icon: Shield },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>{label}</span>
              <Icon className="w-4 h-4 text-slate-400" />
            </div>
            <div className="mt-2 text-2xl font-bold">{value}</div>
          </div>
        ))}
      </div>

      <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold flex items-center gap-2 text-sm">
            <Activity className="w-4 h-4 text-orange-500" />
            14-Day Warmup Volume & Replies
          </h2>
          <div className="flex items-center gap-4 text-xs text-slate-500">
            <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-orange-500" /> Sent</span>
            <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-emerald-500" /> Replies</span>
          </div>
        </div>
        <div className="h-32 flex items-end gap-1.5">
          {data.daily_chart.map((pt) => (
            <div key={pt.date} className="flex-1 flex flex-col items-center gap-1 group" title={`${pt.date}: ${pt.sent} sent, ${pt.replied} replies`}>
              <div className="w-full flex flex-col justify-end h-24 gap-0.5">
                <div
                  className="w-full bg-emerald-500 rounded-t-sm transition-all"
                  style={{ height: `${Math.round((pt.replied / maxChartVal) * 100)}%` }}
                />
                <div
                  className="w-full bg-orange-500 rounded-t-sm transition-all"
                  style={{ height: `${Math.round((pt.sent / maxChartVal) * 100)}%` }}
                />
              </div>
              <span className="text-[10px] text-slate-400">{pt.date.slice(5)}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="space-y-4">
        <h2 className="font-semibold text-base">Sender Accounts Warmup Settings</h2>
        {data.accounts.map((acc) => {
          const w = acc.warmup;
          const pct = w.today_target > 0 ? Math.min(100, Math.round((w.daily_sent / w.today_target) * 100)) : 0;
          const dnsOpen = !!expandedDns[acc.id];
          return (
            <div key={acc.id} className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{acc.email}</span>
                    <span className="text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 uppercase">{acc.provider}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${w.health_score >= 80 ? 'bg-emerald-100 text-emerald-700' : w.health_score >= 55 ? 'bg-amber-100 text-amber-700' : 'bg-red-100 text-red-700'}`}>
                      Health {w.health_score}/100
                    </span>
                    <span className="text-xs text-slate-500">Day {w.current_day}</span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-3 text-xs text-slate-500">
                    <span>Today: {w.daily_sent} / {w.today_target}</span>
                    <span>Total Sent: {w.total_sent}</span>
                    <span>Replies: {w.total_replied}</span>
                  </div>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  <button
                    onClick={() => setExpandedDns((prev) => ({ ...prev, [acc.id]: !dnsOpen }))}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    {dnsOpen ? 'Hide DNS' : 'DNS Check'}
                  </button>
                  {acc.provider === 'gmail' && (
                    <button
                      onClick={() => rescueAccount.mutate(acc.id)}
                      disabled={rescueAccount.isPending}
                      className="px-3 py-1.5 rounded-lg text-xs font-medium bg-red-100 text-red-700 dark:bg-red-950/50 dark:text-red-300 hover:bg-red-200 disabled:opacity-40"
                      title="Scan this Gmail inbox spam folder and move warmup emails to inbox"
                    >
                      🛟 Rescue Spam
                    </button>
                  )}
                  <button
                    onClick={() => runAccount.mutate(acc.id)}
                    disabled={!w.is_enabled || runAccount.isPending}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900 disabled:opacity-40"
                  >
                    Run Batch
                  </button>
                  <button
                    onClick={() => updateProfile.mutate({ id: acc.id, payload: { is_enabled: !w.is_enabled } })}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold ${w.is_enabled ? 'bg-emerald-600 text-white hover:bg-emerald-700' : 'bg-blue-600 text-white hover:bg-blue-700'}`}
                  >
                    {w.is_enabled ? 'Warmup ON' : 'Enable Warmup'}
                  </button>
                </div>
              </div>

              <div className="w-full h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-orange-500 transition-all" style={{ width: `${pct}%` }} />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
                <label className="space-y-1">
                  <span className="text-slate-500">Schedule Mode</span>
                  <select
                    value={w.mode}
                    onChange={(e) => updateProfile.mutate({ id: acc.id, payload: { mode: e.target.value as WarmupProfile['mode'] } })}
                    className="w-full px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
                  >
                    <option value="gradual">Gradual (28d)</option>
                    <option value="aggressive">Aggressive (14d)</option>
                    <option value="maintenance">Maintenance</option>
                    <option value="recovery">Spam Recovery</option>
                  </select>
                </label>
                {[
                  { label: 'Start / Day', key: 'start_volume' as const, val: w.start_volume },
                  { label: 'Daily +Inc', key: 'daily_increment' as const, val: w.daily_increment },
                  { label: 'Max / Day', key: 'max_daily_volume' as const, val: w.max_daily_volume },
                  { label: 'Reply Rate %', key: 'reply_rate_target' as const, val: w.reply_rate_target },
                ].map((f) => (
                  <label key={f.key} className="space-y-1">
                    <span className="text-slate-500">{f.label}</span>
                    <input
                      type="number"
                      defaultValue={f.val}
                      onBlur={(e) => {
                        const n = Number(e.target.value);
                        if (!Number.isNaN(n) && n !== f.val) {
                          updateProfile.mutate({ id: acc.id, payload: { [f.key]: n } });
                        }
                      }}
                      className="w-full px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
                    />
                  </label>
                ))}
              </div>

              {dnsOpen && (
                <DnsHealthCard
                  dnsStatus={w.dns_status || {}}
                  loading={checkDns.isPending}
                  onRefresh={(selector) => checkDns.mutate({ id: acc.id, selector })}
                />
              )}
            </div>
          );
        })}
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
          <h2 className="font-semibold text-sm">External Seed Inboxes ({data.seeds.length})</h2>
          <p className="text-xs text-slate-500">
            Add your own secondary inboxes (Gmail, GMX, Outlook, Web.de) so warmup traffic mixes real external ESPs.
          </p>
          <div className="flex gap-2">
            <input
              type="email"
              value={seedEmail}
              onChange={(e) => setSeedEmail(e.target.value)}
              placeholder="seed-inbox@outlook.com"
              className="flex-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-sm bg-white dark:bg-slate-950"
            />
            <input
              type="text"
              value={seedLabel}
              onChange={(e) => setSeedLabel(e.target.value)}
              placeholder="Provider"
              className="w-32 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-sm bg-white dark:bg-slate-950"
            />
            <button
              onClick={() => seedEmail && addSeed.mutate()}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-blue-600 text-white text-sm hover:bg-blue-700"
            >
              <Plus className="w-4 h-4" /> Add
            </button>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-56 overflow-y-auto">
            {data.seeds.map((s) => (
              <div key={s.id} className="py-2 flex items-center justify-between text-sm">
                <div>
                  <span className="font-medium">{s.email}</span>
                  <span className="ml-2 text-xs text-slate-400">{s.provider_label}</span>
                </div>
                <button onClick={() => deleteSeed.mutate(s.id)} className="text-red-500 hover:text-red-700 p-1">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
          <h2 className="font-semibold text-sm">Recent Warmup Activity</h2>
          <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-72 overflow-y-auto text-xs">
            {data.recent_logs.length === 0 && (
              <p className="text-slate-500 py-4">No warmup emails sent yet. Enable an account and click Run Batch.</p>
            )}
            {data.recent_logs.map((log) => (
              <div key={log.id} className="py-2 flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-medium truncate">{log.subject}</div>
                  <div className="text-slate-500 truncate">{log.sender_email} → {log.recipient_email}</div>
                  {log.error_message && <div className="text-red-500 truncate">{log.error_message}</div>}
                </div>
                <span className={`px-2 py-0.5 rounded uppercase text-[10px] font-semibold shrink-0 ${log.action_type === 'replied' ? 'bg-emerald-100 text-emerald-700' : log.action_type === 'failed' ? 'bg-red-100 text-red-700' : 'bg-orange-100 text-orange-700'}`}>
                  {log.action_type}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <WarmupLogsModal
        open={detailsOpen}
        onClose={() => setDetailsOpen(false)}
        autoWarmup={data.auto_warmup}
        summary={data.summary}
        accounts={data.accounts}
        logs={data.recent_logs}
      />
    </div>
  );
}
