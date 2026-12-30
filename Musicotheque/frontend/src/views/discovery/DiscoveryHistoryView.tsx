import { useCallback, useEffect, useState } from 'react';
import {
  Eye,
  EyeOff,
  History,
  Play,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { discoveryApi } from '../../services/discoveryApi';
import type { DiscoveryPeriod, ListeningHistoryItem } from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { formatDateTime, formatDuration } from '../../utils/format';

interface DiscoveryHistoryViewProps {
  refreshToken: number;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

const STATUS_LABEL: Record<string, { text: string; cls: string }> = {
  completed: { text: 'Complète', cls: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' },
  interrupted: { text: 'Interrompue', cls: 'bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300' },
  skipped: { text: 'Passée', cls: 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400' },
};

export function DiscoveryHistoryView({
  refreshToken,
  onPlayTrack,
  onNotify,
  onError,
}: DiscoveryHistoryViewProps) {
  const [items, setItems] = useState<ListeningHistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [period, setPeriod] = useState<DiscoveryPeriod>('all');
  const [source, setSource] = useState('');
  const [significantOnly, setSignificantOnly] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await discoveryApi.getHistory({
        period,
        source: source || undefined,
        significant_only: significantOnly || undefined,
        limit: 100,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Erreur chargement historique');
    } finally {
      setLoading(false);
    }
  }, [onError, period, significantOnly, source]);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  const handleToggleExclude = async (entry: ListeningHistoryItem) => {
    try {
      const nextExcluded = !entry.excluded_from_stats;
      await discoveryApi.setHistoryExcluded(entry.id, nextExcluded);
      setItems((prev) =>
        prev.map((it) => (it.id === entry.id ? { ...it, excluded_from_stats: nextExcluded } : it))
      );
      onNotify('info', nextExcluded ? 'Entrée exclue des statistiques' : 'Entrée réintégrée aux statistiques');
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Mise à jour impossible');
    }
  };

  const handleDelete = async (entry: ListeningHistoryItem) => {
    try {
      await discoveryApi.deleteHistory(entry.id);
      setItems((prev) => prev.filter((it) => it.id !== entry.id));
      setTotal((t) => Math.max(0, t - 1));
      onNotify('info', 'Entrée supprimée de l’historique');
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Suppression impossible');
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Historique d’écoute
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            {total} session{total > 1 ? 's' : ''} enregistrée{total > 1 ? 's' : ''} localement. Seules les écoutes significatives (≥ 30 s ou ≥ 50 % du morceau) comptent dans les statistiques.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Actualiser
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={period}
          onChange={(e) => setPeriod(e.target.value as DiscoveryPeriod)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#131720] px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100"
        >
          <option value="all">Toute la période</option>
          <option value="day">Dernières 24 h</option>
          <option value="week">7 derniers jours</option>
          <option value="month">30 derniers jours</option>
          <option value="year">Dernière année</option>
        </select>

        <select
          value={source}
          onChange={(e) => setSource(e.target.value)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#131720] px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100"
        >
          <option value="">Toutes les sources</option>
          <option value="library">Bibliothèque</option>
          <option value="radio">Radio</option>
          <option value="smart_playlist">Playlist intelligente</option>
          <option value="recommendation">Recommandation</option>
          <option value="culture_discovery">Culture</option>
          <option value="discovery_home">Accueil Discovery</option>
        </select>

        <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={significantOnly}
            onChange={(e) => setSignificantOnly(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 text-teal-600"
          />
          Écoutes significatives uniquement
        </label>
      </div>

      {/* Table */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] overflow-x-auto">
        {items.length === 0 ? (
          <div className="py-12 text-center space-y-2">
            <History className="w-7 h-7 mx-auto text-slate-400" />
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Aucune entrée d’historique ne correspond aux filtres.
            </p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-[11px] uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 font-semibold">Date</th>
                <th className="px-4 py-3 font-semibold">Titre</th>
                <th className="px-4 py-3 font-semibold">Source</th>
                <th className="px-4 py-3 font-semibold">Écouté</th>
                <th className="px-4 py-3 font-semibold">Statut</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {items.map((entry) => {
                const st = STATUS_LABEL[entry.status] || STATUS_LABEL.interrupted;
                return (
                  <tr
                    key={entry.id}
                    className={`hover:bg-slate-50 dark:hover:bg-slate-800/40 ${
                      entry.excluded_from_stats ? 'opacity-60' : ''
                    }`}
                  >
                    <td className="px-4 py-2.5 text-slate-500 tabular-nums whitespace-nowrap">
                      {formatDateTime(entry.started_at)}
                    </td>
                    <td className="px-4 py-2.5">
                      {entry.track ? (
                        <div>
                          <div className="font-medium text-slate-900 dark:text-slate-100">
                            {entry.track.title}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {entry.track.artist || 'Artiste inconnu'}
                          </div>
                        </div>
                      ) : (
                        <span className="text-slate-400">Piste #{entry.track_id}</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">{entry.source}</td>
                    <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300 tabular-nums whitespace-nowrap">
                      {formatDuration(entry.listened_seconds)} / {formatDuration(entry.duration_seconds)}
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className={`px-2 py-0.5 rounded font-medium ${st.cls}`}>{st.text}</span>
                      {entry.is_significant && (
                        <span className="ml-1.5 text-[10px] text-teal-600 dark:text-teal-400 font-medium">
                          Comptée
                        </span>
                      )}
                      {entry.excluded_from_stats && (
                        <span className="ml-1.5 text-[10px] text-rose-500 font-medium">
                          Exclue
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        {entry.track && (
                          <button
                            type="button"
                            onClick={() => onPlayTrack(entry.track!, [entry.track!], 'history')}
                            className="p-1.5 rounded-md text-slate-500 hover:text-teal-600 hover:bg-teal-50 dark:hover:bg-teal-500/10"
                            title="Réécouter"
                          >
                            <Play className="w-3.5 h-3.5 fill-current" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleToggleExclude(entry)}
                          className="p-1.5 rounded-md text-slate-500 hover:text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-500/10"
                          title={entry.excluded_from_stats ? 'Inclure dans les statistiques' : 'Exclure des statistiques'}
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
                          className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/10"
                          title="Supprimer cette entrée"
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
    </div>
  );
}
