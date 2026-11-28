import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { XCircle } from 'lucide-react';
import { api } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';

interface Job {
  id: number;
  job_uid: string;
  account_email: string | null;
  to_email: string | null;
  subject: string | null;
  status: string;
  scheduled_at: string;
  retry_count: number;
  last_error: string | null;
}

export function QueuePage() {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ['queue'],
    queryFn: () => api.get<{ jobs: Job[] }>('/api/v1/queue'),
    refetchInterval: 5000,
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => api.post(`/api/v1/queue/${id}/cancel`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['queue'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Sending Queue</h1>
        <p className="text-sm text-slate-500">Live view of pending, processing, and scheduled jobs</p>
      </div>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
            <tr>
              <th className="px-5 py-3 font-medium">Account</th>
              <th className="px-5 py-3 font-medium">Recipient</th>
              <th className="px-5 py-3 font-medium">Subject</th>
              <th className="px-5 py-3 font-medium">Status</th>
              <th className="px-5 py-3 font-medium">Retries</th>
              <th className="px-5 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {!data?.jobs.length ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-slate-500">Queue is empty.</td>
              </tr>
            ) : (
              data.jobs.map((j) => (
                <tr key={j.id}>
                  <td className="px-5 py-3">{j.account_email || 'Auto'}</td>
                  <td className="px-5 py-3">{j.to_email}</td>
                  <td className="px-5 py-3 truncate max-w-xs">{j.subject}</td>
                  <td className="px-5 py-3"><StatusBadge status={j.status} /></td>
                  <td className="px-5 py-3">{j.retry_count}</td>
                  <td className="px-5 py-3 text-right">
                    {['pending', 'paused'].includes(j.status) && (
                      <button
                        onClick={() => cancelMutation.mutate(j.id)}
                        className="p-1.5 rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
                        title="Cancel job"
                      >
                        <XCircle className="w-4 h-4" />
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
