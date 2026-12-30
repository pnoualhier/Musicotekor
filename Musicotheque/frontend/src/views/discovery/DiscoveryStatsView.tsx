import { useCallback, useEffect, useState } from 'react';
import { BarChart3, RefreshCw } from 'lucide-react';
import { discoveryApi } from '../../services/discoveryApi';
import type { DiscoveryPeriod, DiscoveryStatsResponse } from '../../types/discovery';
import { formatFileSize, formatTotalDuration } from '../../utils/format';

interface DiscoveryStatsViewProps {
  refreshToken: number;
  onError: (msg: string) => void;
}

const PERIODS: Array<{ id: DiscoveryPeriod; label: string }> = [
  { id: 'day', label: '24 h' },
  { id: 'week', label: '7 jours' },
  { id: 'month', label: '30 jours' },
  { id: 'year', label: '1 an' },
  { id: 'all', label: 'Tout' },
];

function BarList({
  title,
  items,
  emptyLabel,
}: {
  title: string;
  items: Array<{ key: string | number; label: string; sub?: string; value: number; display: string }>;
  emptyLabel: string;
}) {
  const maxVal = Math.max(1, ...items.map((i) => i.value));
  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
      {items.length === 0 ? (
        <p className="text-xs text-slate-500 dark:text-slate-400 py-4">{emptyLabel}</p>
      ) : (
        <div className="space-y-2.5">
          {items.map((item) => (
            <div key={item.key} className="space-y-1">
              <div className="flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <span className="font-medium text-slate-800 dark:text-slate-200 truncate block">
                    {item.label}
                  </span>
                  {item.sub && (
                    <span className="text-[11px] text-slate-500 truncate block">{item.sub}</span>
                  )}
                </div>
                <span className="text-slate-500 dark:text-slate-400 tabular-nums shrink-0">
                  {item.display}
                </span>
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div
                  className="h-full rounded-full bg-teal-500 transition-all"
                  style={{ width: `${Math.max(4, (item.value / maxVal) * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function DiscoveryStatsView({ refreshToken, onError }: DiscoveryStatsViewProps) {
  const [period, setPeriod] = useState<DiscoveryPeriod>('all');
  const [data, setData] = useState<DiscoveryStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(
    async (p: DiscoveryPeriod, refresh = false) => {
      setLoading(true);
      try {
        setData(await discoveryApi.getStats(p, refresh));
      } catch (err) {
        onError(err instanceof Error ? err.message : 'Erreur chargement statistiques');
      } finally {
        setLoading(false);
      }
    },
    [onError]
  );

  useEffect(() => {
    load(period, false);
  }, [period, refreshToken, load]);

  const g = data?.general;
  const d = data?.discovery;
  const l = data?.listening;
  const maxActivity = Math.max(1, ...(l?.activity.map((a) => a.listened_seconds) ?? [1]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Statistiques musicales
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Calculées exclusivement à partir de votre bibliothèque locale et des écoutes significatives non exclues.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131720] p-0.5">
            {PERIODS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setPeriod(p.id)}
                className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                  period === p.id
                    ? 'bg-teal-600 text-white'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => load(period, true)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Recalculer
          </button>
        </div>
      </div>

      {!data || !g || !d || !l ? (
        <div className="py-12 text-center text-sm text-slate-500">Chargement des statistiques…</div>
      ) : (
        <>
          {/* General KPIs */}
          <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4">
              <div className="text-[11px] uppercase tracking-wide text-slate-500">Bibliothèque</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
                {g.total_tracks}
              </div>
              <div className="text-xs text-slate-500 tabular-nums">
                {g.total_artists} artistes · {g.total_albums} albums
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4">
              <div className="text-[11px] uppercase tracking-wide text-slate-500">Durée totale / Taille</div>
              <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
                {formatTotalDuration(g.total_duration_seconds)}
              </div>
              <div className="text-xs text-slate-500 tabular-nums">
                {formatFileSize(g.total_size_bytes)} · {g.total_genres} genres
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4">
              <div className="text-[11px] uppercase tracking-wide text-slate-500">Temps écouté</div>
              <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
                {formatTotalDuration(g.total_listened_seconds)}
              </div>
              <div className="text-xs text-slate-500 tabular-nums">
                {g.significant_sessions} session{g.significant_sessions > 1 ? 's' : ''}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4">
              <div className="text-[11px] uppercase tracking-wide text-slate-500">Couverture explorée</div>
              <div className="mt-1 text-2xl font-bold text-teal-600 dark:text-teal-400 tabular-nums">
                {d.explored_percentage}%
              </div>
              <div className="mt-2 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-teal-500" style={{ width: `${Math.min(100, d.explored_percentage)}%` }} />
              </div>
              <div className="mt-1 text-[11px] text-slate-500 tabular-nums">
                {d.unexplored_tracks} titres restants · {d.unexplored_artists} artistes
              </div>
            </div>
          </section>

          {/* Activity chart */}
          <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
            <div className="flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-teal-600 dark:text-teal-400" />
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Activité d’écoute
              </h3>
            </div>
            {l.activity.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400 py-6 text-center">
                Aucune écoute significative enregistrée sur cette période.
              </p>
            ) : (
              <div className="flex items-end gap-2 h-36 pt-2 overflow-x-auto">
                {l.activity.map((b) => {
                  const pct = Math.max(6, (b.listened_seconds / maxActivity) * 100);
                  return (
                    <div key={b.bucket} className="flex flex-col items-center justify-end gap-1 min-w-[44px] h-full">
                      <span className="text-[10px] text-slate-400 tabular-nums">{b.plays}</span>
                      <div
                        className="w-7 rounded-t-md bg-teal-500/85 hover:bg-teal-500 transition-colors"
                        style={{ height: `${pct}%` }}
                        title={`${b.bucket} — ${formatTotalDuration(b.listened_seconds)} (${b.plays} écoute${b.plays > 1 ? 's' : ''})`}
                      />
                      <span className="text-[10px] text-slate-500 tabular-nums whitespace-nowrap">
                        {b.bucket.slice(-5)}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Top rankings */}
          <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <BarList
              title="Artistes les plus écoutés"
              items={l.top_artists.map((a) => ({
                key: a.id,
                label: a.name,
                value: a.plays,
                display: `${a.plays} · ${formatTotalDuration(a.listened_seconds)}`,
              }))}
              emptyLabel="Aucune donnée artiste sur la période."
            />
            <BarList
              title="Titres les plus écoutés"
              items={l.top_tracks.map((t) => ({
                key: t.id,
                label: t.title,
                sub: t.artist || undefined,
                value: t.plays,
                display: `${t.plays} écoute${t.plays > 1 ? 's' : ''}`,
              }))}
              emptyLabel="Aucune donnée piste sur la période."
            />
            <BarList
              title="Albums les plus écoutés"
              items={l.top_albums.map((a) => ({
                key: a.id,
                label: a.title,
                sub: a.artist || undefined,
                value: a.plays,
                display: `${a.plays} écoute${a.plays > 1 ? 's' : ''}`,
              }))}
              emptyLabel="Aucune donnée album sur la période."
            />
            <BarList
              title="Genres écoutés"
              items={l.top_genres.map((gn) => ({
                key: gn.name,
                label: gn.name,
                value: gn.plays,
                display: `${gn.plays} écoute${gn.plays > 1 ? 's' : ''}`,
              }))}
              emptyLabel="Aucun genre écouté sur la période."
            />
            <BarList
              title="Décennies dans la bibliothèque"
              items={d.library_decades.map((dec) => ({
                key: dec.decade,
                label: `Années ${dec.decade.replace('s', '')}`,
                value: dec.track_count,
                display: `${dec.track_count} titre${dec.track_count > 1 ? 's' : ''}`,
              }))}
              emptyLabel="Aucune année renseignée dans les tags."
            />
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Exploration récente (30 jours)
              </h3>
              <div className="text-sm text-slate-700 dark:text-slate-300 tabular-nums">
                <strong>{d.recently_discovered_tracks}</strong> morceau{d.recently_discovered_tracks > 1 ? 'x' : ''} écouté{d.recently_discovered_tracks > 1 ? 's' : ''}
              </div>
              {d.recent_styles_explored.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {d.recent_styles_explored.map((st) => (
                    <span
                      key={st}
                      className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-xs text-slate-700 dark:text-slate-300"
                    >
                      {st}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500">Aucun style exploré récemment.</p>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
