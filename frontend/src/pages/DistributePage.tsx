import { useState } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { Send, CheckCircle2, ArrowRight } from 'lucide-react';
import { api } from '../lib/api';
import { CsvImportMapper } from '../components/CsvImportMapper';

interface DryRunResult {
  total_recipients: number;
  eligible_accounts: string[];
  assignments: Record<string, number>;
}

export function DistributePage() {
  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [emailsText, setEmailsText] = useState('');
  const [showMapper, setShowMapper] = useState(false);
  const [importSummary, setImportSummary] = useState('');
  const [filterCol, setFilterCol] = useState('first_name');
  const [filterOp, setFilterOp] = useState('is_not_empty');
  const [filterVal, setFilterVal] = useState('');
  const [templatesList, setTemplatesList] = useState<Array<{ subject: string; body_text: string }>>([
    { subject: '', body_text: '' },
  ]);
  const [delaySeconds, setDelaySeconds] = useState(60);
  const [testEmail, setTestEmail] = useState('');
  const [testStatus, setTestStatus] = useState('');
  const [mode, setMode] = useState<'auto' | 'manual'>('auto');
  const [accountId, setAccountId] = useState('');
  const [dryRun, setDryRun] = useState<DryRunResult | null>(null);
  const [error, setError] = useState('');

  const { data: accData } = useQuery({
    queryKey: ['accounts'],
    queryFn: () =>
      api.get<{ accounts: Array<{ id: number; email: string; connection_status: string; is_enabled: boolean }> }>(
        '/api/v1/accounts'
      ),
  });

  const { data: tplData } = useQuery({
    queryKey: ['templates'],
    queryFn: () =>
      api.get<{ templates: Array<{ id: number; name: string; subject: string; body_text: string | null }> }>(
        '/api/v1/templates'
      ),
  });

  const loadFilteredContacts = async (payload: Record<string, string>, label: string) => {
    setError('');
    try {
      const res = await api.post<{ count: number; emails: string[] }>('/api/v1/contacts/filter', payload);
      setEmailsText(res.emails.join('\n'));
      setImportSummary(`Loaded ${res.count} contacts (${label}).`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to filter contacts');
    }
  };

  const parsedEmails = Array.from(
    new Set(
      emailsText
        .split(/[\n,;]+/)
        .map((s) => s.trim().toLowerCase())
        .filter(Boolean)
    )
  );

  const reviewMutation = useMutation({
    mutationFn: () =>
      api.post<DryRunResult>('/api/v1/campaigns/distribute', {
        emails: parsedEmails,
        templates: templatesList,
        delay_seconds: delaySeconds,
        assignment_mode: mode,
        account_id: mode === 'manual' && accountId ? Number(accountId) : undefined,
        dry_run: true,
      }),
    onSuccess: (res) => {
      setError('');
      setDryRun(res);
      setStep(3);
    },
    onError: (err: unknown) => setError(err instanceof Error ? err.message : 'Review failed'),
  });

  const sendMutation = useMutation({
    mutationFn: () =>
      api.post('/api/v1/campaigns/distribute', {
        emails: parsedEmails,
        templates: templatesList,
        delay_seconds: delaySeconds,
        assignment_mode: mode,
        account_id: mode === 'manual' && accountId ? Number(accountId) : undefined,
        dry_run: false,
      }),
    onSuccess: () => {
      setError('');
      setStep(4);
    },
    onError: (err: unknown) => setError(err instanceof Error ? err.message : 'Failed to start sending'),
  });

  const sendTestMutation = useMutation({
    mutationFn: () =>
      api.post('/api/v1/messages/test', {
        to_email: testEmail,
        subject: templatesList[0]?.subject || '',
        body_text: templatesList[0]?.body_text || '',
        account_id: mode === 'manual' && accountId ? Number(accountId) : undefined,
      }),
    onSuccess: () => {
      setError('');
      setTestStatus(`Test email queued for ${testEmail}!`);
    },
    onError: (err: unknown) => {
      setTestStatus('');
      setError(err instanceof Error ? err.message : 'Test send failed');
    },
  });

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold">Send Blast (Automatic Distribution)</h1>
        <p className="text-sm text-slate-500">
          Import recipients → Write one email → Review account assignments → Start sending
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/50 text-red-700 dark:text-red-300 text-sm">
          {error}
        </div>
      )}

      {step === 1 && (
        <div className="space-y-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">1. Import or Paste Recipients</h2>
              <button
                onClick={() => setShowMapper(v => !v)}
                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm"
              >
                {showMapper ? 'Hide CSV Mapper' : '⬆ Import CSV with Mapper'}
              </button>
            </div>

            {/* CSV column mapper — smart importer for messy CSVs */}
            {showMapper && (
              <CsvImportMapper
                onImported={(res) => {
                  const imported = res.emails ?? [];
                  if (imported.length > 0) {
                    setEmailsText((prev) => {
                      const existing = prev.trim();
                      return existing ? `${existing}\n${imported.join('\n')}` : imported.join('\n');
                    });
                  }
                  setImportSummary(`Imported ${res.created} contacts (${res.duplicates} duplicates skipped, ${imported.length} valid emails loaded).`);
                  setShowMapper(false);
                }}
              />
            )}

            {importSummary && (
              <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 text-sm">
                {importSummary}
              </div>
            )}

            {/* Segment & Column Filter */}
            <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/50 space-y-2.5">
              <div className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                Or select saved contacts by segment / column:
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => loadFilteredContacts({ preset: 'named' }, 'Group A: Named Contacts')}
                  className="px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                >
                  Group A: Named Contacts
                </button>
                <button
                  type="button"
                  onClick={() => loadFilteredContacts({ preset: 'generic' }, 'Group B: Generic Inboxes')}
                  className="px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                >
                  Group B: Generic Inboxes
                </button>
                <button
                  type="button"
                  onClick={() => loadFilteredContacts({ preset: 'specialized' }, 'Group C: Specialized / Centers')}
                  className="px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                >
                  Group C: Specialized / Centers
                </button>
              </div>
              <div className="flex flex-wrap gap-2 items-center pt-1">
                <select
                  value={filterCol}
                  onChange={(e) => setFilterCol(e.target.value)}
                  className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                >
                  <option value="first_name">First Name</option>
                  <option value="last_name">Last Name</option>
                  <option value="company">Company</option>
                  <option value="email">Email</option>
                </select>
                <select
                  value={filterOp}
                  onChange={(e) => setFilterOp(e.target.value)}
                  className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                >
                  <option value="is_not_empty">is not empty</option>
                  <option value="is_empty">is empty</option>
                  <option value="contains">contains</option>
                  <option value="starts_with">starts with</option>
                </select>
                {(filterOp === 'contains' || filterOp === 'starts_with') && (
                  <input
                    type="text"
                    value={filterVal}
                    onChange={(e) => setFilterVal(e.target.value)}
                    placeholder="Value..."
                    className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs w-36"
                  />
                )}
                <button
                  type="button"
                  onClick={() =>
                    loadFilteredContacts(
                      { column: filterCol, operator: filterOp, value: filterVal },
                      `${filterCol} ${filterOp}${filterVal ? ` "${filterVal}"` : ''}`
                    )
                  }
                  className="px-2.5 py-1 rounded bg-slate-800 dark:bg-slate-700 text-white text-xs font-medium hover:bg-slate-700"
                >
                  Apply Filter
                </button>
              </div>
            </div>

            <textarea
              rows={6}
              value={emailsText}
              onChange={(e) => setEmailsText(e.target.value)}
              placeholder="Paste email addresses (one per line or comma-separated)..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm font-mono"
            />

            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-500">{parsedEmails.length} unique recipients</span>
              <button
                disabled={parsedEmails.length === 0}
                onClick={() => setStep(2)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium disabled:opacity-50"
              >
                Next: Write Email <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4">
          <h2 className="font-semibold">2. Write Email & Choose Distribution</h2>
          <div>
            <label className="block text-sm font-medium mb-1">Sender Distribution</label>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as 'auto' | 'manual')}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value="auto">Automatic Distribution (across all connected accounts)</option>
              <option value="manual">Specific Gmail Account</option>
            </select>
          </div>

          {mode === 'manual' && (
            <div>
              <label className="block text-sm font-medium mb-1">Select Account</label>
              <select
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="">Choose account...</option>
                {accData?.accounts
                  .filter((a) => a.connection_status === 'connected' && a.is_enabled)
                  .map((a) => (
                    <option key={a.id} value={a.id}>{a.email}</option>
                  ))}
              </select>
            </div>
          )}

          <div>
            <label className="block text-sm font-medium mb-1">Anti-Spam Sending Delay (between each email)</label>
            <select
              value={delaySeconds}
              onChange={(e) => setDelaySeconds(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value={0}>No delay (send immediately)</option>
              <option value={30}>30 seconds between emails</option>
              <option value={60}>1 minute between emails (recommended)</option>
              <option value={120}>2 minutes between emails</option>
              <option value={300}>5 minutes between emails</option>
              <option value={600}>10 minutes between emails</option>
            </select>
          </div>

          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <label className="block text-sm font-semibold">
                Email Templates ({templatesList.length} variation{templatesList.length > 1 ? 's' : ''} — rotated automatically)
              </label>
              <button
                type="button"
                onClick={() => setTemplatesList((prev) => [...prev, { subject: '', body_text: '' }])}
                className="px-3 py-1 rounded-lg border border-blue-300 dark:border-blue-800 text-blue-600 dark:text-blue-400 text-xs font-medium hover:bg-blue-50 dark:hover:bg-blue-950/40"
              >
                + Add Template Variation
              </button>
            </div>

            {templatesList.map((tplItem, idx) => (
              <div key={idx} className="p-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/40 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                    Template #{idx + 1}
                  </span>
                  <div className="flex items-center gap-2">
                    {tplData && tplData.templates.length > 0 && (
                      <select
                        defaultValue=""
                        onChange={(e) => {
                          const found = tplData.templates.find((t) => String(t.id) === e.target.value);
                          if (found) {
                            setTemplatesList((prev) =>
                              prev.map((item, i) =>
                                i === idx ? { subject: found.subject, body_text: found.body_text || '' } : item
                              )
                            );
                          }
                        }}
                        className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                      >
                        <option value="">Load saved template...</option>
                        {tplData.templates.map((t) => (
                          <option key={t.id} value={t.id}>{t.name}</option>
                        ))}
                      </select>
                    )}
                    {templatesList.length > 1 && (
                      <button
                        type="button"
                        onClick={() => setTemplatesList((prev) => prev.filter((_, i) => i !== idx))}
                        className="text-xs text-red-500 hover:underline"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1">Subject *</label>
                  <input
                    value={tplItem.subject}
                    onChange={(e) =>
                      setTemplatesList((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, subject: e.target.value } : item))
                      )
                    }
                    placeholder="Hello!"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
                  />
                </div>

                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                    <label className="block text-xs font-medium">Email Body *</label>
                    <div className="flex flex-wrap gap-1">
                      {['first_name', 'last_name', 'company', 'salutation', 'email'].map((v) => (
                        <button
                          key={v}
                          type="button"
                          onClick={() =>
                            setTemplatesList((prev) =>
                              prev.map((item, i) =>
                                i === idx ? { ...item, body_text: `${item.body_text}{{${v}}}` } : item
                              )
                            )
                          }
                          className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-blue-100 dark:hover:bg-blue-900/40 text-[11px] font-mono text-slate-700 dark:text-slate-300"
                        >
                          + {`{{${v}}}`}
                        </button>
                      ))}
                    </div>
                  </div>
                  <textarea
                    rows={5}
                    value={tplItem.body_text}
                    onChange={(e) =>
                      setTemplatesList((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, body_text: e.target.value } : item))
                      )
                    }
                    placeholder="Write your message..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
                  />
                </div>
              </div>
            ))}
          </div>

          {/* Send Test Email */}
          <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/40 space-y-2">
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Send a Test Email (checks spam score & variable rendering before blasting)
            </label>
            <div className="flex gap-2">
              <input
                type="email"
                value={testEmail}
                onChange={(e) => setTestEmail(e.target.value)}
                placeholder="your-test-inbox@gmail.com"
                className="flex-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              />
              <button
                type="button"
                disabled={!testEmail || !templatesList[0]?.subject || !templatesList[0]?.body_text || sendTestMutation.isPending}
                onClick={() => sendTestMutation.mutate()}
                className="px-3 py-1.5 rounded-lg bg-slate-800 dark:bg-slate-700 hover:bg-slate-700 text-white text-xs font-medium disabled:opacity-50"
              >
                {sendTestMutation.isPending ? 'Sending...' : 'Send Test'}
              </button>
            </div>
            {testStatus && <p className="text-xs text-emerald-600 dark:text-emerald-400">{testStatus}</p>}
          </div>

          <div className="flex justify-between">
            <button
              onClick={() => setStep(1)}
              className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-sm"
            >
              Back
            </button>
            <button
              disabled={templatesList.some((t) => !t.subject.trim() || !t.body_text.trim()) || reviewMutation.isPending}
              onClick={() => reviewMutation.mutate()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium disabled:opacity-50"
            >
              Review Assignments <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {step === 3 && dryRun && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4">
          <h2 className="font-semibold">3. Review & Confirm</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Ready to queue <strong>{dryRun.total_recipients}</strong> individual emails across{' '}
            <strong>{dryRun.eligible_accounts.length}</strong> account(s):
          </p>
          <div className="divide-y divide-slate-200 dark:divide-slate-800 text-sm border rounded-lg border-slate-200 dark:border-slate-800">
            {Object.entries(dryRun.assignments).map(([email, count]) => (
              <div key={email} className="px-4 py-2.5 flex justify-between">
                <span>{email}</span>
                <span className="font-medium">{count} emails</span>
              </div>
            ))}
          </div>
          <div className="flex justify-between">
            <button
              onClick={() => setStep(2)}
              className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-sm"
            >
              Back
            </button>
            <button
              disabled={sendMutation.isPending}
              onClick={() => sendMutation.mutate()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium"
            >
              <Send className="w-4 h-4" /> Confirm & Start Sending
            </button>
          </div>
        </div>
      )}

      {step === 4 && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 text-center space-y-3">
          <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
          <h2 className="text-lg font-semibold">Sending Started!</h2>
          <p className="text-sm text-slate-500">
            All {parsedEmails.length} individual jobs have been queued. Monitor progress in Sending Queue or History.
          </p>
        </div>
      )}
    </div>
  );
}
