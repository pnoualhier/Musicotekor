import { tr, trn } from '../i18n';
import { useState, type KeyboardEvent } from 'react';
import type { ActivityBucket, ActivityUnit } from '../types/discovery';
import { formatBucket, formatNumber, formatTotalDuration } from '../utils/format';

const STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200, 3000, 6000, 12000, 30000, 60000];

/** Round marks in minutes, then hours: at most four above zero. */
export function timeTicks(maxSeconds: number): number[] {
  const minutes = Math.max(1, maxSeconds / 60);
  const step = STEPS.find((s) => minutes / s <= 4) ?? Math.ceil(minutes / 4 / 60) * 60;
  return Array.from({ length: Math.ceil(minutes / step) + 1 }, (_, i) => i * step * 60);
}

const tickLabel = (seconds: number) => (seconds && seconds % 3600 === 0 ? `${formatNumber(seconds / 3600)} h` : formatTotalDuration(seconds));
const plays = (n: number) => trn(n, '{n} écoute', '{n} écoutes', { n: formatNumber(n) });

/** Listening time per hour, day, month or year. The same figures are given in a table below. */
export function ActivityChart({ unit, items }: { unit: ActivityUnit; items: ActivityBucket[] }) {
  const [active, setActive] = useState<number | null>(null);
  const ticks = timeTicks(Math.max(...items.map((b) => b.listened_seconds)));
  const top = ticks[ticks.length - 1];
  const every = Math.ceil(items.length / 8);
  const shown = active === null ? null : items[active];

  const onKeyDown = (event: KeyboardEvent) => {
    const from = active ?? (event.key === 'ArrowLeft' ? items.length : -1);
    const next = { ArrowRight: from + 1, ArrowLeft: from - 1, Home: 0, End: items.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setActive(Math.max(0, Math.min(items.length - 1, next)));
  };

  return (
    <div className="space-y-3">
      <div className="flex gap-2 text-[11px] text-slate-600 dark:text-slate-400 tabular-nums">
        <div className="relative w-14 h-40 shrink-0" aria-hidden="true">
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 translate-y-1/2 whitespace-nowrap" style={{ bottom: `${(t / top) * 100}%` }}>
              {tickLabel(t)}
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div
            role="group" tabIndex={0} aria-label={tr('Graphique du temps d’écoute. Flèches gauche et droite pour parcourir.')}
            onKeyDown={onKeyDown} onMouseLeave={() => setActive(null)} onBlur={() => setActive(null)}
            className="relative h-40 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            {ticks.map((t) => (
              <span
                key={t} aria-hidden="true" style={{ bottom: `${(t / top) * 100}%` }}
                className={`absolute inset-x-0 border-t ${t ? 'border-slate-200 dark:border-slate-800' : 'border-slate-400 dark:border-slate-600'}`}
              />
            ))}
            <div className="absolute inset-0 flex" aria-hidden="true">
              {items.map((b, i) => (
                <div key={b.bucket} data-bucket={b.bucket} onMouseEnter={() => setActive(i)} className={`flex-1 min-w-0 h-full flex items-end justify-center px-px ${i === active ? 'bg-slate-500/10' : ''}`}>
                  {b.listened_seconds > 0 && (
                    <div
                      className={`w-full max-w-6 rounded-t bg-(--chart-fill) ${i === active ? 'brightness-125' : ''}`}
                      style={{ height: `max(2px, ${(b.listened_seconds / top) * 100}%)` }}
                    />
                  )}
                </div>
              ))}
            </div>
            {shown && active !== null && (
              <div
                className={`pointer-events-none absolute top-0 z-10 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1.5 shadow-lg whitespace-nowrap ${active < items.length / 2 ? 'ml-3' : '-translate-x-full -ml-3'}`}
                style={{ left: `${((active + 0.5) / items.length) * 100}%` }}
              >
                <strong className="block text-xs text-slate-900 dark:text-slate-100">{formatTotalDuration(shown.listened_seconds)}</strong>
                {formatBucket(shown.bucket, unit, true)} · {plays(shown.plays)}
              </div>
            )}
          </div>
          <div className="relative h-4 mt-1" aria-hidden="true">
            {items.map((b, i) => i % every === 0 && (
              <span key={b.bucket} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${((i + 0.5) / items.length) * 100}%` }}>
                {formatBucket(b.bucket, unit)}
              </span>
            ))}
          </div>
          <p className="sr-only" aria-live="polite">
            {shown && `${formatBucket(shown.bucket, unit, true)} : ${formatTotalDuration(shown.listened_seconds)}, ${plays(shown.plays)}`}
          </p>
        </div>
      </div>
      <details className="text-xs text-slate-700 dark:text-slate-300">
        <summary className="cursor-pointer w-fit">{tr('Voir les chiffres')}</summary>
        <div className="mt-2 max-h-64 overflow-y-auto" tabIndex={0} role="region" aria-label={tr('Chiffres du graphique')}>
          <table className="w-full max-w-md text-left tabular-nums">
            <thead><tr><th className="py-1 font-medium">{tr('Période')}</th><th className="py-1 font-medium text-right">{tr('Temps')}</th><th className="py-1 font-medium text-right">{tr('Écoutes')}</th></tr></thead>
            <tbody>
              {items.filter((b) => b.plays > 0).map((b) => (
                <tr key={b.bucket} className="border-t border-slate-200 dark:border-slate-800">
                  <td className="py-1">{formatBucket(b.bucket, unit, true)}</td>
                  <td className="py-1 text-right">{formatTotalDuration(b.listened_seconds)}</td>
                  <td className="py-1 text-right">{formatNumber(b.plays)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
