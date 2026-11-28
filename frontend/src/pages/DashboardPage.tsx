import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Mail, Send, Clock, AlertCircle, Users, Megaphone, Plus } from 'lucide-react';
import { api } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';

interface StatsResponse {
  overview: {
    connected_accounts: number;
    emails_sent_today: number;
    emails_pending: number;
    emails_failed: number;
    scheduled_emails: number;
    total_recipients: number;
    active_campaigns: number;
  };
  recent_activity: Array<{
    id: number;
    account_email: string | null;
    to_email: string | null;
    subject: string | null;
    status: string;
    created_at: string;
  }>;
}

export function DashboardPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['statistics'],
    queryFn: () => api.get<StatsResponse>('/api/v1/statistics'),
  });

  const o = data?.overview;
  const cards = [
    { label: 'Connected Accounts', value: o?.connected_accounts ?? 0, icon: Mail },
    { label: 'Sent Today', value: o?.emails_sent_today ?? 0, icon: Send },
    { label: 'Pending Jobs', value: o?.emails_pending ?? 0, icon: Clock },
    { label: 'Failed Jobs', value: o?.emails_failed ?? 0, icon: AlertCircle },
    { label: 'Total Recipients', value: o?.total_recipients ?? 0, icon: Users },
    { label: 'Active Campaigns', value: o?.active_campaigns ?? 0, icon: Megaphone },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Dashboard</h1>
          <p className="text-sm text-slate-500">Overview of your Gmail accounts and sending activity</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/accounts"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
          >
            <Plus className="w-4 h-4" /> Connect Gmail
          </Link>
          <Link
            to="/compose"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            Compose Email
          </Link>
          <Link
            to="/campaigns"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            Create Campaign
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map(({ label, value, icon: Icon }) => (
          <div
            key={label}
            className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 flex items-center justify-between"
          >
            <div>
              <p className="text-sm text-slate-500">{label}</p>
              <p className="text-2xl font-semibold mt-1">{isLoading ? '—' : value}</p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-blue-50 dark:bg-blue-950/60 text-blue-600 dark:text-blue-400 flex items-center justify-center">
              <Icon className="w-5 h-5" />
            </div>
          </div>
        ))}
      </div>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <h2 className="font-semibold">Recent Activity</h2>
          <Link to="/history" className="text-sm text-blue-600 hover:underline">
            View all
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Account</th>
                <th className="px-5 py-3 font-medium">Recipient</th>
                <th className="px-5 py-3 font-medium">Subject</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {!data?.recent_activity?.length ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">
                    No sending activity yet.
                  </td>
                </tr>
              ) : (
                data.recent_activity.map((item) => (
                  <tr key={item.id}>
                    <td className="px-5 py-3">{item.account_email || 'Auto'}</td>
                    <td className="px-5 py-3">{item.to_email}</td>
                    <td className="px-5 py-3 truncate max-w-xs">{item.subject}</td>
                    <td className="px-5 py-3">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {new Date(item.created_at).toLocaleString()}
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
