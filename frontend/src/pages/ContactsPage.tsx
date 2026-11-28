import { useState, type FormEvent } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Download, Plus, Search, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import { CsvImportMapper } from '../components/CsvImportMapper';

interface Contact {
  id: number;
  email: string;
  first_name: string | null;
  last_name: string | null;
  company: string | null;
  consent_status: string;
  source: string;
}

export function ContactsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [email, setEmail] = useState('');
  const [firstName, setFirstName] = useState('');
  const [company, setCompany] = useState('');
  const [importMsg, setImportMsg] = useState('');
  const [showMapper, setShowMapper] = useState(false);

  const { data } = useQuery({
    queryKey: ['contacts', search],
    queryFn: () => api.get<{ contacts: Contact[] }>(`/api/v1/contacts?q=${encodeURIComponent(search)}`),
  });

  const addMutation = useMutation({
    mutationFn: () => api.post('/api/v1/contacts', { email, first_name: firstName, company }),
    onSuccess: () => {
      setEmail('');
      setFirstName('');
      setCompany('');
      qc.invalidateQueries({ queryKey: ['contacts'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => api.delete(`/api/v1/contacts/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['contacts'] }),
  });

  const deleteAllMutation = useMutation({
    mutationFn: () => api.post<{ status: string; count: number }>('/api/v1/contacts/delete-all'),
    onSuccess: (res) => {
      setImportMsg(`Deleted all ${res.count} contacts.`);
      qc.invalidateQueries({ queryKey: ['contacts'] });
    },
  });

  const handleDeleteAll = () => {
    if (window.confirm('Are you sure you want to delete all contacts? This action cannot be undone.')) {
      deleteAllMutation.mutate();
    }
  };

  const handleAdd = (e: FormEvent) => {
    e.preventDefault();
    addMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Contacts</h1>
          <p className="text-sm text-slate-500">Manage recipients, CSV imports, and consent status</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowMapper(v => !v)}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            {showMapper ? 'Hide CSV Importer' : '⬆ Import CSV'}
          </button>
          <a
            href="/api/v1/contacts/export"
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium"
          >
            <Download className="w-4 h-4" /> Export CSV
          </a>
          {Boolean(data?.contacts.length) && (
            <button
              onClick={handleDeleteAll}
              disabled={deleteAllMutation.isPending}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-red-300 dark:border-red-900/60 hover:bg-red-50 dark:hover:bg-red-950/40 text-red-600 text-sm font-medium disabled:opacity-50"
            >
              <Trash2 className="w-4 h-4" /> {deleteAllMutation.isPending ? 'Deleting…' : 'Delete All Contacts'}
            </button>
          )}
        </div>
      </div>

      {/* CSV column mapper — shown/hidden by button */}
      {showMapper && (
        <CsvImportMapper
          onImported={(res) => {
            setImportMsg(`Imported ${res.created} contacts (${res.duplicates} duplicates skipped).`);
            setShowMapper(false);
            qc.invalidateQueries({ queryKey: ['contacts'] });
          }}
        />
      )}

      {importMsg && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 text-sm">
          {importMsg}
        </div>
      )}

      <form
        onSubmit={handleAdd}
        className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex flex-wrap gap-3 items-end"
      >
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs font-medium mb-1">Email *</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="alice@example.com"
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <div className="w-44">
          <label className="block text-xs font-medium mb-1">First Name</label>
          <input
            type="text"
            value={firstName}
            onChange={(e) => setFirstName(e.target.value)}
            placeholder="Alice"
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <div className="w-44">
          <label className="block text-xs font-medium mb-1">Company</label>
          <input
            type="text"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder="Acme Inc."
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium"
        >
          <Plus className="w-4 h-4" /> Add Contact
        </button>
      </form>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800">
          <div className="relative max-w-sm">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search contacts..."
              className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            />
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Email</th>
                <th className="px-5 py-3 font-medium">Name</th>
                <th className="px-5 py-3 font-medium">Company</th>
                <th className="px-5 py-3 font-medium">Consent</th>
                <th className="px-5 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {!data?.contacts.length ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">No contacts found.</td>
                </tr>
              ) : (
                data.contacts.map((c) => (
                  <tr key={c.id}>
                    <td className="px-5 py-3 font-medium">{c.email}</td>
                    <td className="px-5 py-3">{[c.first_name, c.last_name].filter(Boolean).join(' ') || '—'}</td>
                    <td className="px-5 py-3">{c.company || '—'}</td>
                    <td className="px-5 py-3"><StatusBadge status={c.consent_status} /></td>
                    <td className="px-5 py-3 text-right">
                      <button
                        onClick={() => deleteMutation.mutate(c.id)}
                        className="p-1.5 rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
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
