import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Play, Search, Shuffle } from 'lucide-react';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { LibraryStats, Track } from '../types/musicotheque';

interface AllMusicViewProps {
  initialSearch?: string;
  stats: LibraryStats | null;
  refreshToken: number;
  currentTrackId: number | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, context: Track[]) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean) => void;
  onToggleFavorite: (track: Track) => void;
  onAddToQueue: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onError: (msg: string) => void;
}

const PAGE_SIZE = 50;

export function AllMusicView({
  initialSearch = '',
  stats,
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: AllMusicViewProps) {
  const [search, setSearch] = useState(initialSearch);
  const [formatFilter, setFormatFilter] = useState('');
  const [availabilityFilter, setAvailabilityFilter] = useState('');
  const [sortBy, setSortBy] = useState('title');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [offset, setOffset] = useState(0);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSearch(initialSearch);
    setOffset(0);
  }, [initialSearch]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.getTracks({
          search: search.trim() || undefined,
          file_format: formatFilter || undefined,
          availability: availabilityFilter || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
          offset,
          limit: PAGE_SIZE,
        });
        if (!cancelled) {
          setTracks(res.items);
          setTotal(res.total);
        }
      } catch (err) {
        if (!cancelled) {
          onError(err instanceof Error ? err.message : 'Impossible de charger les morceaux.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [search, formatFilter, availabilityFilter, sortBy, sortDir, offset, refreshToken, onError]);

  const handleSort = (column: string) => {
    if (sortBy === column) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(column);
      setSortDir('asc');
    }
    setOffset(0);
  };

  const availableFormats = Object.keys(stats?.formats ?? {}).sort();
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            Toute la musique
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            {total} {total > 1 ? 'morceaux' : 'morceau'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={tracks.length === 0}
            onClick={() => onPlayAll(tracks, false)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold transition-colors disabled:opacity-40 whitespace-nowrap"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            Lire la liste
          </button>
          <button
            type="button"
            disabled={tracks.length === 0}
            onClick={() => onPlayAll(tracks, true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors disabled:opacity-40 whitespace-nowrap"
          >
            <Shuffle className="w-3.5 h-3.5" />
            Aléatoire
          </button>
        </div>
      </div>

      {/* Filters toolbar */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            placeholder="Filtrer titres, artistes, albums, genres…"
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] pl-8 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>

        <select
          value={formatFilter}
          onChange={(e) => {
            setFormatFilter(e.target.value);
            setOffset(0);
          }}
          aria-label="Filtrer par format"
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
        >
          <option value="">Tous les formats</option>
          {availableFormats.map((fmt) => (
            <option key={fmt} value={fmt}>
              {fmt.toUpperCase()}
            </option>
          ))}
        </select>

        <select
          value={availabilityFilter}
          onChange={(e) => {
            setAvailabilityFilter(e.target.value);
            setOffset(0);
          }}
          aria-label="Filtrer par disponibilité"
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
        >
          <option value="">Toutes disponibilités</option>
          <option value="present">Présents</option>
          <option value="missing">Fichiers absents</option>
          <option value="disconnected">Disques déconnectés</option>
          <option value="inaccessible">Inaccessibles</option>
        </select>
      </div>

      {loading ? (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] divide-y divide-slate-100 dark:divide-slate-800/60">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="h-11 px-4 flex items-center gap-4 animate-pulse">
              <div className="w-6 h-3 rounded bg-slate-200 dark:bg-slate-800" />
              <div className="w-48 h-3 rounded bg-slate-200 dark:bg-slate-800" />
              <div className="w-32 h-3 rounded bg-slate-200 dark:bg-slate-800 hidden md:block" />
              <div className="ml-auto w-12 h-3 rounded bg-slate-200 dark:bg-slate-800" />
            </div>
          ))}
        </div>
      ) : (
        <TrackTable
          tracks={tracks}
          currentTrackId={currentTrackId}
          isPlaying={isPlaying}
          sortBy={sortBy}
          sortDir={sortDir}
          onSort={handleSort}
          onPlayTrack={onPlayTrack}
          onToggleFavorite={onToggleFavorite}
          onAddToQueue={onAddToQueue}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
        />
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span className="tabular-nums">
            Page {currentPage} sur {pageCount} ({total} résultats)
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              Précédent
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
            >
              Suivant
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
