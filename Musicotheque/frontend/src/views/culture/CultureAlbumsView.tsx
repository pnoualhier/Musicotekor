import { tr, locale } from '../../i18n';
import { percent } from '../../utils/format';
import { useEffect, useState } from 'react';
import { ArrowLeft, ExternalLink, Play, Search, Shuffle } from 'lucide-react';
import { CultureMediaFrame } from '../../components/culture/CultureMediaFrame';
import { cultureApi } from '../../services/cultureApi';
import type { CultureAlbumDetail, CultureAlbumSummary } from '../../types/culture';
import type { Track } from '../../types/musicotheque';

interface CultureAlbumsViewProps {
  selectedAlbumId: number | null;
  onSelectAlbum: (id: number | null) => void;
  onOpenArtist: (artistId: number) => void;
  onOpenSong: (songId: number) => void;
  allowExternalImages: boolean;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onError: (msg: string) => void;
  refreshToken: number;
}

const PAGE_SIZE = 30;

function safeHref(url: string | null | undefined): string | null {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  return url;
}

export function CultureAlbumsView({
  selectedAlbumId,
  onSelectAlbum,
  onOpenArtist,
  onOpenSong,
  allowExternalImages,
  onPlayTrack,
  onPlayAll,
  onError,
  refreshToken,
}: CultureAlbumsViewProps) {
  const [search, setSearch] = useState('');
  const [localOnly, setLocalOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<CultureAlbumSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  const [detail, setDetail] = useState<CultureAlbumDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    setOffset(0);
  }, [search, localOnly]);

  useEffect(() => {
    if (selectedAlbumId !== null) return;
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      cultureApi
        .listAlbums({
          search: search.trim() || undefined,
          local_only: localOnly || undefined,
          offset,
          limit: PAGE_SIZE,
        })
        .then((res) => {
          if (!cancelled) {
            setItems(res.items);
            setTotal(res.total);
          }
        })
        .catch((err) => {
          if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement albums'));
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [selectedAlbumId, search, localOnly, offset, onError, refreshToken]);

  useEffect(() => {
    if (selectedAlbumId === null) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    cultureApi
      .getAlbum(selectedAlbumId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement album'));
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedAlbumId, onError, refreshToken]);

  if (selectedAlbumId !== null) {
    if (detailLoading || !detail) {
      return (
        <div className="space-y-4">
          <button
            type="button"
            onClick={() => onSelectAlbum(null)}
            className="inline-flex items-center gap-1.5 text-sm text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
          >
            <ArrowLeft className="w-4 h-4" />{tr('Retour aux albums')}</button>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">{tr('Chargement de l’album…')}</div>
        </div>
      );
    }

    const srcUrl = safeHref(detail.source_url);
    const totalCount = detail.song_count || detail.songs.length;
    const ownedPct = totalCount > 0 ? Math.round((detail.local_owned_count / totalCount) * 100) : 0;

    return (
      <div className="space-y-6">
        <button
          type="button"
          onClick={() => onSelectAlbum(null)}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
        >
          <ArrowLeft className="w-4 h-4" />{tr('Retour aux albums')}</button>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-6 flex flex-col sm:flex-row gap-6">
          <CultureMediaFrame
            media={detail.image}
            title={detail.title}
            kind="album"
            sizeClass="w-36 h-36 sm:w-44 sm:h-44"
            allowExternalImages={allowExternalImages}
          />
          <div className="flex-1 min-w-0 space-y-3">
            <div>
              <p className="text-xs font-medium text-teal-700 dark:text-teal-400">{tr('Album culturel · {format}', { format: detail.format || tr('Album') })}</p>
              <h2 className="text-2xl font-bold text-slate-900 dark:text-slate-100 mt-0.5">{detail.title}</h2>
              {detail.artist_name && (
                <button
                  type="button"
                  onClick={() => detail.artist_id && onOpenArtist(detail.artist_id)}
                  className="text-sm font-medium text-slate-700 dark:text-slate-300 hover:text-teal-600 dark:hover:text-teal-400 mt-1"
                >
                  {detail.artist_name}
                </button>
              )}
            </div>

            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
              {detail.year && <span className="tabular-nums">{tr('Année : {year}', { year: detail.year })}</span>}
              {detail.mood && <span>{tr('Ambiance : {mood}', { mood: detail.mood })}</span>}
              {detail.commercial_success && <span>{tr('Réception : {commercial_success}', { commercial_success: detail.commercial_success })}</span>}
              {detail.tracks_count && <span>{tr('{tracks_count} piste(s) référencée(s)', { tracks_count: detail.tracks_count })}</span>}
            </div>

            <div className="max-w-sm space-y-1.5">
              <div className="flex items-center justify-between text-xs text-slate-600 dark:text-slate-300">
                <span>{tr('Présence dans votre bibliothèque')}</span>
                <span className="font-mono-tabular font-semibold">
                  {detail.local_owned_count} / {totalCount} ({percent(ownedPct)})
                </span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-teal-600 dark:bg-teal-500 rounded-full"
                  style={{ width: `${Math.min(100, ownedPct)}%` }}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              {detail.playable_tracks.length > 0 && (
                <>
                  <button
                    type="button"
                    onClick={() => onPlayAll(detail.playable_tracks, false, 'culture_discovery')}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire les titres locaux ({playable_tracks})', { playable_tracks: detail.playable_tracks.length })}</button>
                  <button
                    type="button"
                    onClick={() => onPlayAll(detail.playable_tracks, true, 'culture_discovery')}
                    className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <Shuffle className="w-3.5 h-3.5" />{tr('Aléatoire')}</button>
                </>
              )}
              {srcUrl && (
                <a
                  href={srcUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >{tr('Source Chansonor')}<ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          </div>
        </div>

        {/* Tracklist owned vs missing */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Titres connus du catalogue ({songs})', { songs: detail.songs.length })}</h3>
            <span className="text-xs text-slate-500 dark:text-slate-400">{tr('{local_owned_count} possédé(s) · {v} absent(s)', { local_owned_count: detail.local_owned_count, v: Math.max(0, detail.songs.length - detail.local_owned_count) })}</span>
          </div>
          {detail.songs.length === 0 ? (
            <p className="p-5 text-sm text-slate-500 dark:text-slate-400">{tr('Aucune chanson détaillée n’est rattachée à cet album dans le snapshot Chansonor.')}</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800/80">
              {detail.songs.map((sg) => {
                const firstMatch = sg.local_matches[0];
                return (
                  <div
                    key={sg.id}
                    className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                  >
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      {firstMatch ? (
                        <button
                          type="button"
                          onClick={() => onPlayTrack(firstMatch.track, detail.playable_tracks, 'culture_discovery')}
                          aria-label={tr('Lire {title}', { title: sg.title })}
                          className="w-7 h-7 rounded-full bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300 flex items-center justify-center shrink-0 hover:bg-teal-100 dark:hover:bg-teal-500/25"
                        >
                          <Play className="w-3.5 h-3.5 fill-current" />
                        </button>
                      ) : (
                        <span className="w-7 h-7 rounded-full bg-slate-100 dark:bg-slate-800 shrink-0" />
                      )}
                      <button
                        type="button"
                        onClick={() => onOpenSong(sg.id)}
                        className="min-w-0 text-left"
                      >
                        <p className="text-sm font-medium text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400 truncate">
                          {sg.title}
                        </p>
                        <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                          {[sg.duration_text, sg.style, sg.has_analysis ? tr('Analyse disponible') : null]
                            .filter(Boolean)
                            .join(' · ')}
                        </p>
                      </button>
                    </div>
                    <div className="text-xs shrink-0">
                      {sg.has_local ? (
                        <span className="text-emerald-700 dark:text-emerald-400 font-medium tabular-nums">{tr('Présente ({local_count})', { local_count: sg.local_count })}</span>
                      ) : (
                        <span className="text-slate-400 dark:text-slate-500">{tr('Absente en local')}</span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={tr('Filtrer les albums…')}
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] pl-9 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={localOnly}
            onChange={(e) => setLocalOnly(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 text-teal-600 focus:ring-teal-500"
          />{tr('Albums avec titres en local')}</label>
        <span className="ml-auto text-xs text-slate-500 dark:text-slate-400 tabular-nums">{tr('{v} album(s)', { v: total.toLocaleString(locale()) })}</span>
      </div>

      {loading ? (
        <div className="p-6 text-sm text-slate-500">{tr('Chargement…')}</div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500 dark:text-slate-400">{tr('Aucun album ne correspond aux filtres sélectionnés.')}</div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {items.map((al) => (
            <button
              key={al.id}
              type="button"
              onClick={() => onSelectAlbum(al.id)}
              className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/60 p-3.5 flex items-center gap-3.5 transition-colors"
            >
              <CultureMediaFrame
                media={al.image}
                title={al.title}
                kind="album"
                sizeClass="w-14 h-14"
                allowExternalImages={allowExternalImages}
              />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">{al.title}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  {[al.artist_name, al.year].filter(Boolean).join(' · ') || tr('Album')}
                </p>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums mt-1">
                  {al.local_owned_count > 0 ? (
                    <span className="text-emerald-700 dark:text-emerald-400 font-medium">{tr('{local_owned_count} / {song_count} titre(s) en local', { local_owned_count: al.local_owned_count, song_count: al.song_count })}</span>
                  ) : (
                    tr('{song_count} titre(s) référencé(s)', { song_count: al.song_count })
                  )}
                </p>
              </div>
            </button>
          ))}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between pt-2 text-xs text-slate-600 dark:text-slate-400">
          <button
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            className="px-3 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 disabled:opacity-40 hover:bg-slate-100 dark:hover:bg-slate-800"
          >{tr('Précédent')}</button>
          <span className="tabular-nums">{tr('{v}–{v2} sur {total}', { v: offset + 1, v2: Math.min(offset + PAGE_SIZE, total), total })}</span>
          <button
            type="button"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
            className="px-3 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 disabled:opacity-40 hover:bg-slate-100 dark:hover:bg-slate-800"
          >{tr('Suivant')}</button>
        </div>
      )}
    </div>
  );
}
