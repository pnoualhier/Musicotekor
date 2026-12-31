import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  BookMarked,
  Check,
  ExternalLink,
  Heart,
  ListPlus,
  Play,
  Plus,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import { CultureMediaFrame } from '../../components/culture/CultureMediaFrame';
import { cultureApi } from '../../services/cultureApi';
import type { CultureSongDetail, CultureSongSummary, CultureTrackMatch } from '../../types/culture';
import type { Track } from '../../types/musicotheque';
import { formatDuration } from '../../utils/format';

interface CultureSongsViewProps {
  styles: string[];
  selectedSongId: number | null;
  onSelectSong: (id: number | null) => void;
  onOpenArtist: (artistId: number) => void;
  onOpenAlbum: (albumId: number) => void;
  onOpenArticle: (articleId: number) => void;
  initialAnalyzedOnly?: boolean;
  initialLocalOnly?: boolean;
  allowExternalImages: boolean;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onAddToQueue: (track: Track) => void;
  onToggleFavorite: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onSearchInLibrary: (query: string) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
  refreshToken: number;
}

const PAGE_SIZE = 40;

const CONFIDENCE_LABELS: Record<CultureTrackMatch['confidence_level'], string> = {
  certain: 'Correspondance certaine',
  probable: 'Correspondance probable',
  ambiguous: 'Correspondance ambiguë',
  manual_confirmed: 'Validée manuellement',
  manual_rejected: 'Rejetée manuellement',
};

function safeHref(url: string | null | undefined): string | null {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  return url;
}

export function CultureSongsView({
  styles,
  selectedSongId,
  onSelectSong,
  onOpenArtist,
  onOpenAlbum,
  onOpenArticle,
  initialAnalyzedOnly = false,
  initialLocalOnly = false,
  allowExternalImages,
  onPlayTrack,
  onAddToQueue,
  onToggleFavorite,
  onOpenPlaylistPicker,
  onSearchInLibrary,
  onNotify,
  onError,
  refreshToken,
}: CultureSongsViewProps) {
  const [search, setSearch] = useState('');
  const [style, setStyle] = useState('');
  const [analyzedOnly, setAnalyzedOnly] = useState(initialAnalyzedOnly);
  const [localOnly, setLocalOnly] = useState(initialLocalOnly);
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<CultureSongSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  const [detail, setDetail] = useState<CultureSongDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [localReload, setLocalReload] = useState(0);

  useEffect(() => {
    setAnalyzedOnly(initialAnalyzedOnly);
  }, [initialAnalyzedOnly]);

  useEffect(() => {
    setLocalOnly(initialLocalOnly);
  }, [initialLocalOnly]);

  useEffect(() => {
    setOffset(0);
  }, [search, style, analyzedOnly, localOnly]);

  useEffect(() => {
    if (selectedSongId !== null) return;
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      cultureApi
        .listSongs({
          search: search.trim() || undefined,
          style: style || undefined,
          analyzed_only: analyzedOnly || undefined,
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
          if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement chansons');
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [selectedSongId, search, style, analyzedOnly, localOnly, offset, onError, refreshToken, localReload]);

  useEffect(() => {
    if (selectedSongId === null) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    cultureApi
      .getSong(selectedSongId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement fiche chanson');
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSongId, onError, refreshToken, localReload]);

  const handleResolveAmbiguous = async (
    linkId: number,
    decision: 'manual_confirmed' | 'manual_rejected'
  ) => {
    try {
      await cultureApi.updateMatch(linkId, decision);
      onNotify(
        'success',
        decision === 'manual_confirmed' ? 'Correspondance confirmée' : 'Correspondance rejetée'
      );
      setLocalReload((n) => n + 1);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Impossible de mettre à jour la correspondance');
    }
  };

  if (selectedSongId !== null) {
    if (detailLoading || !detail) {
      return (
        <div className="space-y-4">
          <button
            type="button"
            onClick={() => onSelectSong(null)}
            className="inline-flex items-center gap-1.5 text-sm text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
          >
            <ArrowLeft className="w-4 h-4" />
            Retour aux chansons
          </button>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">
            Chargement de la chanson…
          </div>
        </div>
      );
    }

    const playableTracks = detail.local_matches.map((m) => m.track);
    const srcUrl = safeHref(detail.source_url);
    const analysis = detail.analysis;

    return (
      <div className="space-y-6">
        <button
          type="button"
          onClick={() => onSelectSong(null)}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
        >
          <ArrowLeft className="w-4 h-4" />
          Retour aux chansons
        </button>

        {/* Header */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-6 flex flex-col sm:flex-row gap-6">
          <CultureMediaFrame
            media={detail.image}
            title={detail.title}
            kind="song"
            sizeClass="w-32 h-32 sm:w-36 sm:h-36"
            allowExternalImages={allowExternalImages}
          />
          <div className="flex-1 min-w-0 space-y-2.5">
            <p className="text-xs font-medium text-teal-700 dark:text-teal-400">
              Chanson · Catalogue culturel {detail.source_project}
            </p>
            <h2 className="text-2xl font-bold text-slate-900 dark:text-slate-100">{detail.title}</h2>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600 dark:text-slate-300">
              {detail.artist_name && (
                <button
                  type="button"
                  onClick={() => detail.artist_id && onOpenArtist(detail.artist_id)}
                  className="font-medium hover:text-teal-600 dark:hover:text-teal-400"
                >
                  {detail.artist_name}
                </button>
              )}
              {detail.album_title && (
                <button
                  type="button"
                  onClick={() => detail.album_id && onOpenAlbum(detail.album_id)}
                  className="text-slate-500 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
                >
                  · {detail.album_title}
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
              {detail.year && <span className="tabular-nums">Année : {detail.year}</span>}
              {detail.duration_text && <span className="tabular-nums">Durée : {detail.duration_text}</span>}
              {detail.style && <span>Style : {detail.style}</span>}
              {detail.author && <span>Auteur(s) : {detail.author}</span>}
              {detail.composer && <span>Composition : {detail.composer}</span>}
            </div>
            {srcUrl && (
              <div className="pt-1">
                <a
                  href={srcUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs text-teal-600 dark:text-teal-400 hover:underline"
                >
                  Consulter la source Chansonor
                  <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            )}
          </div>
        </div>

        {/* Play in local library card */}
        <section className="rounded-xl border border-teal-200/80 dark:border-teal-800/70 bg-teal-50/50 dark:bg-teal-950/20 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Écouter cette chanson dans ma bibliothèque
            </h3>
            <span className="text-xs font-medium text-teal-700 dark:text-teal-300 tabular-nums">
              {detail.local_matches.length > 0
                ? `${detail.local_matches.length} version(s) locale(s) reliée(s)`
                : 'Non présente dans votre bibliothèque'}
            </span>
          </div>

          {detail.local_matches.length === 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Aucun fichier audio local confirmé n’est encore associé à cette œuvre.
                Vous pouvez rechercher ce titre sur vos disques indexés.
              </p>
              <button
                type="button"
                onClick={() => onSearchInLibrary(detail.title)}
                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#12161F] text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
              >
                <Search className="w-3.5 h-3.5" />
                Rechercher dans ma bibliothèque
              </button>
            </div>
          ) : (
            <div className="space-y-2">
              {detail.local_matches.map((match) => {
                const tr = match.track;
                return (
                  <div
                    key={match.link_id}
                    className="rounded-lg border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-[#12161F] px-4 py-3 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                          {tr.title}
                        </p>
                        {match.version_label && (
                          <span className="text-[11px] font-medium text-teal-700 dark:text-teal-300">
                            · {match.version_label}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                        {[
                          tr.artist,
                          tr.album,
                          tr.year,
                          tr.file_format?.toUpperCase(),
                          tr.bitrate_kbps ? `${tr.bitrate_kbps} kbps` : null,
                          CONFIDENCE_LABELS[match.confidence_level],
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span className="text-xs font-mono-tabular text-slate-400 mr-1">
                        {formatDuration(tr.duration_seconds)}
                      </span>
                      <button
                        type="button"
                        onClick={() => onPlayTrack(tr, playableTracks, 'culture_discovery')}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium"
                      >
                        <Play className="w-3.5 h-3.5 fill-current" />
                        Lire
                      </button>
                      <button
                        type="button"
                        onClick={() => onToggleFavorite(tr)}
                        aria-label="Favori"
                        className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <Heart
                          className={`w-4 h-4 ${
                            tr.is_favorite ? 'fill-rose-500 text-rose-500' : 'text-slate-400'
                          }`}
                        />
                      </button>
                      <button
                        type="button"
                        onClick={() => onAddToQueue(tr)}
                        aria-label="Ajouter à la file"
                        className="p-1.5 rounded text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <ListPlus className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onOpenPlaylistPicker(tr)}
                        aria-label="Ajouter à une playlist"
                        className="p-1.5 rounded text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <Plus className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Ambiguous candidates */}
          {detail.ambiguous_matches.length > 0 && (
            <div className="pt-2 space-y-2">
              <p className="text-xs font-medium text-amber-800 dark:text-amber-300 flex items-center gap-1.5">
                <AlertTriangle className="w-3.5 h-3.5" />
                {detail.ambiguous_matches.length} correspondance(s) ambiguë(s) à vérifier
              </p>
              {detail.ambiguous_matches.map((m) => (
                <div
                  key={m.link_id}
                  className="rounded-lg border border-amber-300/80 dark:border-amber-800/70 bg-amber-50/70 dark:bg-amber-950/20 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-slate-900 dark:text-slate-100 truncate">
                      {m.track.title} — {m.track.artist || 'Artiste inconnu'}
                    </p>
                    <p className="text-slate-500 dark:text-slate-400 truncate">
                      {[m.track.album, m.version_label, `score ${Math.round(m.score * 100)} %`]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleResolveAmbiguous(m.link_id, 'manual_confirmed')}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-medium"
                    >
                      <Check className="w-3 h-3" />
                      Confirmer
                    </button>
                    <button
                      type="button"
                      onClick={() => handleResolveAmbiguous(m.link_id, 'manual_rejected')}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-200 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium"
                    >
                      <X className="w-3 h-3" />
                      Rejeter
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Story */}
        {detail.story && (
          <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Histoire et genèse
            </h3>
            <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-line">
              {detail.story}
            </p>
          </section>
        )}

        {/* Analysis (no protected lyrics) */}
        {analysis && (
          <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                Analyse éditoriale
              </h3>
              <span className="text-[11px] text-slate-500 dark:text-slate-400">
                Synthèse et commentaire — aucune parole protégée reproduite
              </span>
            </div>

            {analysis.themes.length > 0 && (
              <p className="text-xs text-slate-600 dark:text-slate-400">
                <strong className="text-slate-800 dark:text-slate-200">Thèmes :</strong>{' '}
                {analysis.themes.join(', ')}
              </p>
            )}

            {analysis.message && (
              <div className="space-y-1">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Message principal
                </h4>
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-line">
                  {analysis.message}
                </p>
              </div>
            )}

            {analysis.verse_summaries.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Résumés de structure
                </h4>
                <div className="space-y-2">
                  {analysis.verse_summaries.map((vs, idx) => (
                    <div
                      key={`${vs.label}-${idx}`}
                      className="rounded-lg bg-slate-50 dark:bg-slate-900/60 px-3.5 py-2.5 text-sm"
                    >
                      <span className="font-semibold text-teal-700 dark:text-teal-400 mr-2">
                        {vs.label}
                      </span>
                      <span className="text-slate-700 dark:text-slate-300">{vs.summary}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {analysis.metaphors.length > 0 && (
              <div className="space-y-1.5">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Images et procédés
                </h4>
                <ul className="list-disc list-inside space-y-1 text-sm text-slate-700 dark:text-slate-300">
                  {analysis.metaphors.map((m, idx) => (
                    <li key={idx}>{m}</li>
                  ))}
                </ul>
              </div>
            )}

            {analysis.historical_context && (
              <div className="space-y-1">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Contexte historique
                </h4>
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-line">
                  {analysis.historical_context}
                </p>
              </div>
            )}

            {analysis.personal_interpretation && (
              <div className="space-y-1">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Note d’interprétation
                </h4>
                <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed whitespace-pre-line italic">
                  {analysis.personal_interpretation}
                </p>
              </div>
            )}
          </section>
        )}

        {/* Related articles */}
        {detail.related_articles.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <BookMarked className="w-4 h-4 text-teal-600 dark:text-teal-400" />
              Articles associés
            </h3>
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
            placeholder="Filtrer les chansons…"
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] pl-9 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>
        <select
          value={style}
          onChange={(e) => setStyle(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] px-3 py-1.5 text-sm text-slate-800 dark:text-slate-200"
        >
          <option value="">Tous styles</option>
          {styles.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={analyzedOnly}
            onChange={(e) => setAnalyzedOnly(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 text-teal-600 focus:ring-teal-500"
          />
          Avec analyse
        </label>
        <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={localOnly}
            onChange={(e) => setLocalOnly(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 text-teal-600 focus:ring-teal-500"
          />
          Présentes en local
        </label>
        <span className="ml-auto text-xs text-slate-500 dark:text-slate-400 tabular-nums">
          {total.toLocaleString('fr-FR')} chanson(s)
        </span>
      </div>

      {loading ? (
        <div className="p-6 text-sm text-slate-500">Chargement…</div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500 dark:text-slate-400">
          Aucune chanson ne correspond aux filtres sélectionnés.
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] divide-y divide-slate-100 dark:divide-slate-800/80 overflow-hidden">
          {items.map((sg) => (
            <button
              key={sg.id}
              type="button"
              onClick={() => onSelectSong(sg.id)}
              className="w-full px-4 py-3 flex items-center justify-between gap-4 text-left hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
            >
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">{sg.title}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  {[sg.artist_name, sg.album_title, sg.year, sg.style].filter(Boolean).join(' · ')}
                </p>
              </div>
              <div className="flex items-center gap-3 shrink-0 text-xs">
                {sg.has_analysis && (
                  <span className="text-teal-700 dark:text-teal-400 font-medium">Analyse</span>
                )}
                {sg.ambiguous_count > 0 && (
                  <span className="text-amber-700 dark:text-amber-400 font-medium tabular-nums">
                    {sg.ambiguous_count} ambiguë(s)
                  </span>
                )}
                <span
                  className={
                    sg.has_local
                      ? 'text-emerald-700 dark:text-emerald-400 font-medium tabular-nums'
                      : 'text-slate-400 dark:text-slate-500'
                  }
                >
                  {sg.has_local ? `En local (${sg.local_count})` : 'Absente'}
                </span>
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
          >
            Précédent
          </button>
          <span className="tabular-nums">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} sur {total}
          </span>
          <button
            type="button"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
            className="px-3 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 disabled:opacity-40 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Suivant
          </button>
        </div>
      )}
    </div>
  );
}
