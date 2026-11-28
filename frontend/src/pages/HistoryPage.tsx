import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download } from 'lucide-react';
import { api } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';

interface HistoryJob {
  id: number;
  job_uid: string;
  account_email: string | null;
  to_email: string | null;
  subject: string | null;
  status: string;
  gmail_message_id: string | null;
  last_error: string | null;
  created_at: string;
}

export function HistoryPage() {
  const [statusFilter, setStatusFilter] = useState('');
  const { data } = useQuery({
    queryKey: ['history', statusFilter],
    queryFn: () =>
      api.get<{ jobs: HistoryJob[] }>(
        `/api/v1/queue${statusFilter ? `?status=${statusFilter}` : ''}`
      ),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Sending History</h1>
          <p className="text-sm text-slate-500">Audit trail of all email sending attempts</p>
        </div>
        <div className="flex gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
            <option value="pending">Pending</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <a
            href="/api/v1/history/export"
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            <Download className="w-4 h-4" /> Export CSV
          </a>
        </div>
      </div>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
            <tr>
              <th className="px-5 py-3 font-medium">Account</th>
              <th className="px-5 py-3 font-medium">Recipient</th>
              <th className="px-5 py-3 font-medium">Subject</th>
              <th className="px-5 py-3 font-medium">Status</th>
              <th className="px-5 py-3 font-medium">Gmail ID / Error</th>
              <th className="px-5 py-3 font-medium">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {!data?.jobs.length ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-slate-500">No history records.</td>
              </tr>
            ) : (
              data.jobs.map((j) => (
                <tr key={j.id}>
                  <td className="px-5 py-3">{j.account_email || '—'}</td>
                  <td className="px-5 py-3">{j.to_email}</td>
                  <td className="px-5 py-3 truncate max-w-xs">{j.subject}</td>
                  <td className="px-5 py-3"><StatusBadge status={j.status} /></td>
                  <td className="px-5 py-3 text-xs text-slate-500 truncate max-w-xs">
                    {j.gmail_message_id || j.last_error || '—'}
                  </td>
                  <td className="px-5 py-3 text-slate-500">{new Date(j.created_at).toLocaleString()}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
