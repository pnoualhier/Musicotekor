import { tr, trn } from '../../i18n';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  Eye,
  EyeOff,
  History,
  Play,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { discoveryApi } from '../../services/discoveryApi';
import { secondaryButtonClass } from '../../components/Dialog';
import { ExportLinks } from '../../components/ExportLinks';
import { PeriodPicker, periodProblem } from '../../components/PeriodPicker';
import { TrackDetailsDialog } from '../../components/TrackDetailsDialog';
import type { HistoryFilters, HistorySort, ListeningHistoryItem, PeriodChoice } from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { formatDateTime, formatDuration, formatNumber } from '../../utils/format';

interface DiscoveryHistoryViewProps {
  refreshToken: number;
  listenToken: number;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

const STATUS_LABEL: Record<string, { text: string; cls: string }> = {
  completed: { text: tr('Complète'), cls: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' },
  interrupted: { text: tr('Interrompue'), cls: 'bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300' },
  skipped: { text: tr('Passée'), cls: 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400' },
};

const PAGE = 50;
const SOURCES: Record<string, string> = {
  library: tr('Bibliothèque'),
  radio: tr('Radio'),
  smart_playlist: tr('Playlist intelligente'),
  recommendation: tr('Recommandation'),
  culture_discovery: tr('Culture'),
  discovery_home: tr('Accueil Discovery'),
  history: tr('Historique'),
};
const selectClass =
  'rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#131720] px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100';

export function DiscoveryHistoryView({
  refreshToken,
  listenToken,
  onPlayTrack,
  onNotify,
  onError,
}: DiscoveryHistoryViewProps) {
  const [items, setItems] = useState<ListeningHistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [when, setWhen] = useState<PeriodChoice>({ period: 'all' });
  const [typed, setTyped] = useState('');
  const [search, setSearch] = useState('');
  const [source, setSource] = useState('');
  const [status, setStatus] = useState('');
  const [significantOnly, setSignificantOnly] = useState(false);
  const [sortBy, setSortBy] = useState<HistorySort>('started_at');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [details, setDetails] = useState<Track | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(typed.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [typed]);

  const filters = useMemo<HistoryFilters>(
    () => ({
      ...when, search: search || undefined, source: source || undefined, status: status || undefined,
      significant_only: significantOnly || undefined,
    }),
    [when, search, source, status, significantOnly]
  );
  useEffect(() => setOffset(0), [filters, sortBy, sortDir]);

  const load = useCallback(async () => {
    if (periodProblem(filters)) return;
    const ticket = ++latest.current;
    setLoading(true);
    try {
      const res = await discoveryApi.getHistory({ ...filters, sort_by: sortBy, sort_dir: sortDir, offset, limit: PAGE });
      if (ticket !== latest.current) return;
      setItems(res.items);
      setTotal(res.total);
      // The last line of the last page was deleted: show the page before.
      if (res.items.length === 0 && offset > 0) setOffset(Math.max(0, Math.ceil(res.total / PAGE) - 1) * PAGE);
    } catch (err) {
      if (ticket === latest.current) onError(err instanceof Error ? err.message : tr('Erreur chargement historique'));
    } finally {
      if (ticket === latest.current) setLoading(false);
    }
  }, [onError, filters, sortBy, sortDir, offset]);

  useEffect(() => {
    void load();
  }, [load, refreshToken, listenToken]);

  const sort = (column: HistorySort) => {
    if (column === sortBy) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else {
      setSortBy(column);
      setSortDir(column === 'started_at' || column === 'listened_seconds' ? 'desc' : 'asc');
    }
  };
  const header = (column: HistorySort, label: string) => (
    <th className="px-4 py-3 font-semibold" aria-sort={sortBy === column ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button type="button" onClick={() => sort(column)} className="inline-flex items-center gap-1 hover:underline">
        {label}
        {sortBy === column && (sortDir === 'asc' ? <ArrowUp className="w-3 h-3" aria-hidden="true" /> : <ArrowDown className="w-3 h-3" aria-hidden="true" />)}
      </button>
    </th>
  );

  const handleToggleExclude = async (entry: ListeningHistoryItem) => {
    try {
      const nextExcluded = !entry.excluded_from_stats;
      await discoveryApi.setHistoryExcluded(entry.id, nextExcluded);
      setItems((prev) =>
        prev.map((it) => (it.id === entry.id ? { ...it, excluded_from_stats: nextExcluded } : it))
      );
      onNotify('info', nextExcluded ? tr('Entrée exclue des statistiques') : tr('Entrée réintégrée aux statistiques'));
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Mise à jour impossible'));
    }
  };

  const handleDelete = async (entry: ListeningHistoryItem) => {
    try {
      await discoveryApi.deleteHistory(entry.id);
      void load();
      onNotify('info', tr('Entrée supprimée de l’historique'));
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Suppression impossible'));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{tr('Historique d’écoute')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">{trn(total, '{total} lecture. Une écoute compte dans les statistiques à partir de 30 secondes ou de la moitié du morceau.', '{total} lectures. Une écoute compte dans les statistiques à partir de 30 secondes ou de la moitié du morceau.', { total: formatNumber(total) })}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ExportLinks what={tr('l’historique affiché')} href={(format) => discoveryApi.historyExportUrl(filters, format)} disabled={periodProblem(filters) !== null} />
          <button type="button" onClick={load} className={secondaryButtonClass}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />{' '}{tr('Actualiser')}</button>
        </div>
      </div>

      <PeriodPicker value={when} onChange={setWhen} />
      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search" aria-label={tr('Rechercher dans l’historique')} placeholder={tr('Titre, artiste ou album')} value={typed} maxLength={200}
          onChange={(e) => setTyped(e.target.value)} className={`${selectClass} w-56`}
        />
        <select aria-label={tr('Source')} value={source} onChange={(e) => setSource(e.target.value)} className={selectClass}>
          <option value="">{tr('Toutes les sources')}</option>
          {Object.entries(SOURCES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
        <select aria-label={tr('Statut')} value={status} onChange={(e) => setStatus(e.target.value)} className={selectClass}>
          <option value="">{tr('Tous les statuts')}</option>
          {Object.entries(STATUS_LABEL).map(([id, { text }]) => <option key={id} value={id}>{text}</option>)}
        </select>
        <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
          <input type="checkbox" checked={significantOnly} onChange={(e) => setSignificantOnly(e.target.checked)} className="accent-teal-600" />{tr('Écoutes comptées seulement')}</label>
      </div>

      {/* Table */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] overflow-x-auto">
        {items.length === 0 ? (
          <div className="py-12 text-center space-y-2">
            <History className="w-7 h-7 mx-auto text-slate-400" />
            <p className="text-sm text-slate-600 dark:text-slate-400">{tr('Aucune entrée d’historique ne correspond aux filtres.')}</p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400">
              <tr>
                {header('started_at', tr('Date'))}
                {header('title', tr('Titre'))}
                {header('artist', tr('Artiste'))}
                {header('source', tr('Source'))}
                {header('listened_seconds', tr('Écouté'))}
                <th className="px-4 py-3 font-semibold">{tr('Statut')}</th>
                <th className="px-4 py-3 font-semibold text-right">{tr('Actions')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {items.map((entry) => {
                const st = STATUS_LABEL[entry.status] || STATUS_LABEL.interrupted;
                return (
                  <tr
                    key={entry.id}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40"
                  >
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-400 tabular-nums whitespace-nowrap">
                      {formatDateTime(entry.started_at)}
                    </td>
                    <td className="px-4 py-2.5">
                      <button
                        type="button" disabled={!entry.track} onClick={() => setDetails(entry.track)} title={tr('Voir les détails du morceau')}
                        className="text-left font-medium text-slate-900 dark:text-slate-100 hover:underline"
                      >
                        {entry.track?.title ?? tr('Piste n° {track_id}', { track_id: entry.track_id })}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-400">{entry.track?.artist || tr('Artiste inconnu')}</td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-400 whitespace-nowrap">{SOURCES[entry.source] ?? entry.source}</td>
                    <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300 tabular-nums whitespace-nowrap">
                      {formatDuration(entry.listened_seconds)} / {formatDuration(entry.duration_seconds)}
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className={`px-2 py-0.5 rounded font-medium ${st.cls}`}>{st.text}</span>
                      {entry.is_significant && !entry.excluded_from_stats && (
                        <span className="ml-1.5 text-[11px] text-teal-700 dark:text-teal-400 font-medium">{tr('Comptée')}</span>
                      )}
                      {entry.excluded_from_stats && (
                        <span className="ml-1.5 text-[11px] text-rose-700 dark:text-rose-400 font-medium">{tr('Exclue')}</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        {entry.track && (
                          <button
                            type="button"
                            onClick={() => onPlayTrack(entry.track!, [entry.track!], 'history')}
                            className="p-1.5 rounded-md text-slate-500 hover:text-teal-600 hover:bg-teal-50 dark:hover:bg-teal-500/10"
                            title={tr('Réécouter')}
                            aria-label={tr('Réécouter : {title}', { title: entry.track?.title ?? entry.track_id })}
                          >
                            <Play className="w-3.5 h-3.5 fill-current" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleToggleExclude(entry)}
                          className="computer-only p-1.5 rounded-md text-slate-500 hover:text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-500/10"
                          title={entry.excluded_from_stats ? tr('Inclure dans les statistiques') : tr('Exclure des statistiques')}
                        >
                          {entry.excluded_from_stats ? (
                            <Eye className="w-3.5 h-3.5" />
                          ) : (
                            <EyeOff className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(entry)}
                          className="computer-only p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/10"
                          title={tr('Supprimer cette entrée')}
                            aria-label={tr('Supprimer cette entrée : {title}', { title: entry.track?.title ?? entry.track_id })}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
      {total > PAGE && (
        <nav aria-label={tr('Pages de l’historique')} className="flex items-center justify-end gap-3 text-xs text-slate-700 dark:text-slate-300 tabular-nums">
          <span>{tr('{v} à {v2} sur {total}', { v: formatNumber(offset + 1), v2: formatNumber(Math.min(offset + PAGE, total)), total: formatNumber(total) })}</span>
          <button type="button" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)} className={secondaryButtonClass}>{tr('Précédent')}</button>
          <button type="button" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)} className={secondaryButtonClass}>{tr('Suivant')}</button>
        </nav>
      )}
      {details && <TrackDetailsDialog track={details} onClose={() => setDetails(null)} />}
    </div>
  );
}
