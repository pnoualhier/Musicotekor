import { useEffect, useState } from 'react';
import { Play, Shuffle } from 'lucide-react';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { Track } from '../types/musicotheque';

interface FavoritesViewProps {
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

export function FavoritesView({
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: FavoritesViewProps) {
  const [tracks, setTracks] = useState<Track[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getFavorites(undefined, 0, 500)
      .then((res) => {
        if (!cancelled) setTracks(res.items);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement favoris.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [refreshToken, onError]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            Favoris
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            {tracks.length} {tracks.length > 1 ? 'morceaux favoris' : 'morceau favori'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={tracks.length === 0}
            onClick={() => onPlayAll(tracks, false)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            Lire les favoris
          </button>
          <button
            type="button"
            disabled={tracks.length === 0}
            onClick={() => onPlayAll(tracks, true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
          >
            <Shuffle className="w-3.5 h-3.5" />
            Aléatoire
          </button>
        </div>
      </div>

      {loading ? (
        <p className="text-xs text-slate-500 dark:text-slate-400 py-8">Chargement…</p>
      ) : (
        <TrackTable
          tracks={tracks}
          currentTrackId={currentTrackId}
          isPlaying={isPlaying}
          onPlayTrack={onPlayTrack}
          onToggleFavorite={onToggleFavorite}
          onAddToQueue={onAddToQueue}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
          emptyTitle="Aucun favori enregistré"
          emptyDescription="Cliquez sur le cœur d'un morceau pour l'ajouter à vos favoris persistés dans SQLite."
        />
      )}
    </div>
  );
}
