import { tr, locale } from '../../i18n';
import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  BookMarked,
  Disc3,
  ExternalLink,
  Heart,
  ListPlus,
  Music2,
  Play,
  Plus,
  Search,
  Shuffle,
} from 'lucide-react';
import { CultureMediaFrame } from '../../components/culture/CultureMediaFrame';
import { cultureApi } from '../../services/cultureApi';
import type { CultureArtistDetail, CultureArtistSummary } from '../../types/culture';
import type { Track } from '../../types/musicotheque';
import { formatDuration } from '../../utils/format';

interface CultureArtistsViewProps {
  regions: string[];
  styles: string[];
  selectedArtistId: number | null;
  onSelectArtist: (id: number | null) => void;
  onOpenAlbum: (albumId: number) => void;
  onOpenSong: (songId: number) => void;
  onOpenArticle: (articleId: number) => void;
  allowExternalImages: boolean;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onAddToQueue: (track: Track) => void;
  onToggleFavorite: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onError: (msg: string) => void;
  refreshToken: number;
}

const PAGE_SIZE = 30;

function safeHref(url: string | null | undefined): string | null {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  return url;
}

export function CultureArtistsView({
  regions,
  styles,
  selectedArtistId,
  onSelectArtist,
  onOpenAlbum,
  onOpenSong,
  onOpenArticle,
  allowExternalImages,
  onPlayTrack,
  onPlayAll,
  onAddToQueue,
  onToggleFavorite,
  onOpenPlaylistPicker,
  onError,
  refreshToken,
}: CultureArtistsViewProps) {
  const [search, setSearch] = useState('');
  const [region, setRegion] = useState('');
  const [style, setStyle] = useState('');
  const [localOnly, setLocalOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<CultureArtistSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  const [detail, setDetail] = useState<CultureArtistDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    setOffset(0);
  }, [search, region, style, localOnly]);

  useEffect(() => {
    if (selectedArtistId !== null) return;
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      cultureApi
        .listArtists({
          search: search.trim() || undefined,
          region: region || undefined,
          style: style || undefined,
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
          if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement artistes'));
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [selectedArtistId, search, region, style, localOnly, offset, onError, refreshToken]);

  useEffect(() => {
    if (selectedArtistId === null) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    cultureApi
      .getArtist(selectedArtistId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement fiche artiste'));
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedArtistId, onError, refreshToken]);

  if (selectedArtistId !== null) {
    if (detailLoading || !detail) {
      return (
        <div className="space-y-4">
          <button
            type="button"
            onClick={() => onSelectArtist(null)}
            className="inline-flex items-center gap-1.5 text-sm text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
          >
            <ArrowLeft className="w-4 h-4" />{tr('Retour aux artistes')}</button>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">{tr('Chargement de la fiche artiste…')}</div>
        </div>
      );
    }

    const srcUrl = safeHref(detail.source_url);
    const primaryMedia = detail.image || detail.gallery[0] || null;
    const wikiUrl = detail.wikidata_id ? `https://www.wikidata.org/wiki/${encodeURIComponent(detail.wikidata_id)}` : null;

    return (
      <div className="space-y-6">
        <button
          type="button"
          onClick={() => onSelectArtist(null)}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
        >
          <ArrowLeft className="w-4 h-4" />{tr('Retour aux artistes')}</button>

        {/* Hero header */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-6 flex flex-col sm:flex-row gap-6">
          <div className="space-y-2 shrink-0">
            <CultureMediaFrame
              media={primaryMedia}
              title={detail.name}
              kind="artist"
              sizeClass="w-36 h-36 sm:w-44 sm:h-44"
              allowExternalImages={allowExternalImages}
            />
            {primaryMedia?.attribution && (
              <p className="text-[11px] text-slate-500 dark:text-slate-400 max-w-[11rem] leading-snug">{tr('Crédit : {attribution}{v}{v2}', { attribution: primaryMedia.attribution, v: primaryMedia.license ? ` · ${primaryMedia.license}` : '', v2: !primaryMedia.reusable_offline && tr(' (métadonnée seule)') })}</p>
            )}
          </div>

          <div className="flex-1 min-w-0 space-y-3">
            <div>
              <p className="text-xs font-medium text-teal-700 dark:text-teal-400">{tr('Fiche culturelle · {source_project}', { source_project: detail.source_project })}</p>
              <h2 className="text-2xl font-bold text-slate-900 dark:text-slate-100 mt-0.5">{detail.name}</h2>
              {detail.tagline && (
                <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">{detail.tagline}</p>
              )}
            </div>

            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
              {detail.years_active && <span>{tr('Période : {years_active}', { years_active: detail.years_active })}</span>}
              {detail.region && <span>{tr('Région : {region}', { region: detail.region })}</span>}
              {detail.styles.length > 0 && <span>{tr('Styles : {v}', { v: detail.styles.join(', ') })}</span>}
              <span>{tr('{album_count} album(s) · {song_count} chanson(s) · {local_track_count} fichier(s) local(aux)', { album_count: detail.album_count, song_count: detail.song_count, local_track_count: detail.local_track_count })}</span>
            </div>

            {detail.aliases.length > 0 && (
              <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Alias : {v}', { v: detail.aliases.join(', ') })}</p>
            )}

            <div className="flex flex-wrap items-center gap-2 pt-1">
              {detail.local_tracks.length > 0 && (
                <>
                  <button
                    type="button"
                    onClick={() => onPlayAll(detail.local_tracks, false, 'culture_discovery')}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />{tr('Écouter ({local_tracks})', { local_tracks: detail.local_tracks.length })}</button>
                  <button
                    type="button"
                    onClick={() => onPlayAll(detail.local_tracks, true, 'culture_discovery')}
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
              {wikiUrl && (
                <a
                  href={wikiUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  Wikidata ({detail.wikidata_id})
                  <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          </div>
        </div>

        {(detail.biography || detail.historical_context) && (
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Biographie & contexte')}</h3>
            {detail.biography && (
              <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-line">
                {detail.biography}
              </p>
            )}
            {detail.historical_context && (
              <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed whitespace-pre-line">
                {detail.historical_context}
              </p>
            )}
          </div>
        )}

        {/* Albums */}
        {detail.albums.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Disc3 className="w-4 h-4 text-teal-600 dark:text-teal-400" />{tr('Discographie culturelle ({albums})', { albums: detail.albums.length })}</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {detail.albums.map((al) => (
                <button
                  key={al.id}
                  type="button"
                  onClick={() => onOpenAlbum(al.id)}
                  className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/60 p-3 flex items-center gap-3 transition-colors"
                >
                  <CultureMediaFrame
                    media={al.image}
                    title={al.title}
                    kind="album"
                    sizeClass="w-12 h-12"
                    allowExternalImages={allowExternalImages}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">{al.title}</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                      {[al.year, al.format].filter(Boolean).join(' · ') || tr('Album')}
                    </p>
                    <p className="text-[11px] text-teal-700 dark:text-teal-400 tabular-nums mt-0.5">{tr('{local_owned_count} / {song_count} titre(s) en local', { local_owned_count: al.local_owned_count, song_count: al.song_count })}</p>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Songs in catalog */}
        {detail.songs.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Music2 className="w-4 h-4 text-teal-600 dark:text-teal-400" />{tr('Chansons du catalogue ({songs})', { songs: detail.songs.length })}</h3>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] divide-y divide-slate-100 dark:divide-slate-800/80">
              {detail.songs.map((sg) => (
                <button
                  key={sg.id}
                  type="button"
                  onClick={() => onOpenSong(sg.id)}
                  className="w-full px-4 py-3 flex items-center justify-between gap-3 text-left hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">{sg.title}</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                      {[sg.album_title, sg.year, sg.style].filter(Boolean).join(' · ')}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 shrink-0 text-xs">
                    {sg.has_analysis && (
                      <span className="text-teal-700 dark:text-teal-400 font-medium">{tr('Analyse')}</span>
                    )}
                    <span
                      className={
                        sg.has_local
                          ? 'text-emerald-700 dark:text-emerald-400 font-medium tabular-nums'
                          : 'text-slate-400 dark:text-slate-500'
                      }
                    >
                      {sg.has_local ? tr('En local ({local_count})', { local_count: sg.local_count }) : tr('Absente')}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Local tracks directly linked */}
        {detail.local_tracks.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Fichiers dans votre bibliothèque locale ({local_tracks})', { local_tracks: detail.local_tracks.length })}</h3>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] divide-y divide-slate-100 dark:divide-slate-800/80">
              {detail.local_tracks.map((track) => (
                <div
                  key={track.id}
                  className="px-4 py-2.5 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                >
                  <button
                    type="button"
                    onClick={() => onPlayTrack(track, detail.local_tracks, 'culture_discovery')}
                    className="flex items-center gap-3 min-w-0 flex-1 text-left"
                  >
                    <Play className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">{track.title}</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                        {[track.album, track.year, track.file_format?.toUpperCase()].filter(Boolean).join(' · ')}
                      </p>
                    </div>
                  </button>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="text-xs font-mono-tabular text-slate-400 mr-2">
                      {formatDuration(track.duration_seconds)}
                    </span>
                    <button
                      type="button"
                      onClick={() => onToggleFavorite(track)}
                      aria-label={tr('Favori')}
                      className="p-1.5 rounded hover:bg-slate-200/70 dark:hover:bg-slate-700/60"
                    >
                      <Heart
                        className={`w-3.5 h-3.5 ${
                          track.is_favorite ? 'fill-rose-500 text-rose-500' : 'text-slate-400'
                        }`}
                      />
                    </button>
                    <button
                      type="button"
                      onClick={() => onAddToQueue(track)}
                      aria-label={tr('Ajouter à la file')}
                      className="p-1.5 rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-200/70 dark:hover:bg-slate-700/60"
                    >
                      <ListPlus className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onOpenPlaylistPicker(track)}
                      aria-label={tr('Ajouter à une playlist')}
                      className="computer-only p-1.5 rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-200/70 dark:hover:bg-slate-700/60"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Related articles */}
        {detail.related_articles.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <BookMarked className="w-4 h-4 text-teal-600 dark:text-teal-400" />{tr('Articles associés')}</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {detail.related_articles.map((art) => (
                <button
                  key={art.id}
                  type="button"
                  onClick={() => onOpenArticle(art.id)}
                  className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/50 p-4"
                >
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{art.title}</p>
                  {art.subtitle && (
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 line-clamp-2">{art.subtitle}</p>
                  )}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Media attribution gallery */}
        {detail.gallery.length > 0 && (
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Crédits et licences des médias ({gallery})', { gallery: detail.gallery.length })}</h3>
            <div className="divide-y divide-slate-100 dark:divide-slate-800/80 text-xs">
              {detail.gallery.map((m) => {
                const licUrl = safeHref(m.license_url);
                const pageUrl = safeHref(m.source_url);
                return (
                  <div key={m.id} className="py-2 flex flex-wrap items-center justify-between gap-2 text-slate-600 dark:text-slate-400">
                    <span className="truncate">
                      {m.source || tr('Source')} · {m.attribution || m.author || tr('Auteur non précisé')} ·{' '}
                      {m.license || tr('Licence non spécifiée')}
                      {m.reusable_offline ? tr(' (réutilisable)') : tr(' (métadonnée seule)')}
                    </span>
                    <span className="flex items-center gap-3 shrink-0">
                      {licUrl && (
                        <a href={licUrl} target="_blank" rel="noopener noreferrer" className="text-teal-600 dark:text-teal-400 hover:underline">{tr('Licence')}</a>
                      )}
                      {pageUrl && (
                        <a href={pageUrl} target="_blank" rel="noopener noreferrer" className="text-teal-600 dark:text-teal-400 hover:underline">{tr('Source')}</a>
                      )}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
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
            placeholder={tr('Filtrer les artistes…')}
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] pl-9 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>
        <select
          value={region}
          onChange={(e) => setRegion(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] px-3 py-1.5 text-sm text-slate-800 dark:text-slate-200"
        >
          <option value="">{tr('Toutes régions')}</option>
          {regions.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
        <select
          value={style}
          onChange={(e) => setStyle(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] px-3 py-1.5 text-sm text-slate-800 dark:text-slate-200"
        >
          <option value="">{tr('Tous styles')}</option>
          {styles.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={localOnly}
            onChange={(e) => setLocalOnly(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 text-teal-600 focus:ring-teal-500"
          />{tr('Présents en local uniquement')}</label>
        <span className="ml-auto text-xs text-slate-500 dark:text-slate-400 tabular-nums">{tr('{v} artiste(s)', { v: total.toLocaleString(locale()) })}</span>
      </div>

      {loading ? (
        <div className="p-6 text-sm text-slate-500">{tr('Chargement…')}</div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500 dark:text-slate-400">{tr('Aucun artiste ne correspond aux filtres sélectionnés.')}</div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {items.map((ar) => (
            <button
              key={ar.id}
              type="button"
              onClick={() => onSelectArtist(ar.id)}
              className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/60 p-3.5 flex items-center gap-3.5 transition-colors"
            >
              <CultureMediaFrame
                media={ar.image}
                title={ar.name}
                kind="artist"
                sizeClass="w-14 h-14"
                allowExternalImages={allowExternalImages}
              />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">{ar.name}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  {[ar.years_active, ar.region].filter(Boolean).join(' · ') || tr('Artiste')}
                </p>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums mt-1">{tr('{album_count} alb. · {song_count} ch.', { album_count: ar.album_count, song_count: ar.song_count })}{ar.local_track_count > 0 && (
                    <span className="text-emerald-700 dark:text-emerald-400 font-medium">{tr('· {local_track_count} en local', { local_track_count: ar.local_track_count })}</span>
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
