import { tr, trn } from '../i18n';
import { useEffect, useMemo, useState } from 'react';
import { Play, Search, Shuffle, SlidersHorizontal } from 'lucide-react';
import { discoveryApi } from '../services/discoveryApi';
import { TrackTable } from '../components/TrackTable';
import type { LibraryStats, Track } from '../types/musicotheque';
import { useTrackActions } from '../utils/trackActions';
import { useTrackList } from '../utils/trackList';

interface AllMusicViewProps {
  initialSearch?: string;
  stats: LibraryStats | null;
  refreshToken: number;
  currentTrackId: number | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, context: Track[]) => void;
  onToggleFavorite: (track: Track) => void;
  onAddToQueue: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onEditMetadata?: (track: Track) => void;
  onError: (msg: string) => void;
}

const toNumber = (text: string) => (text.trim() ? Number(text.trim()) : undefined);

export function AllMusicView({
  initialSearch = '',
  stats,
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onEditMetadata,
  onError,
}: AllMusicViewProps) {
  const [search, setSearch] = useState(initialSearch);
  const [formatFilter, setFormatFilter] = useState('');
  const [availabilityFilter, setAvailabilityFilter] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [yearMin, setYearMin] = useState('');
  const [yearMax, setYearMax] = useState('');
  const [durationMin, setDurationMin] = useState('');
  const [durationMax, setDurationMax] = useState('');
  const [coverFilter, setCoverFilter] = useState('');
  const [ratingFilter, setRatingFilter] = useState('');
  const [tagFilter, setTagFilter] = useState('');
  const [tags, setTags] = useState<string[]>([]);
  // No column chosen: alphabetical, or best matches first while searching.
  const [chosenSort, setChosenSort] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const actions = useTrackActions();

  useEffect(() => setSearch(initialSearch), [initialSearch]);
  useEffect(() => {
    if (showAdvanced) discoveryApi.listPersonalTags().then((r) => setTags(r.items.map((t) => t.name))).catch(() => undefined);
  }, [showAdvanced, refreshToken]);

  const sortBy = chosenSort ?? (search.trim() ? 'relevance' : 'title');
  const query = useMemo(
    () => ({
      search: search.trim() || undefined,
      file_format: formatFilter || undefined,
      availability: availabilityFilter || undefined,
      year_min: toNumber(yearMin),
      year_max: toNumber(yearMax),
      duration_min: toNumber(durationMin),
      duration_max: toNumber(durationMax),
      has_cover: coverFilter === 'yes' ? true : coverFilter === 'no' ? false : undefined,
      rating_min: /^[1-5]$/.test(ratingFilter) ? Number(ratingFilter) : undefined,
      unrated: ratingFilter === 'none' || undefined,
      personal_tag: tagFilter || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
    }),
    [search, formatFilter, availabilityFilter, yearMin, yearMax, durationMin, durationMax, coverFilter, ratingFilter, tagFilter, sortBy, sortDir]
  );
  const { ids, tracks, loading, onVisibleRange } = useTrackList(query, refreshToken, onError);
  const total = ids.length;

  const handleSort = (column: string) => {
    if (sortBy === column) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setChosenSort(column);
      setSortDir(column === 'rating' ? 'desc' : 'asc'); // best rated first
    }
  };

  const resetAdvanced = () => {
    setYearMin('');
    setYearMax('');
    setDurationMin('');
    setDurationMax('');
    setCoverFilter('');
    setRatingFilter('');
    setTagFilter('');
  };

  const hasAdvancedActive = Boolean(yearMin || yearMax || durationMin || durationMax || coverFilter || ratingFilter || tagFilter);
  const availableFormats = Object.keys(stats?.formats ?? {}).sort();

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Toute la musique')}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            {trn(total, '{n} morceau', '{n} morceaux', { n: total })}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={total === 0}
            onClick={() => actions?.playIds(ids, 'inOrder')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold transition-colors disabled:opacity-40 whitespace-nowrap"
          >
            <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire la liste')}</button>
          <button
            type="button"
            disabled={total === 0}
            onClick={() => actions?.playIds(ids, 'shuffle')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors disabled:opacity-40 whitespace-nowrap"
          >
            <Shuffle className="w-3.5 h-3.5" />{tr('Aléatoire')}</button>
        </div>
      </div>

      {/* Filters toolbar */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 min-w-[200px] max-w-sm">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={tr('Filtrer titres, artistes, albums, genres…')}
              aria-label={tr('Filtrer la bibliothèque')}
              title={tr('Plusieurs mots, "phrase exacte", ou artiste:, titre:, album:, genre:, fichier:')}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] pl-8 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
            />
          </div>

          <select
            value={formatFilter}
            onChange={(e) => {
              setFormatFilter(e.target.value);
            }}
            aria-label={tr('Filtrer par format')}
            className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          >
            <option value="">{tr('Tous les formats')}</option>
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
            }}
            aria-label={tr('Filtrer par disponibilité')}
            className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          >
            <option value="">{tr('Toutes disponibilités')}</option>
            <option value="present">{tr('Présents')}</option>
            <option value="missing">{tr('Fichiers absents')}</option>
            <option value="disconnected">{tr('Disques déconnectés')}</option>
            <option value="inaccessible">{tr('Inaccessibles')}</option>
          </select>

          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-medium transition-colors whitespace-nowrap ${
              showAdvanced || hasAdvancedActive
                ? 'border-teal-500/50 bg-teal-50 dark:bg-teal-500/10 text-teal-700 dark:text-teal-300'
                : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />{tr('Plus de filtres')}</button>
        </div>

        {showAdvanced && (
          <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] p-3 text-xs">
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Année min')}</span>
              <input
                type="number"
                min={1000}
                max={2999}
                value={yearMin}
                onChange={(e) => {
                  setYearMin(e.target.value);
                }}
                placeholder={tr('ex. 1970')}
                className="w-24 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2 py-1 font-mono-tabular"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Année max')}</span>
              <input
                type="number"
                min={1000}
                max={2999}
                value={yearMax}
                onChange={(e) => {
                  setYearMax(e.target.value);
                }}
                placeholder={tr('ex. 1999')}
                className="w-24 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2 py-1 font-mono-tabular"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Durée min (s)')}</span>
              <input
                type="number"
                min={0}
                value={durationMin}
                onChange={(e) => {
                  setDurationMin(e.target.value);
                }}
                placeholder={tr('ex. 60')}
                className="w-24 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2 py-1 font-mono-tabular"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Durée max (s)')}</span>
              <input
                type="number"
                min={0}
                value={durationMax}
                onChange={(e) => {
                  setDurationMax(e.target.value);
                }}
                placeholder={tr('ex. 300')}
                className="w-24 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2 py-1 font-mono-tabular"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Pochette')}</span>
              <select
                value={coverFilter}
                onChange={(e) => {
                  setCoverFilter(e.target.value);
                }}
                className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1"
              >
                <option value="">{tr('Indifférent')}</option>
                <option value="yes">{tr('Avec pochette')}</option>
                <option value="no">{tr('Sans pochette')}</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Ma note')}</span>
              <select
                value={ratingFilter}
                onChange={(e) => setRatingFilter(e.target.value)}
                className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1"
              >
                <option value="">{tr('Indifférent')}</option>
                <option value="5">{tr('5 étoiles')}</option>
                {[4, 3, 2, 1].map((n) => <option key={n} value={n}>{trn(n, '{n} étoile ou plus', '{n} étoiles ou plus', { n })}</option>)}
                <option value="none">{tr('Sans note')}</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 dark:text-slate-400 block">{tr('Mes tags')}</span>
              <select
                value={tagFilter}
                onChange={(e) => setTagFilter(e.target.value)}
                className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1 max-w-44"
              >
                <option value="">{tr('Indifférent')}</option>
                {(tagFilter && !tags.includes(tagFilter) ? [tagFilter, ...tags] : tags).map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            {hasAdvancedActive && (
              <button
                type="button"
                onClick={resetAdvanced}
                className="px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              >{tr('Réinitialiser')}</button>
            )}
          </div>
        )}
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
          ids={ids}
          onVisibleRange={onVisibleRange}
          currentTrackId={currentTrackId}
          isPlaying={isPlaying}
          sortBy={sortBy}
          sortDir={sortDir}
          onSort={handleSort}
          onPlayTrack={onPlayTrack}
          onToggleFavorite={onToggleFavorite}
          onAddToQueue={onAddToQueue}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
          onEditMetadata={onEditMetadata}
        />
      )}
    </div>
  );
}
