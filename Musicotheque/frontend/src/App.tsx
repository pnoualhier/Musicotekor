import { useCallback, useEffect, useRef, useState } from 'react';
import { RefreshCw, WifiOff } from 'lucide-react';
import { GlobalSearchBar } from './components/GlobalSearchBar';
import { PlayerBar } from './components/PlayerBar';
import { PlaylistPickerModal } from './components/PlaylistPickerModal';
import { QueueDrawer } from './components/QueueDrawer';
import { Sidebar } from './components/Sidebar';
import { TagEditorModal } from './components/TagEditorModal';
import { ToastContainer } from './components/ToastContainer';
import { api } from './services/api';
import { wsClient } from './services/websocket';
import type {
  LibraryStats,
  NavSection,
  PlayerStatus,
  PlaylistSummary,
  QueueSnapshot,
  RepeatMode,
  ScannerProgress,
  ToastMessage,
  Track,
  WatcherStatus,
  WsEnvelope,
} from './types/musicotheque';
import { AlbumsView } from './views/AlbumsView';
import { AllMusicView } from './views/AllMusicView';
import { ArtistsView } from './views/ArtistsView';
import { CultureView, type CultureDeepLink } from './views/CultureView';
import { DiscoveryView } from './views/DiscoveryView';
import { FavoritesView } from './views/FavoritesView';
import { GenresView } from './views/GenresView';
import { HomeView } from './views/HomeView';
import { PlaylistsView } from './views/PlaylistsView';
import { SettingsView } from './views/SettingsView';
import { SystemView } from './views/SystemView';

const THEME_STORAGE_KEY = 'musicotheque-theme';

function loadInitialTheme(): 'dark' | 'light' {
  if (typeof window === 'undefined') return 'dark';
  const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
  return stored === 'light' ? 'light' : 'dark';
}

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>(loadInitialTheme);
  const [section, setSection] = useState<NavSection>('home');
  const [musicSearchSeed, setMusicSearchSeed] = useState('');
  const [selectedArtistId, setSelectedArtistId] = useState<number | null>(null);
  const [selectedAlbumId, setSelectedAlbumId] = useState<number | null>(null);
  const [selectedPlaylistId, setSelectedPlaylistId] = useState<number | null>(null);
  const [cultureDeepLink, setCultureDeepLink] = useState<CultureDeepLink | null>(null);

  const [backendReachable, setBackendReachable] = useState<boolean | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [stats, setStats] = useState<LibraryStats | null>(null);
  const [recentAdded, setRecentAdded] = useState<Track[]>([]);
  const [recentPlayed, setRecentPlayed] = useState<Track[]>([]);
  const [playlists, setPlaylists] = useState<PlaylistSummary[]>([]);
  const [playerStatus, setPlayerStatus] = useState<PlayerStatus | null>(null);
  const [queue, setQueue] = useState<QueueSnapshot | null>(null);
  const [queueOpen, setQueueOpen] = useState(false);
  const [scannerProgress, setScannerProgress] = useState<ScannerProgress | null>(null);
  const [watcherStatus, setWatcherStatus] = useState<WatcherStatus | null>(null);
  const [pickerTrack, setPickerTrack] = useState<Track | null>(null);
  const [editingTrack, setEditingTrack] = useState<Track | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [refreshToken, setRefreshToken] = useState(0);

  const toastTimersRef = useRef<Map<string, number>>(new Map());

  // Sync dark/light class on <html>
  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  }, [theme]);

  const dismissToast = useCallback((id: string) => {
    const timer = toastTimersRef.current.get(id);
    if (timer) {
      window.clearTimeout(timer);
      toastTimersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const notify = useCallback(
    (tone: ToastMessage['tone'], title: string, detail?: string) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-4), { id, tone, title, detail }]);
      const timer = window.setTimeout(() => {
        dismissToast(id);
      }, tone === 'error' ? 7000 : 4500);
      toastTimersRef.current.set(id, timer);
    },
    [dismissToast]
  );

  const handleError = useCallback(
    (msg: string) => {
      notify('error', 'Erreur', msg);
    },
    [notify]
  );

  const refreshLibraryData = useCallback(async () => {
    try {
      const [statsRes, addedRes, playedRes, plRes] = await Promise.all([
        api.getStats(),
        api.getTracks({ sort_by: 'indexed_at', sort_dir: 'desc', limit: 8 }),
        api.getTracks({ played_only: true, sort_by: 'last_played_at', sort_dir: 'desc', limit: 8 }),
        api.getPlaylists(),
      ]);
      setStats(statsRes);
      setWatcherStatus(statsRes.watcher);
      setRecentAdded(addedRes.items);
      setRecentPlayed(playedRes.items);
      setPlaylists(plRes.items);
      setBackendReachable(true);
    } catch {
      setBackendReachable(false);
    }
  }, []);

  const refreshPlayerAndQueue = useCallback(async () => {
    try {
      const [statusRes, queueRes] = await Promise.all([api.getPlayerStatus(), api.getQueue()]);
      setPlayerStatus(statusRes);
      setQueue(queueRes);
    } catch {
      // Handled by reachability state.
    }
  }, []);

  const bootstrap = useCallback(async () => {
    try {
      await api.health();
      setBackendReachable(true);
      await Promise.all([
        refreshLibraryData(),
        refreshPlayerAndQueue(),
        api.getScannerStatus().then((res) => {
          setScannerProgress(res.scanner);
          setWatcherStatus(res.watcher);
        }),
      ]);
    } catch {
      setBackendReachable(false);
    }
  }, [refreshLibraryData, refreshPlayerAndQueue]);

  useEffect(() => {
    bootstrap();

    const unsubStatus = wsClient.onStatusChange((connected) => {
      setWsConnected(connected);
      if (connected) {
        setBackendReachable(true);
      }
    });

    const unsubEvents = wsClient.subscribe((envelope: WsEnvelope) => {
      const { event, data } = envelope;
      if (event === 'connected' && data && typeof data === 'object') {
        const payload = data as {
          scanner?: ScannerProgress;
          watcher?: WatcherStatus;
          player?: PlayerStatus;
        };
        if (payload.scanner) setScannerProgress(payload.scanner);
        if (payload.watcher) setWatcherStatus(payload.watcher);
        if (payload.player) setPlayerStatus(payload.player);
        refreshLibraryData();
        refreshPlayerAndQueue();
        return;
      }

      if (event === 'player_state' && data) {
        setPlayerStatus(data as PlayerStatus);
        refreshPlayerAndQueue();
        return;
      }

      if (event === 'scan_progress' && data) {
        setScannerProgress(data as ScannerProgress);
        return;
      }

      if (event === 'scan_completed' && data) {
        const completed = data as ScannerProgress;
        setScannerProgress(completed);
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
        notify(
          completed.phase === 'cancelled' ? 'warning' : 'success',
          completed.phase === 'cancelled' ? 'Analyse annulée' : 'Analyse terminée',
          `${completed.added} ajouté(s) · ${completed.updated} mis à jour · ${completed.missing} absent(s)`
        );
        return;
      }

      if (event === 'watcher_event' && data && typeof data === 'object') {
        const ev = data as { type?: string; path?: string; dest_path?: string; error?: string; outcome?: string };
        const shortName = (ev.dest_path || ev.path || '').split('/').pop() || undefined;
        if (ev.type === 'created' && ev.outcome === 'added') {
          notify('info', 'Nouveau morceau détecté', shortName);
        } else if (ev.type === 'modified' && ev.outcome === 'updated') {
          notify('info', 'Morceau modifié', shortName);
        } else if (ev.type === 'deleted' && ev.outcome === 'missing') {
          notify('warning', 'Morceau supprimé ou déplacé', shortName);
        } else if (ev.type === 'moved') {
          notify('info', 'Morceau renommé ou déplacé', shortName);
        } else if (ev.type === 'location_disconnected' || ev.type === 'location_unavailable') {
          notify('warning', 'Disque déconnecté ou inaccessible', ev.error || ev.path);
        } else if (ev.type === 'location_reconnected') {
          notify('success', 'Disque reconnecté', ev.path);
        } else if (ev.type === 'inotify_limit' || ev.type === 'watcher_error') {
          notify('error', 'Erreur de surveillance', ev.error);
        }
        api
          .getScannerStatus()
          .then((res) => setWatcherStatus(res.watcher))
          .catch(() => undefined);
        return;
      }

      if (event === 'library_notification') {
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
      }
    });

    wsClient.connect();
    return () => {
      unsubStatus();
      unsubEvents();
      wsClient.disconnect();
    };
  }, [bootstrap, notify, refreshLibraryData, refreshPlayerAndQueue]);

  // Playback handlers
  const handlePlayTrack = useCallback(
    async (track: Track, contextTracks: Track[], source?: string) => {
      try {
        const queueIds = contextTracks.map((t) => t.id);
        const startIdx = Math.max(0, queueIds.indexOf(track.id));
        const st = await api.play({
          track_id: track.id,
          queue_ids: queueIds.length > 0 ? queueIds : [track.id],
          start_index: startIdx,
          source: source || 'library',
        });
        setPlayerStatus(st);
        const q = await api.getQueue();
        setQueue(q);
        refreshLibraryData();
      } catch (err) {
        notify('error', 'Lecture impossible', err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData]
  );

  const handlePlayAll = useCallback(
    async (tracks: Track[], shuffle: boolean, source?: string) => {
      if (tracks.length === 0) return;
      try {
        await api.setShuffle(shuffle);
        const firstIdx = shuffle ? Math.floor(Math.random() * tracks.length) : 0;
        const ids = tracks.map((t) => t.id);
        const st = await api.play({
          track_id: ids[firstIdx],
          queue_ids: ids,
          start_index: firstIdx,
          source: source || 'library',
        });
        setPlayerStatus(st);
        const q = await api.getQueue();
        setQueue(q);
      } catch (err) {
        notify('error', 'Lecture impossible', err instanceof Error ? err.message : undefined);
      }
    },
    [notify]
  );

  const handlePlayQueueIndex = useCallback(
    async (index: number, track: Track) => {
      try {
        const items = queue?.items ?? [track.id];
        const st = await api.play({ track_id: track.id, queue_ids: items, start_index: index });
        setPlayerStatus(st);
      } catch (err) {
        notify('error', 'Lecture impossible', err instanceof Error ? err.message : undefined);
      }
    },
    [queue, notify]
  );

  const handlePlayPause = useCallback(async () => {
    try {
      if (!playerStatus) return;
      const st = playerStatus.state === 'playing' ? await api.pause() : await api.play();
      setPlayerStatus(st);
    } catch (err) {
      notify('error', 'Erreur lecteur', err instanceof Error ? err.message : undefined);
    }
  }, [playerStatus, notify]);

  const handleStop = useCallback(async () => {
    try {
      setPlayerStatus(await api.stop());
    } catch (err) {
      notify('error', 'Erreur arrêt', err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const handleNext = useCallback(async () => {
    try {
      setPlayerStatus(await api.next());
    } catch (err) {
      notify('error', 'Piste suivante impossible', err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const handlePrevious = useCallback(async () => {
    try {
      setPlayerStatus(await api.previous());
    } catch (err) {
      notify('error', 'Piste précédente impossible', err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const handleSeek = useCallback(async (pos: number) => {
    try {
      setPlayerStatus(await api.seek(pos));
    } catch {
      // Ignore transient seek errors.
    }
  }, []);

  const handleVolumeChange = useCallback(async (vol: number) => {
    try {
      setPlayerStatus(await api.setVolume(vol));
    } catch {
      // Ignore transient volume errors.
    }
  }, []);

  const handleToggleShuffle = useCallback(async () => {
    try {
      const st = await api.setShuffle(!(playerStatus?.shuffle ?? false));
      setPlayerStatus(st);
    } catch {
      // Ignore.
    }
  }, [playerStatus?.shuffle]);

  const handleCycleRepeat = useCallback(async (mode: RepeatMode) => {
    try {
      setPlayerStatus(await api.setRepeat(mode));
    } catch {
      // Ignore.
    }
  }, []);

  const handleAddToQueue = useCallback(
    async (track: Track) => {
      try {
        const updatedQueue = await api.addToQueue([track.id]);
        setQueue(updatedQueue);
        setPlayerStatus((prev) => (prev ? { ...prev, queue_length: updatedQueue.length } : prev));
        notify('success', 'Ajouté à la file d’attente', track.title);
      } catch (err) {
        notify('error', 'Ajout à la file impossible', err instanceof Error ? err.message : undefined);
      }
    },
    [notify]
  );

  const handleRemoveFromQueue = useCallback(async (index: number) => {
    try {
      const updatedQueue = await api.removeFromQueue(index);
      setQueue(updatedQueue);
      setPlayerStatus((prev) => (prev ? { ...prev, queue_length: updatedQueue.length } : prev));
    } catch {
      // Ignore.
    }
  }, []);

  const handleClearQueue = useCallback(async () => {
    try {
      const updatedQueue = await api.clearQueue();
      setQueue(updatedQueue);
      const st = await api.getPlayerStatus();
      setPlayerStatus(st);
    } catch {
      // Ignore.
    }
  }, []);

  const handleToggleFavorite = useCallback(
    async (track: Track) => {
      try {
        const updated = await api.setFavorite(track.id, !track.is_favorite);
        setPlayerStatus((prev) =>
          prev && prev.current_track?.id === track.id
            ? { ...prev, current_track: { ...prev.current_track, is_favorite: updated.is_favorite } }
            : prev
        );
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
        notify(
          'info',
          updated.is_favorite ? 'Ajouté aux favoris' : 'Retiré des favoris',
          updated.title
        );
      } catch (err) {
        notify('error', 'Favori non enregistré', err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData]
  );

  const handleAddTrackToPlaylist = useCallback(
    async (playlistId: number, trackId: number) => {
      try {
        await api.addTracksToPlaylist(playlistId, [trackId]);
        const pl = playlists.find((p) => p.id === playlistId);
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
        notify('success', 'Ajouté à la playlist', pl?.name);
      } catch (err) {
        notify('error', 'Ajout playlist impossible', err instanceof Error ? err.message : undefined);
      }
    },
    [playlists, notify, refreshLibraryData]
  );

  const handleCreatePlaylistAndAdd = useCallback(
    async (name: string, trackId: number) => {
      try {
        const created = await api.createPlaylist(name);
        await api.addTracksToPlaylist(created.id, [trackId]);
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
        notify('success', 'Playlist créée et morceau ajouté', created.name);
      } catch (err) {
        notify('error', 'Création playlist impossible', err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData]
  );

  const handleStartQuickScan = useCallback(async () => {
    try {
      await api.startScan({ full_rebuild: false });
      notify('info', 'Analyse incrémentale lancée');
    } catch (err) {
      notify('warning', 'Scan indisponible', err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const currentTrackId = playerStatus?.current_track?.id ?? null;
  const isPlaying = playerStatus?.state === 'playing';

  return (
    <div className="h-screen flex flex-col bg-[#F7F8FA] dark:bg-[#0B0D12] text-slate-900 dark:text-slate-100 overflow-hidden">
      <div className="flex flex-1 min-h-0 overflow-hidden">
        <Sidebar
          activeSection={section}
          onSelect={(next) => {
            setSection(next);
            if (next === 'music') setMusicSearchSeed('');
          }}
          theme={theme}
          onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
          wsConnected={wsConnected}
          watcherStatus={watcherStatus}
          favoritesCount={stats?.total_favorites ?? 0}
          playlistsCount={stats?.total_playlists ?? playlists.length}
        />

        <div className="flex-1 flex flex-col min-w-0 min-h-0">
          {/* Clean global search header */}
          <header className="h-16 shrink-0 px-6 flex items-center justify-between gap-6 border-b border-slate-200/80 dark:border-slate-800/70 bg-white/80 dark:bg-[#0F1218]/90 backdrop-blur">
            <GlobalSearchBar
              onPlayTrack={handlePlayTrack}
              onSelectArtist={(artistId) => {
                setSelectedArtistId(artistId);
                setSection('artists');
              }}
              onSelectAlbum={(albumId) => {
                setSelectedAlbumId(albumId);
                setSection('albums');
              }}
              onSelectCultureArtist={(artistId) => {
                setCultureDeepLink({ tab: 'artists', artistId, nonce: Date.now() });
                setSection('culture');
              }}
              onSelectCultureAlbum={(albumId) => {
                setCultureDeepLink({ tab: 'albums', albumId, nonce: Date.now() });
                setSection('culture');
              }}
              onSelectCultureSong={(songId) => {
                setCultureDeepLink({ tab: 'songs', songId, nonce: Date.now() });
                setSection('culture');
              }}
              onSelectCultureArticle={(articleId) => {
                setCultureDeepLink({ tab: 'encyclopedia', articleId, nonce: Date.now() });
                setSection('culture');
              }}
              onShowAllResults={(q) => {
                setMusicSearchSeed(q);
                setSection('music');
              }}
            />
            {scannerProgress?.running && (
              <div className="hidden sm:flex items-center gap-2 text-xs text-teal-700 dark:text-teal-300 font-medium whitespace-nowrap">
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                <span className="tabular-nums">Analyse : {scannerProgress.discovered} fichiers</span>
              </div>
            )}
          </header>

          {/* Offline warning banner when local backend isn't reachable */}
          {backendReachable === false && (
            <div className="shrink-0 mx-6 mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 px-4 py-3 text-xs text-amber-800 dark:text-amber-200">
              <span className="flex items-center gap-2 font-medium">
                <WifiOff className="w-4 h-4 shrink-0" />
                Backend local Musicothèque inaccessible (http://127.0.0.1:8765). Démarrez-le pour afficher votre bibliothèque.
              </span>
              <button
                type="button"
                onClick={() => {
                  bootstrap();
                  wsClient.connect();
                }}
                className="px-3 py-1 rounded-md border border-amber-400/70 dark:border-amber-700 font-semibold hover:bg-amber-100 dark:hover:bg-amber-500/20 whitespace-nowrap"
              >
                Réessayer
              </button>
            </div>
          )}

          {playerStatus?.restore_warning && (
            <div className="shrink-0 mx-6 mt-3 flex items-center justify-between gap-3 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200">
              <span>{playerStatus.restore_warning}</span>
            </div>
          )}

          {/* Main scrollable view area */}
          <main className="flex-1 overflow-y-auto px-6 py-6">
            {section === 'home' && (
              <HomeView
                stats={stats}
                recentAdded={recentAdded}
                recentPlayed={recentPlayed}
                playlists={playlists}
                currentTrackId={currentTrackId}
                onPlayTrack={handlePlayTrack}
                onOpenPlaylist={(playlistId) => {
                  setSelectedPlaylistId(playlistId);
                  setSection('playlists');
                }}
                onNavigate={setSection}
                onStartQuickScan={handleStartQuickScan}
              />
            )}

            {section === 'music' && (
              <AllMusicView
                initialSearch={musicSearchSeed}
                stats={stats}
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onEditMetadata={setEditingTrack}
                onError={handleError}
              />
            )}

            {section === 'artists' && (
              <ArtistsView
                initialArtistId={selectedArtistId}
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onError={handleError}
              />
            )}

            {section === 'albums' && (
              <AlbumsView
                initialAlbumId={selectedAlbumId}
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onError={handleError}
              />
            )}

            {section === 'genres' && (
              <GenresView
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onError={handleError}
              />
            )}

            {section === 'playlists' && (
              <PlaylistsView
                playlists={playlists}
                initialPlaylistId={selectedPlaylistId}
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlaylistsChanged={() => {
                  setRefreshToken((n) => n + 1);
                  refreshLibraryData();
                }}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onNotify={notify}
              />
            )}

            {section === 'favorites' && (
              <FavoritesView
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onError={handleError}
              />
            )}

            {section === 'culture' && (
              <CultureView
                deepLink={cultureDeepLink}
                refreshToken={refreshToken}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onAddToQueue={handleAddToQueue}
                onToggleFavorite={handleToggleFavorite}
                onOpenPlaylistPicker={setPickerTrack}
                onSearchInLibrary={(q) => {
                  setMusicSearchSeed(q);
                  setSection('music');
                }}
                onNotify={notify}
                onError={handleError}
              />
            )}

            {section === 'discovery' && (
              <DiscoveryView
                refreshToken={refreshToken}
                currentTrackId={currentTrackId}
                onPlayTrack={handlePlayTrack}
                onPlayAll={handlePlayAll}
                onAddToQueue={handleAddToQueue}
                onToggleFavorite={handleToggleFavorite}
                onOpenPlaylistPicker={setPickerTrack}
                onOpenLocalArtist={(artistId) => {
                  setSelectedArtistId(artistId);
                  setSection('artists');
                }}
                onOpenLocalAlbum={(albumId) => {
                  setSelectedAlbumId(albumId);
                  setSection('albums');
                }}
                onOpenCultureArtist={(artistId) => {
                  setCultureDeepLink({ tab: 'artists', artistId, nonce: Date.now() });
                  setSection('culture');
                }}
                onOpenCultureSong={(songId) => {
                  setCultureDeepLink({ tab: 'songs', songId, nonce: Date.now() });
                  setSection('culture');
                }}
                onNotify={notify}
                onError={handleError}
              />
            )}

            {section === 'settings' && (
              <SettingsView
                scannerProgress={scannerProgress}
                watcherStatus={watcherStatus}
                activeEngine={playerStatus?.engine.name ?? 'auto'}
                refreshToken={refreshToken}
                onLibraryChanged={() => {
                  setRefreshToken((n) => n + 1);
                  refreshLibraryData();
                }}
                onNotify={notify}
              />
            )}

            {section === 'system' && <SystemView onNotify={notify} />}
          </main>
        </div>

        <QueueDrawer
          open={queueOpen}
          queue={queue}
          currentTrackId={currentTrackId}
          isPlaying={isPlaying}
          onClose={() => setQueueOpen(false)}
          onPlayIndex={handlePlayQueueIndex}
          onRemoveIndex={handleRemoveFromQueue}
          onClear={handleClearQueue}
        />
      </div>

      <PlayerBar
        status={playerStatus}
        queueOpen={queueOpen}
        onToggleQueue={() => setQueueOpen((prev) => !prev)}
        onPlayPause={handlePlayPause}
        onStop={handleStop}
        onNext={handleNext}
        onPrevious={handlePrevious}
        onSeek={handleSeek}
        onVolumeChange={handleVolumeChange}
        onToggleShuffle={handleToggleShuffle}
        onCycleRepeat={handleCycleRepeat}
        onToggleFavorite={handleToggleFavorite}
      />

      <PlaylistPickerModal
        track={pickerTrack}
        playlists={playlists}
        onClose={() => setPickerTrack(null)}
        onSelect={handleAddTrackToPlaylist}
        onCreateAndAdd={handleCreatePlaylistAndAdd}
      />

      <TagEditorModal
        track={editingTrack}
        onClose={() => setEditingTrack(null)}
        onSaved={(updated, fields) => {
          setRefreshToken((n) => n + 1);
          refreshLibraryData();
          notify('success', 'Tags enregistrés', `${updated.title} (${fields.length} champ(s))`);
        }}
        onError={handleError}
      />

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
