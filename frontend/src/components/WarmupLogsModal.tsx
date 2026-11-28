import { useState } from 'react';
import { Copy, Check, X, FileText } from 'lucide-react';

export interface WarmupLogEntry {
  id: number;
  sender_email: string;
  recipient_email: string;
  subject: string;
  action_type: string;
  error_message: string | null;
  created_at: string;
}

export interface WarmupAccountSummary {
  id: number;
  email: string;
  provider: string;
  connection_status: string;
  last_error?: string | null;
  warmup: {
    is_enabled: boolean;
    mode: string;
    current_day: number;
    today_target: number;
    daily_sent: number;
    daily_replied: number;
    total_sent: number;
    total_replied: number;
    total_rescued?: number;
    health_score: number;
    last_run_at?: string | null;
  };
}

interface WarmupLogsModalProps {
  open: boolean;
  onClose: () => void;
  autoWarmup?: {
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
  accounts: WarmupAccountSummary[];
  logs: WarmupLogEntry[];
}

type LogTab = 'sending' | 'rescue' | 'failures' | 'accounts';

export function WarmupLogsModal({
  open,
  onClose,
  autoWarmup,
  summary,
  accounts,
  logs,
}: WarmupLogsModalProps) {
  const [tab, setTab] = useState<LogTab>('sending');
  const [copied, setCopied] = useState(false);

  if (!open) return null;

  const sendingLogs = logs.filter((l) => l.action_type === 'sent' || l.action_type === 'replied');
  const rescueLogs = logs.filter((l) => l.action_type === 'rescued');
  const failureLogs = logs.filter((l) => l.action_type === 'failed');

  const formatLogLine = (l: WarmupLogEntry) => {
    const ts = l.created_at ? new Date(l.created_at).toLocaleString() : '-';
    const err = l.error_message ? ` | ERROR: ${l.error_message}` : '';
    return `[${ts}] [${l.action_type.toUpperCase()}] ${l.sender_email} -> ${l.recipient_email} | "${l.subject}"${err}`;
  };

  const buildStructuredReport = () => {
    const autoState = autoWarmup?.running
      ? `ACTIVE (every ${autoWarmup.interval_minutes}m, next: ${autoWarmup.next_run_at ? new Date(autoWarmup.next_run_at).toLocaleString() : 'N/A'})`
      : autoWarmup?.paused
        ? 'PAUSED'
        : 'STOPPED';

    const lines: string[] = [
      '=== WARMUP STATUS & SUMMARY ===',
      `Auto-Warmup: ${autoState}`,
      `Active Accounts: ${summary.active_accounts} / ${summary.total_accounts} | Seeds: ${summary.seed_count}`,
      `Today: ${summary.sent_today} / ${summary.target_today} sent | ${summary.replied_today} replies | Avg Health: ${summary.avg_health_score}/100`,
      '',
      '=== ACCOUNTS & CONNECTION STATUS ===',
      ...accounts.map((a) => {
        const w = a.warmup;
        const connErr = a.last_error ? ` | Error: ${a.last_error}` : '';
        return `- ${a.email} (${a.provider.toUpperCase()}) | Conn: ${a.connection_status} | Warmup: ${w.is_enabled ? 'ON' : 'OFF'} (${w.mode}, Day ${w.current_day}) | Today: ${w.daily_sent}/${w.today_target} | Total: ${w.total_sent} sent, ${w.total_replied} replies, ${w.total_rescued ?? 0} rescued | Health: ${w.health_score}/100${connErr}`;
      }),
      '',
      `=== SENDING & REPLIES LOGS (${sendingLogs.length}) ===`,
      ...(sendingLogs.length ? sendingLogs.map(formatLogLine) : ['(none)']),
      '',
      `=== SPAM RESCUE LOGS (${rescueLogs.length}) ===`,
      ...(rescueLogs.length ? rescueLogs.map(formatLogLine) : ['(none)']),
      '',
      `=== CONNECTION & DELIVERY FAILURES (${failureLogs.length}) ===`,
      ...(failureLogs.length ? failureLogs.map(formatLogLine) : ['(none)']),
    ];
    return lines.join('\n');
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(buildStructuredReport());
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const activeLogs = tab === 'sending' ? sendingLogs : tab === 'rescue' ? rescueLogs : failureLogs;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="w-full max-w-3xl max-h-[85vh] flex flex-col rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-xl">
        <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 font-semibold text-sm">
            <FileText className="w-4 h-4 text-orange-500" />
            Warmup Details & Structured Logs
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900 text-xs font-medium hover:opacity-90"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? 'Copied!' : 'Copy All'}
            </button>
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              aria-label="Close"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="px-5 py-3 bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
          <div>
            <span className="text-slate-500">Auto-Warmup: </span>
            <span className="font-semibold">
              {autoWarmup?.running ? 'Active' : autoWarmup?.paused ? 'Paused' : 'Stopped'}
            </span>
          </div>
          <div>
            <span className="text-slate-500">Accounts: </span>
            <span className="font-semibold">{summary.active_accounts}/{summary.total_accounts} ON</span>
          </div>
          <div>
            <span className="text-slate-500">Sent Today: </span>
            <span className="font-semibold">{summary.sent_today}/{summary.target_today}</span>
          </div>
          <div>
            <span className="text-slate-500">Avg Health: </span>
            <span className="font-semibold">{summary.avg_health_score}/100</span>
          </div>
        </div>

        <div className="px-5 pt-3 flex flex-wrap gap-2 border-b border-slate-200 dark:border-slate-800 text-xs">
          {[
            { id: 'sending' as const, label: `Sending & Replies (${sendingLogs.length})` },
            { id: 'rescue' as const, label: `Spam Rescue (${rescueLogs.length})` },
            { id: 'failures' as const, label: `Failures & Errors (${failureLogs.length})` },
            { id: 'accounts' as const, label: `Accounts & Connections (${accounts.length})` },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`px-3 py-2 font-medium border-b-2 transition-colors ${
                tab === t.id
                  ? 'border-orange-500 text-orange-600 dark:text-orange-400'
                  : 'border-transparent text-slate-500 hover:text-slate-700 dark:hover:text-slate-300'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="p-5 overflow-y-auto flex-1 text-xs space-y-2">
          {tab === 'accounts' ? (
            accounts.map((acc) => (
              <div
                key={acc.id}
                className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2"
              >
                <div>
                  <div className="font-medium">
                    {acc.email}{' '}
                    <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800">
                      {acc.provider}
                    </span>
                  </div>
                  <div className="text-slate-500 mt-0.5">
                    Day {acc.warmup.current_day} ({acc.warmup.mode}) · Today {acc.warmup.daily_sent}/{acc.warmup.today_target} · Total {acc.warmup.total_sent} sent / {acc.warmup.total_replied} replies / {acc.warmup.total_rescued ?? 0} rescued
                  </div>
                  {acc.last_error && <div className="text-red-500 mt-0.5">{acc.last_error}</div>}
                </div>
                <div className="flex items-center gap-2">
                  <span className={`px-2 py-0.5 rounded font-medium ${acc.connection_status === 'connected' ? 'bg-emerald-100 text-emerald-700' : 'bg-red-100 text-red-700'}`}>
                    {acc.connection_status}
                  </span>
                  <span className={`px-2 py-0.5 rounded font-medium ${acc.warmup.is_enabled ? 'bg-orange-100 text-orange-700' : 'bg-slate-100 text-slate-600'}`}>
                    {acc.warmup.is_enabled ? 'Warmup ON' : 'Warmup OFF'}
                  </span>
                </div>
              </div>
            ))
          ) : activeLogs.length === 0 ? (
            <div className="text-slate-500 py-8 text-center">No logs in this category yet.</div>
          ) : (
            activeLogs.map((log) => (
              <div
                key={log.id}
                className="p-2.5 rounded-lg border border-slate-100 dark:border-slate-800 flex items-start justify-between gap-3"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="font-medium truncate">{log.subject}</div>
                  <div className="text-slate-500 truncate">
                    {log.sender_email} → {log.recipient_email}
                  </div>
                  {log.error_message && <div className="text-red-500 break-words">{log.error_message}</div>}
                </div>
                <div className="text-right shrink-0 space-y-1">
                  <span
                    className={`inline-block px-2 py-0.5 rounded uppercase text-[10px] font-semibold ${
                      log.action_type === 'replied'
                        ? 'bg-emerald-100 text-emerald-700'
                        : log.action_type === 'rescued'
                          ? 'bg-blue-100 text-blue-700'
                          : log.action_type === 'failed'
                            ? 'bg-red-100 text-red-700'
                            : 'bg-orange-100 text-orange-700'
                    }`}
                  >
                    {log.action_type}
                  </span>
                  <div className="text-[10px] text-slate-400">
                    {log.created_at ? new Date(log.created_at).toLocaleString() : ''}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
