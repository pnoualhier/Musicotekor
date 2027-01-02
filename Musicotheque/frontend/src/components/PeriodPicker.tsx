import { tr } from '../i18n';
import type { DiscoveryPeriod, PeriodChoice } from '../types/discovery';
import { localDay } from '../utils/format';

const PERIODS: Array<{ id: DiscoveryPeriod; label: string }> = [
  { id: 'day', label: '24 h' },
  { id: 'week', label: tr('7 jours') },
  { id: 'month', label: tr('30 jours') },
  { id: 'year', label: tr('12 mois') },
  { id: 'all', label: tr('Tout') },
  { id: 'custom', label: tr('Dates…') },
];

/** What the server would refuse: shown here instead of sending the request. */
export function periodProblem(value: PeriodChoice): string | null {
  if (value.period !== 'custom') return null;
  if (!value.start && !value.end) return tr('Indiquez au moins une date.');
  if (value.start && value.end && value.start > value.end) return tr('La date de début est après la date de fin.');
  return null;
}

/** One period for everything below it: same choices in the statistics and in the history. */
export function PeriodPicker({ value, onChange }: { value: PeriodChoice; onChange: (next: PeriodChoice) => void }) {
  const field = 'rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2 py-1 text-xs text-slate-900 dark:text-slate-100';
  const problem = periodProblem(value);
  const pick = (period: DiscoveryPeriod) => {
    if (period !== 'custom') return onChange({ period });
    const monthAgo = new Date();
    monthAgo.setDate(monthAgo.getDate() - 29);
    onChange({ period, start: value.start ?? localDay(monthAgo), end: value.end ?? localDay(new Date()) });
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label={tr('Période')} className="inline-flex flex-wrap rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131720] p-0.5">
        {PERIODS.map((p) => (
          <button
            key={p.id} type="button" aria-pressed={value.period === p.id} onClick={() => pick(p.id)}
            className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
              value.period === p.id
                ? 'bg-teal-700 text-white dark:bg-teal-500 dark:text-slate-950'
                : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            {p.label}
          </button>
        ))}
      </div>
      {value.period === 'custom' && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
          <label className="inline-flex items-center gap-1.5">{tr('Du')}<input type="date" className={field} value={value.start ?? ''} onChange={(e) => onChange({ ...value, start: e.target.value || undefined })} />
          </label>
          <label className="inline-flex items-center gap-1.5">{tr('au')}<input type="date" className={field} value={value.end ?? ''} onChange={(e) => onChange({ ...value, end: e.target.value || undefined })} />
          </label>
          {problem && <span role="alert" className="text-rose-700 dark:text-rose-400">{problem}</span>}
        </div>
      )}
    </div>
  );
}
