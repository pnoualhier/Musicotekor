import { tr, isPlural } from '../../i18n';
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { BarChart3, RefreshCw } from 'lucide-react';
import { ActivityChart } from '../../components/ActivityChart';
import { secondaryButtonClass } from '../../components/Dialog';
import { ExportLinks } from '../../components/ExportLinks';
import { PeriodPicker, periodProblem } from '../../components/PeriodPicker';
import { discoveryApi } from '../../services/discoveryApi';
import type { DiscoveryStatsResponse, PeriodChoice } from '../../types/discovery';
import { formatFileSize, formatNumber, formatTotalDuration, percent } from '../../utils/format';

interface DiscoveryStatsViewProps {
  refreshToken: number;
  listenToken: number;
  onOpenLocalArtist: (artistId: number) => void;
  onOpenLocalAlbum: (albumId: number) => void;
  onError: (msg: string) => void;
}

const card = 'rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4';
const muted = 'text-xs text-slate-600 dark:text-slate-400';
const plural = (n: number, one: string, many: string) => `${formatNumber(n)} ${isPlural(n) ? many : one}`;

interface BarItem {
  key: string | number;
  label: string;
  sub?: string;
  value: number;
  display: string;
  open?: () => void;
}

function BarList({ title, items, emptyLabel, note }: { title: string; items: BarItem[]; emptyLabel: string; note?: string }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <section aria-label={title} className={`${card} space-y-3`}>
      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
      {items.length === 0 ? (
        <p className={`${muted} py-4`}>{emptyLabel}</p>
      ) : (
        <ol className="space-y-2.5">
          {items.map((item) => (
            <li key={item.key} className="space-y-1">
              <div className="flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  {item.open ? (
                    <button type="button" onClick={item.open} className="block max-w-full truncate text-left font-medium text-slate-800 dark:text-slate-200 hover:underline">
                      {item.label}
                    </button>
                  ) : (
                    <span className="block truncate font-medium text-slate-800 dark:text-slate-200">{item.label}</span>
                  )}
                  {item.sub && <span className="block truncate text-[11px] text-slate-600 dark:text-slate-400">{item.sub}</span>}
                </div>
                <span className="shrink-0 tabular-nums text-slate-600 dark:text-slate-400">{item.display}</span>
              </div>
              <div className="h-1.5" aria-hidden="true">
                {item.value > 0 && <div className="h-full min-w-0.5 rounded-r bg-(--chart-fill)" style={{ width: `${(item.value / max) * 100}%` }} />}
              </div>
            </li>
          ))}
        </ol>
      )}
      {note && <p className={muted}>{note}</p>}
    </section>
  );
}

function Tile({ label, value, children }: { label: string; value: string; children: ReactNode }) {
  return (
    <div className={card}>
      <div className={muted}>{label}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">{value}</div>
      <div className={muted}>{children}</div>
    </div>
  );
}

export function DiscoveryStatsView({ refreshToken, listenToken, onOpenLocalArtist, onOpenLocalAlbum, onError }: DiscoveryStatsViewProps) {
  const [choice, setChoice] = useState<PeriodChoice>({ period: 'month' });
  const [data, setData] = useState<DiscoveryStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const latest = useRef(0);

  const load = useCallback(
    async (refresh = false) => {
      if (periodProblem(choice)) return;
      const ticket = ++latest.current;
      setLoading(true);
      try {
        const result = await discoveryApi.getStats(choice, refresh);
        if (ticket === latest.current) setData(result);
      } catch (err) {
        if (ticket === latest.current) onError(err instanceof Error ? err.message : tr('Erreur chargement statistiques'));
      } finally {
        if (ticket === latest.current) setLoading(false);
      }
    },
    [choice, onError]
  );
  useEffect(() => {
    void load();
  }, [load, refreshToken, listenToken]);

  const g = data?.general;
  const l = data?.listening;
  const d = data?.discovery;
  const p = data?.personal;
  const listens = (n: number) => plural(n, tr('écoute'), tr('écoutes'));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{tr('Statistiques musicales')}</h2>
        <p className={muted}>{tr('Une écoute compte à partir de 30 secondes ou de la moitié du morceau. Tout est calculé sur cet ordinateur.')}</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PeriodPicker value={choice} onChange={setChoice} />
        <div className="flex flex-wrap items-center gap-2">
          <ExportLinks what={tr('les statistiques')} href={(format) => discoveryApi.statsExportUrl(choice, format)} disabled={periodProblem(choice) !== null} />
          <button type="button" onClick={() => load(true)} className={secondaryButtonClass}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />{' '}{tr('Recalculer')}</button>
        </div>
      </div>

      {!g || !l || !d || !p ? (
        <div className={`py-12 text-center ${muted}`}>{loading ? tr('Chargement des statistiques…') : tr('Statistiques indisponibles.')}</div>
      ) : g.total_tracks === 0 ? (
        <div className={`${card} py-12 text-center space-y-1`}>
          <p className="text-sm text-slate-800 dark:text-slate-200">{tr('Votre bibliothèque est vide.')}</p>
          <p className={muted}>{tr('Ajoutez un dossier de musique dans les Paramètres ; vos statistiques apparaîtront au fil de vos écoutes.')}</p>
        </div>
      ) : (
        <div className={`space-y-6 transition-opacity ${loading ? 'opacity-60' : ''}`} aria-busy={loading}>
          <section aria-label={tr('En bref')} className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Tile label={tr('Temps d’écoute')} value={formatTotalDuration(g.total_listened_seconds)}>{listens(g.significant_sessions)}</Tile>
            <Tile label={tr('Morceaux écoutés')} value={formatNumber(l.distinct_tracks)}>{tr('dont {replayed_tracks} plus d’une fois', { replayed_tracks: formatNumber(l.replayed_tracks) })}</Tile>
            <Tile label={tr('Nouvelles découvertes')} value={formatNumber(l.new_tracks)}>{tr('écoutés pour la première fois')}</Tile>
            <Tile label={tr('Bibliothèque déjà écoutée')} value={percent(d.explored_percentage)}>{tr('depuis le début · {unexplored_tracks}', { unexplored_tracks: plural(d.unexplored_tracks, tr('morceau à découvrir'), tr('morceaux à découvrir')) })}</Tile>
          </section>

          <section aria-label={tr('Évolution des écoutes')} className={`${card} space-y-3`}>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
              <BarChart3 className="w-4 h-4 text-teal-700 dark:text-teal-400" aria-hidden="true" />{' '}{tr('Évolution du temps d’écoute')}</h3>
            {l.activity.unit === null ? (
              <p className={`${muted} py-6 text-center`}>{tr('Aucune écoute comptée sur cette période.')}</p>
            ) : (
              <ActivityChart key={`${data.period}-${data.start}-${data.end}`} unit={l.activity.unit} items={l.activity.items} />
            )}
          </section>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <BarList
              title={tr('Artistes les plus écoutés')} emptyLabel={tr('Aucun artiste écouté sur la période.')}
              items={l.top_artists.map((a) => ({
                key: a.id, label: a.name, sub: formatTotalDuration(a.listened_seconds), value: a.plays, display: listens(a.plays), open: () => onOpenLocalArtist(a.id),
              }))}
            />
            <BarList
              title={tr('Morceaux les plus réécoutés')} emptyLabel={tr('Aucun morceau écouté plus d’une fois sur la période.')}
              items={l.top_tracks.filter((t) => t.plays > 1).map((t) => ({ key: t.id, label: t.title, sub: t.artist || undefined, value: t.plays, display: listens(t.plays) }))}
            />
            <BarList
              title={tr('Albums les plus écoutés')} emptyLabel={tr('Aucun album écouté sur la période.')}
              items={l.top_albums.map((a) => ({
                key: a.id, label: a.title, sub: a.artist || undefined, value: a.plays, display: listens(a.plays), open: () => onOpenLocalAlbum(a.id),
              }))}
            />
            <BarList
              title={tr('Genres écoutés')} emptyLabel={tr('Aucun genre écouté sur la période.')}
              items={l.top_genres.map((x) => ({ key: x.name, label: x.name, value: x.plays, display: listens(x.plays) }))}
            />
            <BarList
              title={tr('Décennies écoutées')} emptyLabel={tr('Aucune année connue pour les morceaux écoutés.')}
              items={l.top_decades.map((x) => ({
                key: x.decade, label: tr('Années {v}', { v: x.decade.replace('s', '') }), sub: tr('{library_tracks} dans la bibliothèque', { library_tracks: plural(x.library_tracks, tr('morceau'), tr('morceaux')) }), value: x.plays, display: listens(x.plays),
              }))}
            />
            <BarList
              title={tr('Mes notes')} emptyLabel={tr('Vous n’avez encore noté aucun morceau.')}
              note={p.rated_tracks ? tr('Moyenne : {average_rating} sur 5 · {unrated_tracks}', { average_rating: formatNumber(p.average_rating ?? 0), unrated_tracks: plural(p.unrated_tracks, tr('morceau sans note'), tr('morceaux sans note')) }) : undefined}
              items={p.rated_tracks ? p.ratings.map((r) => ({
                key: r.rating, label: plural(r.rating, tr('étoile'), tr('étoiles')), value: r.track_count, display: plural(r.track_count, tr('morceau'), tr('morceaux')),
              })) : []}
            />
            {p.top_tags.length > 0 && (
              <BarList
                title={tr('Mes tags')} emptyLabel=""
                items={p.top_tags.map((t) => ({ key: t.name, label: t.name, value: t.track_count, display: plural(t.track_count, tr('morceau'), tr('morceaux')) }))}
              />
            )}
            <section aria-label={tr('Bibliothèque')} className={`${card} space-y-2 text-xs text-slate-700 dark:text-slate-300`}>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Bibliothèque')}</h3>
              <p>{plural(g.total_tracks, tr('morceau'), tr('morceaux'))} · {plural(g.total_artists, tr('artiste'), tr('artistes'))} · {plural(g.total_albums, tr('album'), tr('albums'))} · {plural(g.total_genres, tr('genre'), tr('genres'))}</p>
              <p>{tr('{total_duration_seconds} de musique · {total_size_bytes}', { total_duration_seconds: formatTotalDuration(g.total_duration_seconds), total_size_bytes: formatFileSize(g.total_size_bytes) })}</p>
              <p>{tr('Jamais écoutés : {unexplored_artists}, {unexplored_albums}', { unexplored_artists: plural(d.unexplored_artists, tr('artiste'), tr('artistes')), unexplored_albums: plural(d.unexplored_albums, tr('album'), tr('albums')) })}</p>
              {d.recent_styles_explored.length > 0 && <p>{tr('Styles écoutés ces 30 derniers jours : {v}', { v: d.recent_styles_explored.join(', ') })}</p>}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
