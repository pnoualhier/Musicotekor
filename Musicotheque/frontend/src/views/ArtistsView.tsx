import { tr, trn } from '../i18n';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ImagePlus, Play, Search, Shuffle, Trash2 } from 'lucide-react';
import { ArtistImage } from '../components/ArtistImage';
import { fileToBase64 } from '../components/PlaylistImportDialog';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { Artist, Track } from '../types/musicotheque';
import { useTrackActions } from '../utils/trackActions';
import { useTrackList } from '../utils/trackList';
import { useRevealDetail } from '../utils/useRevealDetail';

interface ArtistsViewProps {
  initialArtistId?: number | null;
  refreshToken: number;
  currentTrackId: number | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, context: Track[]) => void;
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
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: ArtistsViewProps) {
  const [search, setSearch] = useState('');
  const [artists, setArtists] = useState<Artist[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(initialArtistId);
  const detailRef = useRevealDetail(selectedId);
  const actions = useTrackActions();
  const [loadingList, setLoadingList] = useState(true);
  const [imageVersion, setImageVersion] = useState(0);
  const [imageSource, setImageSource] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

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
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement artistes.'));
      } finally {
        if (!cancelled) setLoadingList(false);
      }
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [search, refreshToken, onError]);

  const query = useMemo(() => (selectedId ? { artist_id: selectedId } : null), [selectedId]);
  const { ids, tracks, loading: loadingTracks, onVisibleRange } = useTrackList(query, refreshToken, onError);

  const handleSetImage = async (file: File) => {
    if (!selectedId) return;
    try {
      await api.setArtistImage(selectedId, await fileToBase64(file));
      setImageVersion((n) => n + 1);
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Image refusée.'));
    }
  };

  const handleRemoveImage = async () => {
    if (!selectedId) return;
    try {
      await api.removeArtistImage(selectedId);
      setImageVersion((n) => n + 1);
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Image non retirée.'));
    }
  };

  const selectedArtist = artists.find((a) => a.id === selectedId) ?? null;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Artistes')}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
          {trn(artists.length, '{n} artiste', '{n} artistes', { n: artists.length })}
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
                placeholder={tr('Rechercher un artiste…')}
                className="w-full rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#181C25] pl-8 pr-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
              />
            </div>
          </div>

          <div className="max-h-[60vh] overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/60">
            {loadingList ? (
              <p className="px-4 py-6 text-xs text-slate-500 dark:text-slate-400 text-center">{tr('Chargement…')}</p>
            ) : artists.length === 0 ? (
              <p className="px-4 py-6 text-xs text-slate-500 dark:text-slate-400 text-center">{tr('Aucun artiste trouvé.')}</p>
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
                    <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums mt-0.5">{trn(artist.album_count, '{n} album', '{n} albums', { n: artist.album_count })} · {trn(artist.track_count, '{n} morceau', '{n} morceaux', { n: artist.track_count })}</p>
                  </button>
                );
              })
            )}
          </div>
        </div>

        <div ref={detailRef} className="space-y-4 min-w-0 scroll-mt-4">
          {selectedArtist ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <ArtistImage
                    artistId={selectedArtist.id}
                    name={selectedArtist.name}
                    version={imageVersion + refreshToken}
                    onSource={setImageSource}
                  />
                  <div className="min-w-0">
                    <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 truncate">
                      {selectedArtist.name}
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">{trn(selectedArtist.album_count, '{n} album', '{n} albums', { n: selectedArtist.album_count })} · {trn(selectedArtist.track_count, '{n} morceau', '{n} morceaux', { n: selectedArtist.track_count })}</p>
                    <div className="flex flex-wrap items-center gap-3 mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                      <input
                        ref={fileRef}
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        aria-label={tr('Fichier image de l’artiste')}
                        className="hidden"
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          e.target.value = '';
                          if (file) void handleSetImage(file);
                        }}
                      />
                      <button
                        type="button"
                        onClick={() => fileRef.current?.click()}
                        className="computer-only inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                      >
                        <ImagePlus className="w-3 h-3" />{tr('Choisir une image…')}</button>
                      {imageSource === 'custom' && (
                        <button
                          type="button"
                          onClick={() => void handleRemoveImage()}
                          className="computer-only inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100"
                        >
                          <Trash2 className="w-3 h-3" />{tr('Retirer mon image')}</button>
                      )}
                      {imageSource === 'album' && <span>{tr('Image tirée d’un album')}</span>}
                    </div>
                  </div>
                </div>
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

              {loadingTracks ? (
                <p className="text-xs text-slate-500 dark:text-slate-400 py-8">{tr('Chargement des morceaux…')}</p>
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
                />
              )}
            </>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 text-center">
              <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Sélectionnez un artiste pour consulter ses morceaux.')}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
