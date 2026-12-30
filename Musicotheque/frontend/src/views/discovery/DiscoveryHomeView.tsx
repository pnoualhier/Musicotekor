import { useCallback, useEffect, useState } from 'react';
import {
  BookOpen,
  Calendar,
  Compass,
  Disc3,
  Heart,
  History,
  ListMusic,
  Mic2,
  Play,
  Radio,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { AlbumArtwork } from '../../components/AlbumArtwork';
import { discoveryApi } from '../../services/discoveryApi';
import type { DiscoveryHomeResponse, DiscoveryTab, RadioType } from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { formatDuration, formatTotalDuration } from '../../utils/format';

interface DiscoveryHomeViewProps {
  refreshToken: number;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onToggleFavorite: (track: Track) => void;
  onNavigateTab: (tab: DiscoveryTab) => void;
  onLaunchRadio: (radioType: RadioType, seed: Record<string, unknown>) => void;
  onOpenLocalArtist: (artistId: number) => void;
  onOpenLocalAlbum: (albumId: number) => void;
  onOpenCultureArtist: (artistId: number) => void;
  onOpenCultureSong: (songId: number) => void;
  onError: (msg: string) => void;
}

function TrackStripSection({
  title,
  subtitle,
  tracks,
  source,
  currentTrackId,
  onPlayTrack,
  onToggleFavorite,
  emptyText,
}: {
  title: string;
  subtitle?: string;
  tracks: Track[];
  source: string;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onToggleFavorite: (track: Track) => void;
  emptyText?: string;
}) {
  if (tracks.length === 0 && !emptyText) return null;

  return (
    <section className="space-y-3">
      <div>
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{title}</h2>
        {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>}
      </div>
      {tracks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700/80 px-4 py-6 text-xs text-slate-500 dark:text-slate-400">
          {emptyText}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {tracks.map((track) => {
            const active = currentTrackId === track.id;
            return (
              <div
                key={track.id}
                className={`group flex items-center gap-3 rounded-xl border p-2.5 transition-colors ${
                  active
                    ? 'border-teal-500/60 bg-teal-50/70 dark:bg-teal-500/10'
                    : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50 dark:hover:border-teal-500/40'
                }`}
              >
                <button
                  type="button"
                  onClick={() => onPlayTrack(track, tracks, source)}
                  className="relative shrink-0"
                  title={`Lire ${track.title}`}
                >
                  <AlbumArtwork albumId={track.album_id} title={track.album || track.title} subtitle={track.artist} size="md" />
                  <span className="absolute inset-0 flex items-center justify-center rounded-lg bg-black/45 opacity-0 group-hover:opacity-100 transition-opacity">
                    <Play className="w-5 h-5 text-white fill-white" />
                  </span>
                </button>
                <div className="min-w-0 flex-1">
                  <button
                    type="button"
                    onClick={() => onPlayTrack(track, tracks, source)}
                    className="block w-full text-left truncate text-sm font-medium text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400"
                  >
                    {track.title}
                  </button>
                  <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                    {track.artist || 'Artiste inconnu'}
                  </p>
                  <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-400 dark:text-slate-500 tabular-nums">
                    <span>{formatDuration(track.duration_seconds)}</span>
                    {track.year && <span>{track.year}</span>}
                    {track.play_count > 0 && <span>{track.play_count} écoute{track.play_count > 1 ? 's' : ''}</span>}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onToggleFavorite(track)}
                  className={`p-1.5 rounded-md transition-colors ${
                    track.is_favorite
                      ? 'text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-500/10'
                      : 'text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800'
                  }`}
                  title={track.is_favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
                >
                  <Heart className={`w-4 h-4 ${track.is_favorite ? 'fill-current' : ''}`} />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

export function DiscoveryHomeView({
  refreshToken,
  currentTrackId,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onNavigateTab,
  onLaunchRadio,
  onOpenLocalArtist,
  onOpenLocalAlbum,
  onOpenCultureArtist,
  onOpenCultureSong,
  onError,
}: DiscoveryHomeViewProps) {
  const [data, setData] = useState<DiscoveryHomeResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await discoveryApi.getHome();
      setData(res);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Erreur chargement tableau de bord Discovery');
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  if (loading && !data) {
    return (
      <div className="flex items-center justify-center py-16 text-sm text-slate-500 dark:text-slate-400">
        <RefreshCw className="w-4 h-4 animate-spin mr-2" />
        Calcul des sélections à partir de vos données locales…
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-8 text-center text-sm text-slate-500">
        Impossible de charger Discovery pour le moment.
      </div>
    );
  }

  const { stats_summary: s, discovery_progress: p, active_radio: radio } = data;
  const activeMoods = data.facets.moods.filter((m) => m.track_count > 0);

  return (
    <div className="space-y-8">
      {/* Header banner with real coverage metrics */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1 max-w-2xl">
            <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              Découverte musicale
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Sélections, radios et statistiques calculées hors connexion à partir de vos fichiers locaux et du catalogue Culture Chansonor.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onLaunchRadio('smart', {})}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold transition-colors"
            >
              <Radio className="w-4 h-4" />
              Radio intelligente
            </button>
            <button
              type="button"
              onClick={load}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              Actualiser
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Titres explorés
            </div>
            <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
              {p.explored_tracks} / {s.total_tracks}
            </div>
            <div className="mt-2 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-teal-500 transition-all"
                style={{ width: `${Math.min(100, Math.max(0, p.explored_percentage))}%` }}
              />
            </div>
          </div>

          <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Temps d’écoute
            </div>
            <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatTotalDuration(s.total_listened_seconds)}
            </div>
            <div className="mt-1 text-[11px] text-slate-500 tabular-nums">
              {s.significant_sessions} session{s.significant_sessions > 1 ? 's' : ''} significative{s.significant_sessions > 1 ? 's' : ''}
            </div>
          </div>

          <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
              À découvrir
            </div>
            <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
              {p.unexplored_tracks}
            </div>
            <div className="mt-1 text-[11px] text-slate-500 tabular-nums">
              {p.unexplored_artists} artiste{p.unexplored_artists > 1 ? 's' : ''} · {p.unexplored_albums} album{p.unexplored_albums > 1 ? 's' : ''}
            </div>
          </div>

          <button
            type="button"
            onClick={() => onNavigateTab(radio ? 'radios' : 'smart_playlists')}
            className="text-left rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 hover:border-teal-400/60 p-3.5 transition-colors"
          >
            <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {radio ? 'Radio active' : 'Accès rapide'}
            </div>
            <div className="mt-1 text-sm font-semibold text-teal-700 dark:text-teal-300 truncate">
              {radio ? radio.name : 'Playlists intelligentes'}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              {radio ? `${radio.tracks.length} pistes prêtes à reprendre` : '12 sélections dynamiques'}
            </div>
          </button>
        </div>

        {/* Active radio quick resume strip */}
        {radio && radio.tracks.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-teal-200 dark:border-teal-800/60 bg-teal-50/70 dark:bg-teal-500/10 px-4 py-3">
            <div className="flex items-center gap-3 min-w-0">
              <Radio className="w-4 h-4 text-teal-600 dark:text-teal-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-teal-900 dark:text-teal-200 truncate">
                  Reprendre : {radio.name}
                </div>
                <div className="text-[11px] text-teal-700 dark:text-teal-400 tabular-nums">
                  {radio.tracks.length} titres locaux prêts
                </div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onPlayAll(radio.tracks, false, 'radio')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                Lancer
              </button>
              <button
                type="button"
                onClick={() => onNavigateTab('radios')}
                className="px-3 py-1.5 rounded-lg border border-teal-300 dark:border-teal-700 text-xs font-medium text-teal-800 dark:text-teal-200 hover:bg-teal-100 dark:hover:bg-teal-500/20"
              >
                Ouvrir les radios
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Empty library notice */}
      {s.total_tracks === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center space-y-2">
          <Compass className="w-8 h-8 mx-auto text-slate-400" />
          <h2 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
            Aucun morceau local indexé pour l’instant
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
            Ajoutez vos dossiers musicaux dans Paramètres pour activer les radios locales, les statistiques réelles et les playlists intelligentes. Les jeux et quiz basés sur le catalogue Culture restent accessibles dès son import.
          </p>
        </div>
      )}

      {/* Resume listening */}
      <TrackStripSection
        title="Reprendre l’écoute"
        subtitle="Derniers morceaux présents dans votre historique local"
        tracks={data.resume_listening}
        source="discovery_home"
        currentTrackId={currentTrackId}
        onPlayTrack={onPlayTrack}
        onToggleFavorite={onToggleFavorite}
        emptyText="Aucune session d’écoute enregistrée pour le moment. Lancez un morceau pour démarrer votre historique."
      />

      {/* Recent artists & albums */}
      {(data.recent_artists.length > 0 || data.recent_albums.length > 0) && (
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {data.recent_artists.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Artistes récemment écoutés
                </h2>
                <button
                  type="button"
                  onClick={() => onNavigateTab('history')}
                  className="inline-flex items-center gap-1 text-xs text-teal-600 dark:text-teal-400 hover:underline"
                >
                  <History className="w-3.5 h-3.5" />
                  Historique
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {data.recent_artists.map((artist) => (
                  <button
                    key={artist.id}
                    type="button"
                    onClick={() => onOpenLocalArtist(artist.id)}
                    className="flex items-center gap-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] px-3 py-2.5 text-left hover:border-teal-400/60 transition-colors"
                  >
                    <Mic2 className="w-4 h-4 text-teal-600 dark:text-teal-400 shrink-0" />
                    <span className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                      {artist.name}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {data.recent_albums.length > 0 && (
            <div className="space-y-3">
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Albums récemment écoutés
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {data.recent_albums.map((album) => (
                  <button
                    key={album.id}
                    type="button"
                    onClick={() => onOpenLocalAlbum(album.id)}
                    className="flex items-center gap-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-2 text-left hover:border-teal-400/60 transition-colors"
                  >
                    <AlbumArtwork albumId={album.id} title={album.title} subtitle={album.artist} size="sm" />
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                        {album.title}
                      </div>
                      <div className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {album.artist || 'Artiste inconnu'}{album.year ? ` · ${album.year}` : ''}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {/* Suggestions based on favorites / plays */}
      {data.favorite_suggestions.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Suggestions à partir de vos favoris
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Recommandations locales explicables, croisant vos goûts et le catalogue Culture
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigateTab('recommendations')}
              className="text-xs font-medium text-teal-600 dark:text-teal-400 hover:underline whitespace-nowrap"
            >
              Tout voir
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {data.favorite_suggestions.slice(0, 8).map((rec) => {
              const allRecTracks = data.favorite_suggestions.map((r) => r.track);
              return (
                <div
                  key={rec.track.id}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-3 flex flex-col gap-2 hover:border-teal-400/50 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={() => onPlayTrack(rec.track, allRecTracks, 'recommendation')}
                      className="shrink-0"
                    >
                      <AlbumArtwork albumId={rec.track.album_id} title={rec.track.album || rec.track.title} subtitle={rec.track.artist} size="sm" />
                    </button>
                    <div className="min-w-0 flex-1">
                      <button
                        type="button"
                        onClick={() => onPlayTrack(rec.track, allRecTracks, 'recommendation')}
                        className="block w-full text-left truncate text-sm font-medium text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400"
                      >
                        {rec.track.title}
                      </button>
                      <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {rec.track.artist || 'Artiste inconnu'}
                      </p>
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-600 dark:text-slate-400 line-clamp-2">
                    {rec.reason}
                  </p>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Latest discoveries, Often played, Rediscover */}
      <TrackStripSection
        title="Vos dernières découvertes"
        subtitle="Fichiers récemment indexés sur vos disques"
        tracks={data.latest_discoveries}
        source="discovery_home"
        currentTrackId={currentTrackId}
        onPlayTrack={onPlayTrack}
        onToggleFavorite={onToggleFavorite}
      />

      <TrackStripSection
        title="Titres que vous écoutez souvent"
        subtitle="Classés par nombre d’écoutes locales"
        tracks={data.often_played}
        source="discovery_home"
        currentTrackId={currentTrackId}
        onPlayTrack={onPlayTrack}
        onToggleFavorite={onToggleFavorite}
      />

      <TrackStripSection
        title="Redécouvrir votre bibliothèque"
        subtitle="Morceaux jamais écoutés ou délaissés depuis plus de 60 jours"
        tracks={data.rediscover}
        source="discovery_home"
        currentTrackId={currentTrackId}
        onPlayTrack={onPlayTrack}
        onToggleFavorite={onToggleFavorite}
      />

      {/* Quick radio selections by decade / style / mood */}
      {(data.facets.decades.length > 0 || data.facets.styles.length > 0 || activeMoods.length > 0) && (
        <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {data.facets.decades.length > 0 && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                <Calendar className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                Sélections par décennie
              </div>
              <div className="flex flex-wrap gap-2">
                {data.facets.decades.map((d) => (
                  <button
                    key={d.decade}
                    type="button"
                    onClick={() => onLaunchRadio('decade', { decade: d.decade })}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-300 hover:border-teal-500 hover:text-teal-700 dark:hover:text-teal-300 tabular-nums transition-colors"
                  >
                    {d.label} ({d.track_count})
                  </button>
                ))}
              </div>
            </div>
          )}

          {data.facets.styles.length > 0 && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                <ListMusic className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                Sélections par style
              </div>
              <div className="flex flex-wrap gap-2">
                {data.facets.styles.map((st) => (
                  <button
                    key={st.name}
                    type="button"
                    onClick={() => onLaunchRadio('style', { style: st.name })}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-300 hover:border-teal-500 hover:text-teal-700 dark:hover:text-teal-300 tabular-nums transition-colors"
                  >
                    {st.name} ({st.track_count})
                  </button>
                ))}
              </div>
            </div>
          )}

          {activeMoods.length > 0 && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                <Sparkles className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                Sélections par ambiance
              </div>
              <div className="flex flex-wrap gap-2">
                {activeMoods.map((m) => (
                  <button
                    key={m.name}
                    type="button"
                    onClick={() => onLaunchRadio('mood', { mood: m.name })}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium capitalize text-slate-700 dark:text-slate-300 hover:border-teal-500 hover:text-teal-700 dark:hover:text-teal-300 tabular-nums transition-colors"
                  >
                    {m.name} ({m.track_count})
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {/* Culture linked picks */}
      {(data.culture_picks.length > 0 || data.culture_artist_discoveries.length > 0) && (
        <section className="space-y-4">
          <div className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-teal-600 dark:text-teal-400" />
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Découvertes issues du catalogue Culture
            </h2>
          </div>

          {data.culture_picks.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {data.culture_picks.map((pick) => {
                const context = data.culture_picks.map((c) => c.track);
                return (
                  <div
                    key={pick.culture_song_id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-3 flex flex-col gap-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <button
                          type="button"
                          onClick={() => onOpenCultureSong(pick.culture_song_id)}
                          className="block truncate text-sm font-semibold text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400 text-left"
                        >
                          {pick.title}
                        </button>
                        <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                          {pick.artist_name || 'Catalogue Chansonor'}{pick.year ? ` · ${pick.year}` : ''}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => onPlayTrack(pick.track, context, 'culture_discovery')}
                        className="shrink-0 p-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white"
                        title="Lire le fichier local"
                      >
                        <Play className="w-3.5 h-3.5 fill-current" />
                      </button>
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400">
                      {[pick.style, pick.has_analysis ? 'Analyse disponible' : null].filter(Boolean).join(' · ') || 'Fiche Culture reliée'}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {data.culture_artist_discoveries.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {data.culture_artist_discoveries.map((ca) => (
                <button
                  key={ca.culture_artist_id}
                  type="button"
                  onClick={() => onOpenCultureArtist(ca.culture_artist_id)}
                  className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-3.5 hover:border-teal-400/60 transition-colors space-y-1"
                >
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                    <Disc3 className="w-4 h-4 text-teal-600 dark:text-teal-400 shrink-0" />
                    <span className="truncate">{ca.name}</span>
                  </div>
                  {ca.region && <div className="text-xs text-slate-500">{ca.region}</div>}
                  <p className="text-xs text-slate-600 dark:text-slate-400 line-clamp-2">{ca.reason}</p>
                </button>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
