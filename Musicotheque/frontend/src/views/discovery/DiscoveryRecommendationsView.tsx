import { useCallback, useEffect, useState } from 'react';
import {
  BookOpen,
  Heart,
  ListPlus,
  Play,
  Plus,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { AlbumArtwork } from '../../components/AlbumArtwork';
import { discoveryApi } from '../../services/discoveryApi';
import type { RecommendationsResponse } from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { formatDuration } from '../../utils/format';

interface DiscoveryRecommendationsViewProps {
  refreshToken: number;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onAddToQueue: (track: Track) => void;
  onToggleFavorite: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onOpenCultureArtist: (artistId: number) => void;
  onError: (msg: string) => void;
}

const CONFIDENCE_STYLE: Record<string, string> = {
  fort: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
  'modéré': 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300',
  exploration: 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300',
};

export function DiscoveryRecommendationsView({
  refreshToken,
  currentTrackId,
  onPlayTrack,
  onAddToQueue,
  onToggleFavorite,
  onOpenPlaylistPicker,
  onOpenCultureArtist,
  onError,
}: DiscoveryRecommendationsViewProps) {
  const [data, setData] = useState<RecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await discoveryApi.getRecommendations(24));
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Erreur chargement recommandations');
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  const contextTracks = data?.tracks.map((r) => r.track) ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Recommandations explicables
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {data?.basis || 'Moteur déterministe local combinant vos favoris, écoutes et liens culturels Chansonor.'}
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Recalculer
        </button>
      </div>

      {loading && !data ? (
        <div className="py-12 text-center text-sm text-slate-500">Calcul en cours…</div>
      ) : !data || (data.tracks.length === 0 && data.culture_discoveries.length === 0) ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center space-y-2">
          <Sparkles className="w-7 h-7 mx-auto text-slate-400" />
          <p className="text-sm font-medium text-slate-800 dark:text-slate-200">
            Pas encore assez de signaux pour personnaliser des recommandations
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
            Indexez vos dossiers musicaux, écoutez quelques morceaux ou ajoutez des favoris : chaque suggestion affichera sa raison exacte.
          </p>
        </div>
      ) : (
        <>
          {data.tracks.length > 0 && (
            <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
              {data.tracks.map((rec) => {
                const active = currentTrackId === rec.track.id;
                return (
                  <div
                    key={rec.track.id}
                    className={`rounded-xl border p-3.5 flex flex-col justify-between gap-3 transition-colors ${
                      active
                        ? 'border-teal-500/60 bg-teal-50/70 dark:bg-teal-500/10'
                        : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
                    }`}
                  >
                    <div className="flex items-start gap-3">
                      <button
                        type="button"
                        onClick={() => onPlayTrack(rec.track, contextTracks, 'recommendation')}
                        className="shrink-0"
                      >
                        <AlbumArtwork albumId={rec.track.album_id} title={rec.track.album || rec.track.title} subtitle={rec.track.artist} size="md" />
                      </button>
                      <div className="min-w-0 flex-1">
                        <button
                          type="button"
                          onClick={() => onPlayTrack(rec.track, contextTracks, 'recommendation')}
                          className="block w-full text-left truncate text-sm font-semibold text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400"
                        >
                          {rec.track.title}
                        </button>
                        <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                          {rec.track.artist || 'Artiste inconnu'}
                          {rec.track.year ? ` · ${rec.track.year}` : ''}
                        </p>
                        <span
                          className={`mt-1.5 inline-block px-2 py-0.5 rounded text-[11px] font-medium capitalize ${
                            CONFIDENCE_STYLE[rec.confidence] || CONFIDENCE_STYLE.exploration
                          }`}
                        >
                          Confiance : {rec.confidence}
                        </span>
                      </div>
                    </div>

                    <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                      {rec.reason}
                    </p>

                    <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                      <span className="text-[11px] text-slate-400 tabular-nums">
                        {formatDuration(rec.track.duration_seconds)}
                      </span>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => onPlayTrack(rec.track, contextTracks, 'recommendation')}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium"
                        >
                          <Play className="w-3 h-3 fill-current" />
                          Lire
                        </button>
                        <button
                          type="button"
                          onClick={() => onToggleFavorite(rec.track)}
                          className={`p-1.5 rounded-md ${
                            rec.track.is_favorite ? 'text-rose-500' : 'text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'
                          }`}
                          title="Favori"
                        >
                          <Heart className={`w-4 h-4 ${rec.track.is_favorite ? 'fill-current' : ''}`} />
                        </button>
                        <button
                          type="button"
                          onClick={() => onAddToQueue(rec.track)}
                          className="p-1.5 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                          title="Ajouter à la file"
                        >
                          <ListPlus className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => onOpenPlaylistPicker(rec.track)}
                          className="p-1.5 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                          title="Ajouter à une playlist"
                        >
                          <Plus className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </section>
          )}

          {data.culture_discoveries.length > 0 && (
            <section className="space-y-3">
              <div className="flex items-center gap-2">
                <BookOpen className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Artistes Culture à découvrir (absents de votre disque)
                </h3>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {data.culture_discoveries.map((ca) => (
                  <button
                    key={ca.culture_artist_id}
                    type="button"
                    onClick={() => onOpenCultureArtist(ca.culture_artist_id)}
                    className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 hover:border-teal-400/60 transition-colors space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                        {ca.name}
                      </span>
                      <span className="text-[11px] text-teal-600 dark:text-teal-400 shrink-0">
                        Fiche Culture
                      </span>
                    </div>
                    {ca.region && <div className="text-xs text-slate-500">{ca.region}</div>}
                    <p className="text-xs text-slate-600 dark:text-slate-400">{ca.reason}</p>
                  </button>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
