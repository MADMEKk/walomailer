import { useState, useEffect, type FormEvent } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { Save } from 'lucide-react';
import { api } from '../lib/api';

export function SettingsPage() {
  const [dailyTarget, setDailyTarget] = useState('10');
  const [minDelay, setMinDelay] = useState('5');
  const [timezone, setTimezone] = useState('UTC');
  const [saved, setSaved] = useState(false);

  const { data } = useQuery({
    queryKey: ['settings'],
    queryFn: () =>
      api.get<{ default_daily_target: string; default_min_delay: string; app_timezone: string }>(
        '/api/auth/settings'
      ),
  });

  useEffect(() => {
    if (data) {
      setDailyTarget(data.default_daily_target);
      setMinDelay(data.default_min_delay);
      setTimezone(data.app_timezone);
    }
  }, [data]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.put('/api/auth/settings', {
        default_daily_target: dailyTarget,
        default_min_delay: minDelay,
        app_timezone: timezone,
      }),
    onSuccess: () => setSaved(true),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setSaved(false);
    saveMutation.mutate();
  };

  return (
    <div className="space-y-6 max-w-xl">
      <div>
        <h1 className="text-2xl font-semibold">Settings</h1>
        <p className="text-sm text-slate-500">Global application defaults for sending & scheduling</p>
      </div>

      {saved && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 text-sm">
          Settings saved.
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4"
      >
        <div>
          <label className="block text-sm font-medium mb-1">Default Daily Target per Account</label>
          <input
            type="number"
            min={1}
            value={dailyTarget}
            onChange={(e) => setDailyTarget(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Default Minimum Delay (seconds)</label>
          <input
            type="number"
            min={1}
            value={minDelay}
            onChange={(e) => setMinDelay(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Application Timezone</label>
          <input
            type="text"
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
        >
          <Save className="w-4 h-4" /> Save Settings
        </button>
      </form>
    </div>
  );
}
