import { tr, trn, trServer } from '../../i18n';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Copy, Heart, Pencil, Play, Plus, RefreshCw, Shuffle, Sparkles, Trash2 } from 'lucide-react';
import { AlbumArtwork } from '../../components/AlbumArtwork';
import { Dialog, primaryButtonClass, secondaryButtonClass } from '../../components/Dialog';
import { SmartPlaylistEditor } from '../../components/SmartPlaylistEditor';
import { StarRating } from '../../components/StarRating';
import { discoveryApi } from '../../services/discoveryApi';
import type { SmartPlaylistDetail, SmartPlaylistSummary } from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { availabilityLabel, formatDuration, formatNumber } from '../../utils/format';
import { useTrackActions } from '../../utils/trackActions';
import { describeRules } from '../../utils/smartRules';

/** Rows are added as asked: a list may hold 5,000 tracks. */
const ROWS_STEP = 200;
const READING_POLL_MS = 3000;

interface DiscoverySmartPlaylistsViewProps {
  refreshToken: number;
  /** Changes each time a listen is counted. */
  listenToken: number;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onToggleFavorite: (track: Track) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

export function DiscoverySmartPlaylistsView({
  refreshToken,
  listenToken,
  currentTrackId,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onNotify,
  onError,
}: DiscoverySmartPlaylistsViewProps) {
  const actions = useTrackActions();
  const [items, setItems] = useState<SmartPlaylistSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const selectedRef = useRef(selectedId);
  selectedRef.current = selectedId;
  const [detail, setDetail] = useState<SmartPlaylistDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [editor, setEditor] = useState<{ source: SmartPlaylistSummary | null; copy: boolean } | null>(null);
  const [toDelete, setToDelete] = useState<SmartPlaylistSummary | null>(null);
  // Same seed, same random order: the list does not jump while it is being used.
  const [seed, setSeed] = useState(() => Math.floor(Math.random() * 2 ** 31));
  const [rows, setRows] = useState(ROWS_STEP);

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const res = await discoveryApi.listSmartPlaylists();
      setItems(res.items);
      setSelectedId((current) => current ?? res.items[0]?.id ?? null);
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Erreur chargement playlists intelligentes'));
    } finally {
      setLoading(false);
    }
  }, [onError]);

  const loadDetail = useCallback(
    async (id: number) => {
      setLoadingDetail(true);
      try {
        const loaded = await discoveryApi.getSmartPlaylist(id, seed);
        setDetail((current) => (selectedRef.current === id ? loaded : current));
      } catch (err) {
        onError(err instanceof Error ? err.message : tr('Impossible de charger la playlist intelligente'));
      } finally {
        setLoadingDetail(false);
      }
    },
    [onError, seed]
  );

  useEffect(() => {
    void loadList();
  }, [loadList, refreshToken]);

  useEffect(() => {
    setRows(ROWS_STEP);
  }, [selectedId]);

  useEffect(() => {
    if (selectedId !== null) void loadDetail(selectedId);
    else setDetail(null);
  }, [selectedId, loadDetail, refreshToken]);

  // A listen only matters to the lists that look at listens.
  const dependsOnListening = items.some((i) => i.depends_on_listening);
  const detailDepends = detail?.depends_on_listening ?? false;
  const seenListen = useRef(listenToken);
  useEffect(() => {
    if (seenListen.current === listenToken) return;
    seenListen.current = listenToken;
    if (dependsOnListening) void loadList();
    if (detailDepends && selectedId !== null) void loadDetail(selectedId);
  }, [listenToken, dependsOnListening, detailDepends, selectedId, loadList, loadDetail]);

  const reading = detail?.reading_files?.running ? detail.reading_files : null;
  useEffect(() => {
    if (!reading || selectedId === null) return;
    const timer = window.setTimeout(() => void loadDetail(selectedId), READING_POLL_MS);
    return () => window.clearTimeout(timer);
  }, [reading, selectedId, loadDetail]);

  const refresh = () => {
    setSeed(Math.floor(Math.random() * 2 ** 31)); // also loads the open list again
    void loadList();
  };

  const handleSaved = (saved: SmartPlaylistDetail, created: boolean) => {
    setEditor(null);
    setDetail(saved);
    setSelectedId(saved.id);
    onNotify('success', created ? tr('Playlist intelligente créée') : tr('Playlist intelligente mise à jour'), saved.name);
    void loadList();
    void loadDetail(saved.id);
  };

  const handleDelete = async (pl: SmartPlaylistSummary) => {
    try {
      await discoveryApi.deleteSmartPlaylist(pl.id);
      onNotify('info', tr('Playlist intelligente supprimée'), pl.name);
      if (selectedId === pl.id) {
        setSelectedId(null);
        setDetail(null);
      }
      loadList();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Suppression impossible'));
    }
  };

  const playable = detail?.tracks.filter((t) => t.availability === 'present') ?? [];
  const presets = items.filter((i) => i.is_preset);
  const custom = items.filter((i) => !i.is_preset);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{tr('Playlists intelligentes')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Des listes qui se remplissent toutes seules selon vos règles. Aucun fichier n’est copié.')}</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={refresh}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />{tr('Actualiser')}</button>
          <button
            type="button"
            onClick={() => setEditor({ source: null, copy: false })}
            className="computer-only inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 text-white text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" />{tr('Nouvelle playlist')}</button>
        </div>
      </div>

      {editor && (
        <SmartPlaylistEditor source={editor.source} copy={editor.copy} onClose={() => setEditor(null)} onSaved={handleSaved} />
      )}
      {toDelete && (
        <Dialog title={tr('Supprimer la playlist intelligente')} subtitle={toDelete.name} onClose={() => setToDelete(null)}>
          <div className="p-5 space-y-4 text-xs text-slate-700 dark:text-slate-300">
            <p>{tr('Seules les règles sont supprimées. Vos morceaux et vos fichiers ne changent pas.')}</p>
            <div className="flex justify-end gap-2">
              <button type="button" className={secondaryButtonClass} onClick={() => setToDelete(null)}>{tr('Annuler')}</button>
              <button type="button" className={primaryButtonClass} onClick={() => { void handleDelete(toDelete); setToDelete(null); }}>{tr('Supprimer')}</button>
            </div>
          </div>
        </Dialog>
      )}

      {/* Split layout: list + active detail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <aside className="lg:col-span-4 space-y-4">
          {custom.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 px-1">{tr('Personnalisées ({custom})', { custom: custom.length })}</div>
              {custom.map((pl) => (
                <button
                  key={pl.id}
                  type="button"
                  onClick={() => setSelectedId(pl.id)}
                  className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl border text-left transition-colors ${
                    selectedId === pl.id
                      ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                      : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
                  }`}
                >
                  <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                    {pl.name}
                  </span>
                  <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400 shrink-0">
                    {pl.track_count}
                  </span>
                </button>
              ))}
            </div>
          )}

          <div className="space-y-1.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 px-1">{tr('Sélections automatiques ({presets})', { presets: presets.length })}</div>
            {presets.map((pl) => (
              <button
                key={pl.id}
                type="button"
                onClick={() => setSelectedId(pl.id)}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl border text-left transition-colors ${
                  selectedId === pl.id
                    ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                    : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
                }`}
              >
                <span className="flex items-center gap-2 min-w-0">
                  <Sparkles className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                  <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                    {trServer(pl.name)}
                  </span>
                </span>
                <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400 shrink-0">
                  {pl.track_count}
                </span>
              </button>
            ))}
          </div>
        </aside>

        <section className="lg:col-span-8">
          {loadingDetail && !detail ? (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-10 text-center text-sm text-slate-500">{tr('Évaluation dynamique des règles…')}</div>
          ) : detail ? (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] overflow-hidden">
              <div className="p-5 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1">
                  <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    {detail.is_preset ? trServer(detail.name) : detail.name}
                  </h3>
                  {detail.description && (
                    <p className="text-xs text-slate-500 dark:text-slate-400">{detail.is_preset ? trServer(detail.description) : detail.description}</p>
                  )}
                  {detail.error ? (
                    <p role="alert" className="text-xs text-rose-700 dark:text-rose-400">{trServer(detail.error)}</p>
                  ) : (
                    <p className="text-xs text-slate-600 dark:text-slate-300">{describeRules(detail.normalized_rules)}</p>
                  )}
                  {reading && (
                    <p role="status" className="text-xs text-teal-700 dark:text-teal-300">{tr('Lecture des fichiers pour cette règle : {done} sur {total}', { done: formatNumber(reading.done), total: formatNumber(reading.total) })}</p>
                  )}
                  <p className="text-xs text-slate-500 dark:text-slate-500 dark:text-slate-400 tabular-nums">{trn(detail.track_count, '{track_count} morceau{v}{v2}', '{track_count} morceaux{v}{v2}', { track_count: formatNumber(detail.track_count), v: detail.total_matching > detail.track_count ? tr(' sur {total_matching} correspondants', { total_matching: formatNumber(detail.total_matching) }) : '', v2: detail.is_preset ? tr(' · Sélection prédéfinie') : tr(' · Personnalisée') })}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={playable.length === 0}
                    onClick={() => onPlayAll(playable, false, 'smart_playlist')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 disabled:opacity-40 text-white text-xs font-semibold"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire')}</button>
                  <button
                    type="button"
                    disabled={playable.length === 0}
                    onClick={() => onPlayAll(playable, true, 'smart_playlist')}
                    aria-label={tr('Lecture aléatoire')}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
                  >
                    <Shuffle className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditor({ source: detail, copy: true })}
                    className="computer-only p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                    title={tr('Copier pour modifier')}
                    aria-label={tr('Copier pour modifier')}
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                  {!detail.is_preset && (
                    <>
                      <button
                        type="button"
                        onClick={() => setEditor({ source: detail, copy: false })}
                        aria-label={tr('Modifier')}
                        className="computer-only p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                        title={tr('Modifier')}
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setToDelete(detail)}
                        aria-label={tr('Supprimer')}
                        className="computer-only p-1.5 rounded-lg border border-rose-200 dark:border-rose-900/60 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/10"
                        title={tr('Supprimer')}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </>
                  )}
                </div>
              </div>

              {detail.tracks.length === 0 ? (
                <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">{tr('Aucun titre local ne correspond encore à ces règles.')}</div>
              ) : (
                <div className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {detail.tracks.slice(0, rows).map((track) => {
                    const active = currentTrackId === track.id;
                    return (
                      <div
                        key={track.id}
                        className={`flex items-center gap-3 px-4 py-2.5 text-sm ${
                          active
                            ? 'bg-teal-50/70 dark:bg-teal-500/10'
                            : 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                        }`}
                      >
                        <button
                          type="button"
                          disabled={track.availability !== 'present'}
                          onClick={() => onPlayTrack(track, playable, 'smart_playlist')}
                          className="shrink-0"
                          aria-label={tr('Lire {title}', { title: track.title })}
                        >
                          <AlbumArtwork albumId={track.album_id} title={track.album || track.title} subtitle={track.artist} size="xs" />
                        </button>
                        <div className="min-w-0 flex-1">
                          <button
                            type="button"
                            disabled={track.availability !== 'present'}
                            onClick={() => onPlayTrack(track, playable, 'smart_playlist')}
                            className="block w-full text-left truncate font-medium text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400"
                          >
                            {track.title}
                          </button>
                          <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                            {track.artist || tr('Artiste inconnu')}
                            {track.album ? ` · ${track.album}` : ''}
                            {track.availability !== 'present' ? ` · ${availabilityLabel(track.availability)}` : ''}
                          </p>
                        </div>
                        {actions && (
                          <span className="hidden md:inline">
                            <StarRating
                              label={tr('Note : {title}', { title: track.title })} value={track.rating ?? null}
                              onChange={(rating) => actions.rate(track.id, rating)}
                            />
                          </span>
                        )}
                        <span className="hidden sm:inline text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                          {track.year || '—'}
                        </span>
                        <span className="hidden md:inline text-xs text-slate-500 dark:text-slate-400 tabular-nums w-16 text-right">{trn(track.play_count, '{play_count} écoute', '{play_count} écoutes', { play_count: track.play_count })}</span>
                        <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums w-12 text-right">
                          {formatDuration(track.duration_seconds)}
                        </span>
                        <button
                          type="button"
                          onClick={() => onToggleFavorite(track)}
                          aria-label={`${track.is_favorite ? tr('Retirer des favoris') : tr('Ajouter aux favoris')} : ${track.title}`}
                          className={`p-1.5 rounded-md ${
                            track.is_favorite ? 'text-rose-500' : 'text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'
                          }`}
                        >
                          <Heart className={`w-4 h-4 ${track.is_favorite ? 'fill-current' : ''}`} />
                        </button>
                      </div>
                    );
                  })}
                  {detail.tracks.length > rows && (
                    <button
                      type="button"
                      onClick={() => setRows((n) => n + ROWS_STEP)}
                      className="w-full px-4 py-3 text-xs font-medium text-teal-700 dark:text-teal-300 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                    >{tr('Afficher plus ({v} morceaux restants)', { v: formatNumber(detail.tracks.length - rows) })}</button>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">{tr('Sélectionnez une playlist intelligente à gauche.')}</div>
          )}
        </section>
      </div>
    </div>
  );
}
