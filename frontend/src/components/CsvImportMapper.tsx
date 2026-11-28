/**
 * CsvImportMapper – multi-step CSV import with advanced column mapping.
 *
 * Supports:
 *  - Multiple CSV columns mapped to one app field
 *  - Fallback vs Combine mode per field
 *  - Smart Lead & German Clinic/Doctor Cleaner
 *  - Delete/clear all column mappings
 *  - Skip rows without email toggle
 *  - Ignore unmapped columns toggle
 */
import { useState, useCallback, type ChangeEvent } from 'react';
import { Upload, ArrowRight, CheckCircle, AlertCircle, X, Trash2, RotateCcw, Sparkles } from 'lucide-react';
import { api } from '../lib/api';

const APP_FIELDS: { key: string; label: string; required: boolean; hint: string }[] = [
  { key: 'email',      label: 'Email',      required: true,  hint: 'Checks columns in order, picks first valid email' },
  { key: 'first_name', label: 'First Name', required: false, hint: 'Doctor or contact first name' },
  { key: 'last_name',  label: 'Last Name',  required: false, hint: 'Doctor or contact last name' },
  { key: 'company',    label: 'Company',    required: false, hint: 'Clinic, Practice, or Company name' },
];

type Mapping = Record<string, string[]>; // appField -> array of csvColumns
type FieldMode = 'fallback' | 'combine';

interface ParseHeadersResponse {
  headers: string[];
  sample_rows: Record<string, string>[];
}

interface ImportResult {
  created: number;
  duplicates: number;
  skipped_no_email?: number;
  errors: string[];
  emails?: string[];
}

interface Props {
  onImported: (result: ImportResult) => void;
  groupId?: number | null;
}

type Step = 'upload' | 'map' | 'preview' | 'done';

export function CsvImportMapper({ onImported, groupId }: Props) {
  const [step, setStep] = useState<Step>('upload');
  const [headers, setHeaders] = useState<string[]>([]);
  const [sampleRows, setSampleRows] = useState<Record<string, string>[]>([]);
  const [mapping, setMapping] = useState<Mapping>({ email: [], first_name: [], last_name: [], company: [] });
  const [columnModes, setColumnModes] = useState<Record<string, FieldMode>>({
    email: 'fallback',
    first_name: 'fallback',
    last_name: 'fallback',
    company: 'combine',
  });
  const [smartClean, setSmartClean] = useState(true);
  const [skipMissingEmail, setSkipMissingEmail] = useState(true);
  const [ignoreUnmapped, setIgnoreUnmapped] = useState(true);
  const [csvText, setCsvText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<ImportResult | null>(null);

  const autoDetect = useCallback((detectedHeaders: string[]) => {
    const autoMap: Mapping = { email: [], first_name: [], last_name: [], company: [] };
    for (const field of APP_FIELDS) {
      const exact = detectedHeaders.find(h => h.trim().toLowerCase() === field.key);
      const alias = detectedHeaders.find(h => h.toLowerCase().includes(field.key));
      const chosen = exact ?? alias;
      if (chosen) autoMap[field.key] = [chosen];
    }
    return autoMap;
  }, []);

  const handleFileChange = useCallback(async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    setLoading(true);
    try {
      const text = await file.text();
      setCsvText(text);
      const res = await api.post<ParseHeadersResponse>('/api/v1/contacts/parse-headers', { csv: text });
      setHeaders(res.headers);
      setSampleRows(res.sample_rows);
      setMapping(autoDetect(res.headers));
      setStep('map');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to parse CSV');
    } finally {
      setLoading(false);
    }
  }, [autoDetect]);

  const addColumnToField = (appField: string, csvCol: string) => {
    if (!csvCol) return;
    setMapping(prev => {
      const current = prev[appField] ?? [];
      if (current.includes(csvCol)) return prev;
      return { ...prev, [appField]: [...current, csvCol] };
    });
  };

  const removeColumnFromField = (appField: string, csvCol: string) => {
    setMapping(prev => ({
      ...prev,
      [appField]: (prev[appField] ?? []).filter(c => c !== csvCol),
    }));
  };

  const clearAllColumns = () => {
    setMapping({ email: [], first_name: [], last_name: [], company: [] });
  };

  const canProceedFromMap = (mapping['email'] ?? []).length > 0;

  const getComputedRowValue = (row: Record<string, string>, fieldKey: string) => {
    const cols = mapping[fieldKey] ?? [];
    if (cols.length === 0) return '';
    const mode = columnModes[fieldKey] ?? (fieldKey === 'email' ? 'fallback' : 'combine');

    if (mode === 'fallback') {
      for (const col of cols) {
        const val = row[col]?.trim();
        if (val) return val;
      }
      return '';
    }

    // Combine mode with substring deduplication
    const seen: string[] = [];
    for (const col of cols) {
      const val = row[col]?.trim();
      if (!val) continue;
      const valLow = val.toLowerCase();
      if (!seen.some(s => s.toLowerCase() === valLow || s.toLowerCase().includes(valLow))) {
        seen.push(val);
      }
    }
    return seen.join(' ');
  };

  const handleImport = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.post<ImportResult>('/api/v1/contacts/import', {
        csv: csvText,
        column_mapping: mapping,
        column_modes: columnModes,
        smart_clean: smartClean,
        skip_missing_email: skipMissingEmail,
        ignore_unmapped: ignoreUnmapped,
        group_id: groupId ?? null,
      });
      setResult(res);
      setStep('done');
      onImported(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Import failed');
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setStep('upload');
    setHeaders([]);
    setSampleRows([]);
    setMapping({ email: [], first_name: [], last_name: [], company: [] });
    setCsvText('');
    setError('');
    setResult(null);
  };

  return (
    <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-5">
      {/* Progress header */}
      <div className="flex items-center gap-2 text-xs font-medium">
        {(['upload', 'map', 'preview', 'done'] as Step[]).map((s, i, arr) => (
          <span key={s} className="flex items-center gap-2">
            <span
              className={`px-2.5 py-0.5 rounded-full ${
                step === s
                  ? 'bg-blue-600 text-white'
                  : i < arr.indexOf(step)
                  ? 'bg-emerald-100 dark:bg-emerald-900 text-emerald-700 dark:text-emerald-300'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-500'
              }`}
            >
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </span>
            {i < arr.length - 1 && <ArrowRight className="w-3 h-3 text-slate-400" />}
          </span>
        ))}
      </div>

      {error && (
        <div className="flex items-start gap-2 p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-sm">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
          {error}
        </div>
      )}

      {/* ── Step 1: Upload ── */}
      {step === 'upload' && (
        <label className="flex flex-col items-center justify-center gap-3 border-2 border-dashed border-slate-300 dark:border-slate-700 rounded-xl p-10 cursor-pointer hover:border-blue-400 transition-colors">
          <Upload className="w-8 h-8 text-slate-400" />
          <span className="text-sm font-medium text-slate-600 dark:text-slate-300">
            {loading ? 'Parsing…' : 'Click to upload a CSV file'}
          </span>
          <span className="text-xs text-slate-400">Map multiple columns, deduplicate doctor names, and clean clinics</span>
          <input type="file" accept=".csv,.txt" className="hidden" onChange={handleFileChange} disabled={loading} />
        </label>
      )}

      {/* ── Step 2: Map columns ── */}
      {step === 'map' && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3">
            <div>
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                Found {headers.length} CSV columns
              </p>
              <p className="text-xs text-slate-500">
                Configure fallback priority or combine columns for each recipient field.
              </p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setMapping(autoDetect(headers))}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Auto-Detect
              </button>
              <button
                type="button"
                onClick={clearAllColumns}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-red-300 dark:border-red-800/60 hover:bg-red-50 dark:hover:bg-red-950/40 text-red-600 text-xs font-medium"
              >
                <Trash2 className="w-3.5 h-3.5" /> Clear All Columns
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {APP_FIELDS.map(field => {
              const selectedCols = mapping[field.key] ?? [];
              const mode = columnModes[field.key] ?? 'fallback';
              return (
                <div key={field.key} className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/50 space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold">
                      {field.label} {field.required && <span className="text-red-500">*</span>}
                    </label>
                    {/* Fallback vs Combine mode switcher */}
                    {selectedCols.length > 1 && (
                      <div className="flex items-center rounded border border-slate-300 dark:border-slate-700 p-0.5 text-[10px]">
                        <button
                          type="button"
                          onClick={() => setColumnModes(prev => ({ ...prev, [field.key]: 'fallback' }))}
                          className={`px-1.5 py-0.5 rounded ${mode === 'fallback' ? 'bg-blue-600 text-white font-medium' : 'text-slate-500'}`}
                          title="Fallback: picks the first column that has a value"
                        >
                          Fallback
                        </button>
                        <button
                          type="button"
                          onClick={() => setColumnModes(prev => ({ ...prev, [field.key]: 'combine' }))}
                          className={`px-1.5 py-0.5 rounded ${mode === 'combine' ? 'bg-blue-600 text-white font-medium' : 'text-slate-500'}`}
                          title="Combine: joins non-empty columns with spaces"
                        >
                          Combine
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Chips for mapped columns */}
                  <div className="flex flex-wrap gap-1.5 min-h-[30px] p-1.5 bg-white dark:bg-slate-900 rounded border border-slate-200 dark:border-slate-800 items-center">
                    {selectedCols.length === 0 ? (
                      <span className="text-xs text-slate-400 italic">No column mapped</span>
                    ) : (
                      selectedCols.map(col => (
                        <span
                          key={col}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300 text-xs font-medium border border-blue-200 dark:border-blue-900"
                        >
                          <span className="truncate max-w-[150px]">{col}</span>
                          <button
                            type="button"
                            onClick={() => removeColumnFromField(field.key, col)}
                            className="text-blue-500 hover:text-red-500 font-bold ml-0.5"
                          >
                            ×
                          </button>
                        </span>
                      ))
                    )}
                  </div>

                  {/* Add column dropdown */}
                  <div className="flex gap-2">
                    <select
                      value=""
                      onChange={e => addColumnToField(field.key, e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
                    >
                      <option value="">+ Add CSV Column...</option>
                      {headers.map(h => (
                        <option key={h} value={h} disabled={selectedCols.includes(h)}>
                          {h} {selectedCols.includes(h) ? '(already mapped)' : ''}
                        </option>
                      ))}
                    </select>
                    {selectedCols.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setMapping(prev => ({ ...prev, [field.key]: [] }))}
                        className="px-2 py-1 text-xs text-slate-400 hover:text-red-500"
                        title="Clear field"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Options: Smart Clean, Skip empty email, Ignore unmapped */}
          <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/40 space-y-2.5">
            <label className="flex items-start gap-2.5 cursor-pointer text-xs font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={smartClean}
                onChange={e => setSmartClean(e.target.checked)}
                className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <div>
                <span className="flex items-center gap-1 font-semibold text-blue-700 dark:text-blue-300">
                  <Sparkles className="w-3.5 h-3.5" /> Smart Lead Cleaner (German Clinic & Doctor Specialist)
                </span>
                <span className="text-[11px] text-slate-500 block">
                  Removes duplicate repeated phrases (e.g. "Dr. Pollinger Dr. Pollinger"), moves clinics (Praxis, Klinik) to Company, splits first/last names, and generates clean email salutations.
                </span>
              </div>
            </label>

            <label className="flex items-center gap-2.5 cursor-pointer text-xs font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={skipMissingEmail}
                onChange={e => setSkipMissingEmail(e.target.checked)}
                className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <span>Skip all rows without an email address (silently ignore without errors)</span>
            </label>

            <label className="flex items-center gap-2.5 cursor-pointer text-xs font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={ignoreUnmapped}
                onChange={e => setIgnoreUnmapped(e.target.checked)}
                className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <span>Ignore unmapped columns (prevents saving hundreds of extra CSV columns into the database)</span>
            </label>
          </div>

          {/* Action buttons */}
          <div className="flex gap-3 justify-end pt-2">
            <button onClick={reset} className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-sm">
              Cancel
            </button>
            <button
              onClick={() => setStep('preview')}
              disabled={!canProceedFromMap}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white text-sm font-medium inline-flex items-center gap-2"
            >
              Preview import <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* ── Step 3: Preview ── */}
      {step === 'preview' && (
        <div className="space-y-4">
          <p className="text-sm text-slate-500">
            Preview of first {sampleRows.length} rows with column mappings, fallback/combine modes, and smart cleaning applied.
          </p>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
            <table className="text-sm w-full">
              <thead className="bg-slate-50 dark:bg-slate-800 text-slate-500">
                <tr>
                  {APP_FIELDS.map(f => (
                    <th key={f.key} className="px-4 py-2 text-left font-medium">{f.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {sampleRows.map((row, i) => (
                  <tr key={i}>
                    {APP_FIELDS.map(f => {
                      const val = getComputedRowValue(row, f.key);
                      return (
                        <td key={f.key} className="px-4 py-2 truncate max-w-[200px]">
                          {val || <span className="text-slate-400 italic">—</span>}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex gap-3 justify-end">
            <button onClick={() => setStep('map')} className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-sm">
              ← Back
            </button>
            <button
              onClick={handleImport}
              disabled={loading}
              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white text-sm font-medium inline-flex items-center gap-2"
            >
              {loading ? 'Importing…' : 'Confirm & Import'}
            </button>
          </div>
        </div>
      )}

      {/* ── Step 4: Done ── */}
      {step === 'done' && result && (
        <div className="space-y-4">
          <div className="flex items-center gap-3 p-4 rounded-lg bg-emerald-50 dark:bg-emerald-950/40">
            <CheckCircle className="w-6 h-6 text-emerald-600 shrink-0" />
            <div>
              <p className="font-medium text-emerald-800 dark:text-emerald-200">
                Import complete — {result.created} contacts added
              </p>
              <p className="text-sm text-emerald-700 dark:text-emerald-300">
                {result.duplicates} duplicates skipped · {result.skipped_no_email ?? 0} rows without email skipped · {result.errors.length} error(s)
              </p>
            </div>
          </div>

          {result.errors.length > 0 && (
            <details className="text-xs text-slate-500">
              <summary className="cursor-pointer font-medium">Show {result.errors.length} error(s)</summary>
              <ul className="mt-2 space-y-0.5 list-disc pl-5">
                {result.errors.slice(0, 20).map((e, i) => <li key={i}>{e}</li>)}
                {result.errors.length > 20 && <li>…and {result.errors.length - 20} more</li>}
              </ul>
            </details>
          )}

          <button
            onClick={reset}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-sm"
          >
            <X className="w-4 h-4" /> Import another file
          </button>
        </div>
      )}
    </div>
  );
}
