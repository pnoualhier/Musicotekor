import { tr, trn } from '../i18n';
import { useEffect, useMemo, useState } from 'react';
import { Play, Shuffle } from 'lucide-react';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { Genre, Track } from '../types/musicotheque';
import { useTrackActions } from '../utils/trackActions';
import { useTrackList } from '../utils/trackList';
import { useRevealDetail } from '../utils/useRevealDetail';

interface GenresViewProps {
  refreshToken: number;
  currentTrackId: number | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, context: Track[]) => void;
  onToggleFavorite: (track: Track) => void;
  onAddToQueue: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onError: (msg: string) => void;
}

export function GenresView({
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: GenresViewProps) {
  const [genres, setGenres] = useState<Genre[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const detailRef = useRevealDetail(selectedId);
  const actions = useTrackActions();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getGenres()
      .then((res) => {
        if (!cancelled) {
          setGenres(res.items);
          setSelectedId((prev) => {
            if (prev && res.items.some((g) => g.id === prev)) return prev;
            return res.items[0]?.id ?? null;
          });
        }
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement genres.'));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [refreshToken, onError]);

  const query = useMemo(() => (selectedId ? { genre_id: selectedId } : null), [selectedId]);
  const { ids, tracks, onVisibleRange } = useTrackList(query, refreshToken, onError);

  const selectedGenre = genres.find((g) => g.id === selectedId) ?? null;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Genres')}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
          {trn(genres.length, '{n} genre', '{n} genres', { n: genres.length })}
        </p>
      </div>

      {loading ? (
        <p className="text-xs text-slate-500 dark:text-slate-400 py-8">{tr('Chargement…')}</p>
      ) : genres.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 text-center">
          <p className="text-sm font-medium text-slate-700 dark:text-slate-300">{tr('Aucun genre indexé')}</p>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            {genres.map((genre) => {
              const active = genre.id === selectedId;
              return (
                <button
                  key={genre.id}
                  type="button"
                  onClick={() => setSelectedId(genre.id)}
                  className={`px-3.5 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap border ${
                    active
                      ? 'bg-teal-600 dark:bg-teal-500 text-white dark:text-slate-950 border-teal-600 dark:border-teal-500'
                      : 'bg-white dark:bg-[#12151C] text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-800 hover:border-teal-500/50'
                  }`}
                >
                  {genre.name} <span className="opacity-70 tabular-nums ml-1">{genre.track_count}</span>
                </button>
              );
            })}
          </div>

          {selectedGenre && (
            <div ref={detailRef} className="space-y-4 scroll-mt-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  {selectedGenre.name}
                  <span className="text-sm font-normal text-slate-500 dark:text-slate-400 ml-2 tabular-nums">
                    {trn(ids.length, '{n} morceau', '{n} morceaux', { n: ids.length })}
                  </span>
                </h2>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={ids.length === 0}
                    onClick={() => actions?.playIds(ids, 'inOrder')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire')}</button>
                  <button
                    type="button"
                    disabled={ids.length === 0}
                    onClick={() => actions?.playIds(ids, 'shuffle')}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                  >
                    <Shuffle className="w-3.5 h-3.5" />{tr('Aléatoire')}</button>
                </div>
              </div>

              <TrackTable
                tracks={tracks}
                ids={ids}
                onVisibleRange={onVisibleRange}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={onPlayTrack}
                onToggleFavorite={onToggleFavorite}
                onAddToQueue={onAddToQueue}
                onOpenPlaylistPicker={onOpenPlaylistPicker}
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}
