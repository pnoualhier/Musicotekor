import { useEffect, useState } from 'react';
import { Mic2, Play, Search, Shuffle } from 'lucide-react';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { Artist, Track } from '../types/musicotheque';

interface ArtistsViewProps {
  initialArtistId?: number | null;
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

export function ArtistsView({
  initialArtistId = null,
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: ArtistsViewProps) {
  const [search, setSearch] = useState('');
  const [artists, setArtists] = useState<Artist[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(initialArtistId);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingTracks, setLoadingTracks] = useState(false);

  useEffect(() => {
    if (initialArtistId) setSelectedId(initialArtistId);
  }, [initialArtistId]);

  useEffect(() => {
    let cancelled = false;
    setLoadingList(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.getArtists(search.trim() || undefined, 0, 500);
        if (!cancelled) {
          setArtists(res.items);
          setSelectedId((prev) => {
            if (prev && res.items.some((a) => a.id === prev)) return prev;
            return res.items[0]?.id ?? null;
          });
        }
      } catch (err) {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement artistes.');
      } finally {
        if (!cancelled) setLoadingList(false);
      }
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [search, refreshToken, onError]);

  useEffect(() => {
    if (!selectedId) {
      setTracks([]);
      return;
    }
    let cancelled = false;
    setLoadingTracks(true);
    api
      .getTracks({ artist_id: selectedId, limit: 500, sort_by: 'title', sort_dir: 'asc' })
      .then((res) => {
        if (!cancelled) setTracks(res.items);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement morceaux artiste.');
      })
      .finally(() => {
        if (!cancelled) setLoadingTracks(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, refreshToken, onError]);

  const selectedArtist = artists.find((a) => a.id === selectedId) ?? null;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          Artistes
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
          {artists.length} {artists.length > 1 ? 'artistes' : 'artiste'}
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[280px_minmax(0,1fr)] gap-6 items-start">
        <div className="rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] overflow-hidden">
          <div className="p-2.5 border-b border-slate-200 dark:border-slate-800">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Rechercher un artiste…"
                className="w-full rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#181C25] pl-8 pr-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
              />
            </div>
          </div>

          <div className="max-h-[60vh] overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/60">
            {loadingList ? (
              <p className="px-4 py-6 text-xs text-slate-500 dark:text-slate-400 text-center">Chargement…</p>
            ) : artists.length === 0 ? (
              <p className="px-4 py-6 text-xs text-slate-500 dark:text-slate-400 text-center">
                Aucun artiste trouvé.
              </p>
            ) : (
              artists.map((artist) => {
                const active = artist.id === selectedId;
                return (
                  <button
                    key={artist.id}
                    type="button"
                    onClick={() => setSelectedId(artist.id)}
                    className={`w-full text-left px-3.5 py-2.5 transition-colors ${
                      active
                        ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-800 dark:text-teal-200'
                        : 'text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/45'
                    }`}
                  >
                    <p className="text-sm font-medium truncate">{artist.name}</p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums mt-0.5">
                      {artist.album_count} album{artist.album_count > 1 ? 's' : ''} · {artist.track_count} morceau{artist.track_count > 1 ? 'x' : ''}
                    </p>
                  </button>
                );
              })
            )}
          </div>
        </div>

        <div className="space-y-4 min-w-0">
          {selectedArtist ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <div className="w-12 h-12 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center shrink-0">
                    <Mic2 className="w-5 h-5 text-teal-600 dark:text-teal-400" />
                  </div>
                  <div className="min-w-0">
                    <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 truncate">
                      {selectedArtist.name}
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                      {selectedArtist.album_count} album{selectedArtist.album_count > 1 ? 's' : ''} · {selectedArtist.track_count} morceau{selectedArtist.track_count > 1 ? 'x' : ''}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={tracks.length === 0}
                    onClick={() => onPlayAll(tracks, false)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />
                    Lire
                  </button>
                  <button
                    type="button"
                    disabled={tracks.length === 0}
                    onClick={() => onPlayAll(tracks, true)}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                  >
                    <Shuffle className="w-3.5 h-3.5" />
                    Aléatoire
                  </button>
                </div>
              </div>

              {loadingTracks ? (
                <p className="text-xs text-slate-500 dark:text-slate-400 py-8">Chargement des morceaux…</p>
              ) : (
                <TrackTable
                  tracks={tracks}
                  currentTrackId={currentTrackId}
                  isPlaying={isPlaying}
                  onPlayTrack={onPlayTrack}
                  onToggleFavorite={onToggleFavorite}
                  onAddToQueue={onAddToQueue}
                  onOpenPlaylistPicker={onOpenPlaylistPicker}
                />
              )}
            </>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 text-center">
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Sélectionnez un artiste pour consulter ses morceaux.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
