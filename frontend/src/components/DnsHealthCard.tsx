import { useState } from 'react';
import { ShieldCheck, ShieldAlert, AlertTriangle, RefreshCw } from 'lucide-react';

export interface DnsRecordCheck {
  status: 'pass' | 'warn' | 'fail';
  record?: string | null;
  records?: string[];
  selector?: string | null;
  advice: string;
}

export interface DnsStatus {
  domain?: string;
  score?: number;
  spf?: DnsRecordCheck;
  dkim?: DnsRecordCheck;
  dmarc?: DnsRecordCheck;
  mx?: DnsRecordCheck;
}

interface DnsHealthCardProps {
  dnsStatus: DnsStatus;
  onRefresh: (selector?: string) => void;
  loading?: boolean;
}

function StatusIcon({ status }: { status?: string }) {
  if (status === 'pass') return <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />;
  if (status === 'warn') return <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />;
  return <ShieldAlert className="w-4 h-4 text-red-500 shrink-0" />;
}

export function DnsHealthCard({ dnsStatus, onRefresh, loading }: DnsHealthCardProps) {
  const [selector, setSelector] = useState('');
  const checks: { label: string; data?: DnsRecordCheck }[] = [
    { label: 'SPF', data: dnsStatus.spf },
    { label: 'DKIM', data: dnsStatus.dkim },
    { label: 'DMARC', data: dnsStatus.dmarc },
    { label: 'MX', data: dnsStatus.mx },
  ];

  return (
    <div className="mt-3 p-3.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-semibold text-slate-700 dark:text-slate-200">
          DNS Authentication ({dnsStatus.domain || 'Not checked yet'})
          {dnsStatus.score !== undefined && (
            <span className="ml-2 px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300">
              {dnsStatus.score}/100
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={selector}
            onChange={(e) => setSelector(e.target.value)}
            placeholder="DKIM selector (opt.)"
            className="px-2 py-1 text-xs rounded border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 w-36"
          />
          <button
            onClick={() => onRefresh(selector || undefined)}
            disabled={loading}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
            Check DNS
          </button>
        </div>
      </div>

      {dnsStatus.domain ? (
        <div className="grid sm:grid-cols-2 gap-2">
          {checks.map(({ label, data }) => (
            <div
              key={label}
              className="p-2.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs space-y-1"
            >
              <div className="flex items-center gap-1.5 font-semibold">
                <StatusIcon status={data?.status} />
                <span>{label}</span>
                <span className="ml-auto uppercase text-[10px] text-slate-400">
                  {data?.status || 'unknown'}
                </span>
              </div>
              <p className="text-slate-600 dark:text-slate-400 leading-snug">{data?.advice}</p>
              {data?.record && (
                <code className="block text-[10px] bg-slate-100 dark:bg-slate-800 p-1 rounded truncate">
                  {data.record}
                </code>
              )}
            </div>
          ))}
        </div>
      ) : (
        <p className="text-xs text-slate-500">
          Click "Check DNS" to verify SPF, DKIM, DMARC, and MX records for this domain.
        </p>
      )}
    </div>
  );
}
