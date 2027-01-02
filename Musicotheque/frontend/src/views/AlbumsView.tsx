import { tr, trn } from '../i18n';
import { useEffect, useState } from 'react';
import { ArrowLeft, Play, Search, Shuffle } from 'lucide-react';
import { useAppearance } from '../utils/appearance';
import { AlbumArtwork } from '../components/AlbumArtwork';
import type { AlbumReplayGain } from '../types/musicotheque';
import { formatDb } from '../utils/audio';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { Album, AlbumDetail, Track } from '../types/musicotheque';

interface AlbumsViewProps {
  initialAlbumId?: number | null;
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

const GRID = {
  small: 'grid-cols-3 sm:grid-cols-4 md:grid-cols-6 xl:grid-cols-8',
  normal: 'grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5',
  large: 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-3',
};

export function AlbumsView({
  initialAlbumId = null,
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onError,
}: AlbumsViewProps) {
  const { thumbnails } = useAppearance();
  const [search, setSearch] = useState('');
  const [albums, setAlbums] = useState<Album[]>([]);
  const [selectedAlbumId, setSelectedAlbumId] = useState<number | null>(initialAlbumId);
  const [detail, setDetail] = useState<AlbumDetail | null>(null);
  const [gain, setGain] = useState<AlbumReplayGain | null>(null);
  const detailId = detail?.id ?? null;
  useEffect(() => {
    setGain(null);
    if (detailId === null) return;
    let cancelled = false;
    api
      .getAlbumReplayGain(detailId)
      .then((res) => !cancelled && setGain(res))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [detailId, refreshToken]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSelectedAlbumId(initialAlbumId);
  }, [initialAlbumId]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.getAlbums({ search: search.trim() || undefined, limit: 500 });
        if (!cancelled) setAlbums(res.items);
      } catch (err) {
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement albums.'));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [search, refreshToken, onError]);

  useEffect(() => {
    if (!selectedAlbumId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    api
      .getAlbumDetail(selectedAlbumId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement album.'));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedAlbumId, refreshToken, onError]);

  if (selectedAlbumId && detail) {
    return (
      <div className="space-y-6">
        <button
          type="button"
          onClick={() => setSelectedAlbumId(null)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100"
        >
          <ArrowLeft className="w-3.5 h-3.5" />{tr('Retour aux albums')}</button>

        <div className="flex flex-col sm:flex-row gap-6 items-start sm:items-end">
          <AlbumArtwork albumId={detail.id} title={detail.title} subtitle={detail.artist} size="xl" />
          <div className="space-y-2 min-w-0">
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{tr('Album')}</p>
            <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              {detail.title}
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              {detail.artist || tr('Artiste inconnu')}
              {detail.year ? ` · ${detail.year}` : ''}
              {' · '}
              <span className="tabular-nums">
                {trn(detail.track_count, '{n} piste', '{n} pistes', { n: detail.track_count })}
              </span>
            </p>
            {gain && gain.tracks_with_track_gain + gain.tracks_with_album_gain > 0 && (
              <p className="text-xs text-slate-500 dark:text-slate-400">{tr('ReplayGain : {v}{v2}', { v: gain.coherent
                  ? tr('album {album_gain_db}', { album_gain_db: formatDb(gain.album_gain_db) })
                  : gain.tracks_with_album_gain > 0
                    ? tr('gain d’album différent selon les morceaux')
                    : tr('pas de gain d’album'), v2: tr(' · gain par morceau sur {tracks_with_track_gain} / {tracks}', { tracks_with_track_gain: gain.tracks_with_track_gain, tracks: gain.tracks }) })}</p>
            )}
            <div className="flex items-center gap-2 pt-2">
              <button
                type="button"
                disabled={detail.tracks.length === 0}
                onClick={() => onPlayAll(detail.tracks, false)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
              >
                <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire l\'album')}</button>
              <button
                type="button"
                disabled={detail.tracks.length === 0}
                onClick={() => onPlayAll(detail.tracks, true)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
              >
                <Shuffle className="w-3.5 h-3.5" />{tr('Aléatoire')}</button>
            </div>
          </div>
        </div>

        <TrackTable
          tracks={detail.tracks}
          currentTrackId={currentTrackId}
          isPlaying={isPlaying}
          onPlayTrack={onPlayTrack}
          onToggleFavorite={onToggleFavorite}
          onAddToQueue={onAddToQueue}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
        />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Albums')}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 tabular-nums">{trn(albums.length, '{albums} album · Pochettes locales uniquement', '{albums} albums · Pochettes locales uniquement', { albums: albums.length })}</p>
        </div>

        <div className="relative w-full max-w-xs">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={tr('Rechercher un album…')}
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] pl-8 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>
      </div>

      {loading ? (
        <div className={`grid gap-4 ${GRID[thumbnails]}`}>
          {Array.from({ length: 10 }).map((_, idx) => (
            <div key={idx} className="space-y-2 animate-pulse">
              <div className="w-full aspect-square rounded-lg bg-slate-200 dark:bg-slate-800" />
              <div className="h-3.5 w-3/4 rounded bg-slate-200 dark:bg-slate-800" />
              <div className="h-3 w-1/2 rounded bg-slate-200 dark:bg-slate-800" />
            </div>
          ))}
        </div>
      ) : albums.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 text-center">
          <p className="text-sm font-medium text-slate-700 dark:text-slate-300">{tr('Aucun album indexé')}</p>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{tr('Les albums détectés dans vos métadonnées apparaîtront ici.')}</p>
        </div>
      ) : (
        <div className={`grid gap-5 ${GRID[thumbnails]}`}>
          {albums.map((album) => (
            <button
              key={album.id}
              type="button"
              onClick={() => setSelectedAlbumId(album.id)}
              className="group text-left rounded-lg border border-slate-200/80 dark:border-slate-800/80 bg-white dark:bg-[#12151C] p-3 hover:border-teal-500/50 transition-colors"
            >
              <AlbumArtwork albumId={album.id} title={album.title} subtitle={album.artist} size="lg" />
              <div className="mt-3 space-y-0.5 min-w-0">
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                  {album.title}
                </p>
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  {album.artist || tr('Artiste inconnu')}
                </p>
                <p className="text-[11px] text-slate-400 dark:text-slate-500 tabular-nums">
                  {album.year ? `${album.year} · ` : ''}
                  {trn(album.track_count, '{n} titre', '{n} titres', { n: album.track_count })}
                </p>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
