import { tr, isPlural } from '../i18n';
import { Play, Shuffle } from 'lucide-react';
import { TrackTable } from '../components/TrackTable';
import type { Track } from '../types/musicotheque';
import { useTrackActions } from '../utils/trackActions';
import { useTrackList } from '../utils/trackList';

const FAVORITES = { favorite_only: true };

interface FavoritesViewProps {
  refreshToken: number;
  currentTrackId: number | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, context: Track[]) => void;
  onToggleFavorite: (track: Track) => void;
  onAddToQueue: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onError: (msg: string) => void;
}

export function FavoritesView({
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: FavoritesViewProps) {
  const actions = useTrackActions();
  const { ids, tracks, loading, onVisibleRange } = useTrackList(FAVORITES, refreshToken, onError);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Favoris')}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            {ids.length} {isPlural(ids.length) ? tr('morceaux favoris') : tr('morceau favori')}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={ids.length === 0}
            onClick={() => actions?.playIds(ids, 'inOrder')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
          >
            <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire les favoris')}</button>
          <button
            type="button"
            disabled={ids.length === 0}
            onClick={() => actions?.playIds(ids, 'shuffle')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
          >
            <Shuffle className="w-3.5 h-3.5" />{tr('Aléatoire')}</button>
        </div>
      </div>

      {loading ? (
        <p className="text-xs text-slate-500 dark:text-slate-400 py-8">{tr('Chargement…')}</p>
      ) : (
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
          emptyTitle={tr('Aucun favori enregistré')}
          emptyDescription={tr('Cliquez sur le cœur d\'un morceau pour l\'ajouter à vos favoris persistés dans SQLite.')}
        />
      )}
    </div>
  );
}
