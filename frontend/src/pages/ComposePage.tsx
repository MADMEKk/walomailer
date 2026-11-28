import { useState, type FormEvent } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { Send } from 'lucide-react';
import { api } from '../lib/api';

export function ComposePage() {
  const [accountId, setAccountId] = useState('');
  const [toEmail, setToEmail] = useState('');
  const [cc, setCc] = useState('');
  const [bcc, setBcc] = useState('');
  const [subject, setSubject] = useState('');
  const [bodyText, setBodyText] = useState('');
  const [bodyHtml, setBodyHtml] = useState('');
  const [feedback, setFeedback] = useState('');

  const { data: accData } = useQuery({
    queryKey: ['accounts'],
    queryFn: () => api.get<{ accounts: Array<{ id: number; email: string; connection_status: string }> }>('/api/v1/accounts'),
  });

  const sendMutation = useMutation({
    mutationFn: (asDraft: boolean) =>
      api.post('/api/v1/messages', {
        account_id: accountId ? Number(accountId) : undefined,
        to_email: toEmail,
        cc_emails: cc ? cc.split(',').map((s) => s.trim()) : [],
        bcc_emails: bcc ? bcc.split(',').map((s) => s.trim()) : [],
        subject,
        body_text: bodyText || undefined,
        body_html: bodyHtml || undefined,
        as_draft: asDraft,
      }),
    onSuccess: (_, asDraft) => {
      setFeedback(asDraft ? 'Saved as draft.' : 'Email queued for sending.');
      setToEmail('');
      setSubject('');
      setBodyText('');
      setBodyHtml('');
    },
    onError: (err: unknown) => {
      setFeedback(err instanceof Error ? err.message : 'Failed to queue email');
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendMutation.mutate(false);
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold">Compose Email</h1>
        <p className="text-sm text-slate-500">Send an individual email or save a draft</p>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300 text-sm">
          {feedback}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4"
      >
        <div>
          <label className="block text-sm font-medium mb-1">Sender Account</label>
          <select
            value={accountId}
            onChange={(e) => setAccountId(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          >
            <option value="">Auto-assign eligible account</option>
            {accData?.accounts
              .filter((a) => a.connection_status === 'connected')
              .map((a) => (
                <option key={a.id} value={a.id}>{a.email}</option>
              ))}
          </select>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="block text-sm font-medium mb-1">To *</label>
            <input
              type="email"
              required
              value={toEmail}
              onChange={(e) => setToEmail(e.target.value)}
              placeholder="recipient@example.com"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">CC</label>
            <input
              type="text"
              value={cc}
              onChange={(e) => setCc(e.target.value)}
              placeholder="a@example.com, b@example.com"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">BCC</label>
            <input
              type="text"
              value={bcc}
              onChange={(e) => setBcc(e.target.value)}
              placeholder="c@example.com"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">Subject *</label>
          <input
            type="text"
            required
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Email subject"
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">Plain Text Body</label>
          <textarea
            rows={5}
            value={bodyText}
            onChange={(e) => setBodyText(e.target.value)}
            placeholder="Write your message..."
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">HTML Body (optional)</label>
          <textarea
            rows={4}
            value={bodyHtml}
            onChange={(e) => setBodyHtml(e.target.value)}
            placeholder="<p>Hello!</p>"
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm font-mono"
          />
        </div>

        <div className="flex gap-3 pt-2">
          <button
            type="submit"
            disabled={sendMutation.isPending}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
          >
            <Send className="w-4 h-4" /> Send Now
          </button>
          <button
            type="button"
            onClick={() => sendMutation.mutate(true)}
            className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            Save Draft
          </button>
        </div>
      </form>
    </div>
  );
}
