import { tr, trn } from '../i18n';
import { FolderPlus, ListMusic, Play, RefreshCw } from 'lucide-react';
import { AlbumArtwork } from '../components/AlbumArtwork';
import type { LibraryStats, NavSection, PlaylistSummary, Track } from '../types/musicotheque';
import { formatDuration, formatTotalDuration } from '../utils/format';

interface HomeViewProps {
  stats: LibraryStats | null;
  recentAdded: Track[];
  recentPlayed: Track[];
  playlists: PlaylistSummary[];
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[]) => void;
  onOpenPlaylist: (playlistId: number) => void;
  onNavigate: (section: NavSection) => void;
  onStartQuickScan: () => void;
}

export function HomeView({
  stats,
  recentAdded,
  recentPlayed,
  playlists,
  currentTrackId,
  onPlayTrack,
  onOpenPlaylist,
  onNavigate,
  onStartQuickScan,
}: HomeViewProps) {
  const isEmpty = !stats || (stats.total_tracks === 0 && stats.total_locations === 0);

  return (
    <div className="space-y-8 max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Accueil')}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            {stats && stats.total_tracks > 0
              ? tr('{total_tracks} morceaux · {total_duration_seconds} d\'écoute locale', { total_tracks: stats.total_tracks, total_duration_seconds: formatTotalDuration(stats.total_duration_seconds) })
              : tr('Bibliothèque musicale locale en lecture seule')}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          {stats && stats.total_locations > 0 && (
            <button
              type="button"
              onClick={onStartQuickScan}
              className="computer-only inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors whitespace-nowrap"
            >
              <RefreshCw className="w-3.5 h-3.5" />{tr('Actualiser l\'index')}</button>
          )}
          <button
            type="button"
            onClick={() => onNavigate('settings')}
            className="computer-only inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold transition-colors whitespace-nowrap"
          >
            <FolderPlus className="w-3.5 h-3.5" />{tr('Gérer les dossiers')}</button>
        </div>
      </div>

      {/* Real SQLite counters */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {[
          { label: tr('Morceaux'), value: stats?.total_tracks ?? 0, target: 'music' as NavSection },
          { label: tr('Artistes'), value: stats?.total_artists ?? 0, target: 'artists' as NavSection },
          { label: tr('Albums'), value: stats?.total_albums ?? 0, target: 'albums' as NavSection },
          { label: tr('Genres'), value: stats?.total_genres ?? 0, target: 'genres' as NavSection },
          { label: tr('Emplacements'), value: stats?.total_locations ?? 0, target: 'settings' as NavSection },
        ].map((metric) => (
          <button
            key={metric.label}
            type="button"
            onClick={() => onNavigate(metric.target)}
            className={`${metric.target === 'settings' ? 'computer-only ' : ''}text-left rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] px-4 py-3.5 hover:border-teal-500/50 transition-colors`}
          >
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{metric.label}</p>
            <p className="text-2xl font-bold font-mono-tabular text-slate-900 dark:text-slate-100 mt-1">
              {metric.value}
            </p>
          </button>
        ))}
      </div>

      {isEmpty ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-800 bg-white/50 dark:bg-[#12151C]/50 px-6 py-12 text-center space-y-3">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{tr('Aucun dossier musical configuré')}</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-lg mx-auto">{tr('Ajoutez un ou plusieurs dossiers présents sur vos disques dans Paramètres. Musicothèque les indexera en lecture seule sans jamais déplacer ni modifier vos fichiers originaux.')}</p>
          <button
            type="button"
            onClick={() => onNavigate('settings')}
            className="computer-only inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold transition-colors"
          >
            <FolderPlus className="w-4 h-4" />{tr('Ajouter un dossier musical')}</button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Recently added */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Derniers morceaux ajoutés')}</h2>
              <button
                type="button"
                onClick={() => onNavigate('music')}
                className="text-xs font-medium text-teal-600 dark:text-teal-400 hover:underline"
              >{tr('Tout afficher')}</button>
            </div>
            {recentAdded.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400 py-6">{tr('Aucun morceau indexé pour le moment.')}</p>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800/70 rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] overflow-hidden">
                {recentAdded.map((track) => (
                  <button
                    key={track.id}
                    type="button"
                    onClick={() => onPlayTrack(track, recentAdded)}
                    className={`w-full group flex items-center gap-3 px-3.5 py-2.5 text-left transition-colors ${
                      track.id === currentTrackId
                        ? 'bg-teal-50/70 dark:bg-teal-500/10'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/45'
                    }`}
                  >
                    <AlbumArtwork albumId={track.album_id} title={track.album || track.title} subtitle={track.artist} size="xs" />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                        {track.title}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                        {track.artist || tr('Artiste inconnu')}
                        {track.album ? ` · ${track.album}` : ''}
                      </p>
                    </div>
                    <span className="text-xs font-mono-tabular text-slate-400 shrink-0 group-hover:hidden">
                      {formatDuration(track.duration_seconds)}
                    </span>
                    <Play className="w-4 h-4 text-teal-600 dark:text-teal-400 fill-current hidden group-hover:block shrink-0" />
                  </button>
                ))}
              </div>
            )}
          </section>

          {/* Recently played */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Récemment écoutés')}</h2>
            </div>
            {recentPlayed.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 px-5 py-8 text-center">
                <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Votre historique d\'écoute apparaîtra ici dès que vous lancerez un morceau.')}</p>
              </div>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800/70 rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] overflow-hidden">
                {recentPlayed.map((track) => (
                  <button
                    key={track.id}
                    type="button"
                    onClick={() => onPlayTrack(track, recentPlayed)}
                    className={`w-full group flex items-center gap-3 px-3.5 py-2.5 text-left transition-colors ${
                      track.id === currentTrackId
                        ? 'bg-teal-50/70 dark:bg-teal-500/10'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/45'
                    }`}
                  >
                    <AlbumArtwork albumId={track.album_id} title={track.album || track.title} subtitle={track.artist} size="xs" />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                        {track.title}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 truncate">{trn(track.play_count, '{artist} · {play_count} écoute', '{artist} · {play_count} écoutes', { artist: track.artist || tr('Artiste inconnu'), play_count: track.play_count })}</p>
                    </div>
                    <Play className="w-4 h-4 text-teal-600 dark:text-teal-400 fill-current opacity-0 group-hover:opacity-100 transition-opacity shrink-0" />
                  </button>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* Recent playlists */}
      {playlists.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Playlists récentes')}</h2>
            <button
              type="button"
              onClick={() => onNavigate('playlists')}
              className="text-xs font-medium text-teal-600 dark:text-teal-400 hover:underline"
            >{tr('Gérer les playlists')}</button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {playlists.slice(0, 4).map((pl) => (
              <button
                key={pl.id}
                type="button"
                onClick={() => onOpenPlaylist(pl.id)}
                className="flex items-center gap-3 rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-3.5 text-left hover:border-teal-500/50 transition-colors"
              >
                <div className="w-10 h-10 rounded-md bg-slate-100 dark:bg-slate-800 flex items-center justify-center shrink-0">
                  <ListMusic className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                    {pl.name}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                    {trn(pl.track_count, '{n} titre', '{n} titres', { n: pl.track_count })}
                  </p>
                </div>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
