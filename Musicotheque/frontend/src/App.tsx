import { tr, isPlural, trServer } from './i18n';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Menu, RefreshCw, WifiOff } from 'lucide-react';
import { EqualizerDialog } from './components/EqualizerDialog';
import { PersonalDialog } from './components/PersonalDialog';
import { GlobalSearchBar } from './components/GlobalSearchBar';
import { PlayerBar } from './components/PlayerBar';
import { PlaylistPickerModal } from './components/PlaylistPickerModal';
import { QueueDrawer } from './components/QueueDrawer';
import { Sidebar } from './components/Sidebar';
import { TagEditorModal } from './components/TagEditorModal';
import { ToastContainer } from './components/ToastContainer';
import { LyricsPanel } from './components/LyricsPanel';
import { discoveryApi } from './services/discoveryApi';
import { effectiveTheme, updateAppearance, useAppearance } from './utils/appearance';
import { isPhone } from './utils/phone';
import { useBrowserOutput } from './utils/useBrowserOutput';
import { api, newerStatus, stampStatus } from './services/api';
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
import { SEEK_STEP_SECONDS, VOLUME_STEP, usePlayerShortcuts, type PlayerShortcut } from './utils/shortcuts';
import { TrackActionsContext, type PlayStart, type TrackActions } from './utils/trackActions';
import { AlbumsView } from './views/AlbumsView';
import { AllMusicView } from './views/AllMusicView';
import { ArtistsView } from './views/ArtistsView';
import { CultureView, type CultureDeepLink } from './views/CultureView';
import { DiscoveryView } from './views/DiscoveryView';
import { FavoritesView } from './views/FavoritesView';
import { GenresView } from './views/GenresView';
import { MissingTracksView } from './views/MissingTracksView';
import { HomeView } from './views/HomeView';
import { PlaylistsView } from './views/PlaylistsView';
import { SettingsView } from './views/SettingsView';
import { SystemView } from './views/SystemView';

export default function App() {
  const theme = effectiveTheme(useAppearance().theme);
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
  const [playerStatus, setLatestStatus] = useState<PlayerStatus | null>(null);
  const setPlayerStatus = useCallback((next: PlayerStatus | null | ((shown: PlayerStatus | null) => PlayerStatus | null)) =>
    setLatestStatus((shown) => newerStatus(shown, typeof next === 'function' ? next(shown) : next)), []);
  const [queue, setQueue] = useState<QueueSnapshot | null>(null);
  const queueVersionRef = useRef<number | undefined>(undefined);
  const [menuOpen, setMenuOpen] = useState(false); // narrow screens only
  const [sidePanel, setSidePanel] = useState<'queue' | 'lyrics' | null>(null);
  const [equalizerOpen, setEqualizerOpen] = useState(false);
  const [personal, setPersonal] = useState<{ ids: number[]; title: string } | null>(null);
  const [scannerProgress, setScannerProgress] = useState<ScannerProgress | null>(null);
  const [watcherStatus, setWatcherStatus] = useState<WatcherStatus | null>(null);
  const [picker, setPicker] = useState<{ ids: number[]; label: string } | null>(null);
  const setPickerTrack = useCallback(
    (track: Track) => setPicker({ ids: [track.id], label: `${track.title}${track.artist ? ` · ${track.artist}` : ''}` }),
    []
  );
  const [editingTrack, setEditingTrack] = useState<Track | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [refreshToken, setRefreshToken] = useState(0);
  const [listenToken, setListenToken] = useState(0);

  const toastTimersRef = useRef<Map<string, number>>(new Map());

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
      notify('error', tr('Erreur'), msg);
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

  const storeQueue = useCallback((next: QueueSnapshot) => {
    queueVersionRef.current = next.version;
    setQueue(next);
  }, []);

  const refreshQueue = useCallback(async () => {
    try {
      storeQueue(await api.getQueue());
    } catch {
      // Handled by reachability state.
    }
  }, [storeQueue]);

  const resyncPosition = useCallback(async () => {
    try {
      setPlayerStatus(await api.getPlayerStatus());
    } catch {
      // Handled by reachability state.
    }
  }, []);

  const refreshPlayerAndQueue = useCallback(async () => {
    try {
      const [statusRes, queueRes] = await Promise.all([api.getPlayerStatus(), api.getQueue()]);
      setPlayerStatus(statusRes);
      storeQueue(queueRes);
    } catch {
      // Handled by reachability state.
    }
  }, [storeQueue]);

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
    let libraryTimer: number | undefined;
    bootstrap();

    const unsubStatus = wsClient.onStatusChange((connected) => {
      setWsConnected(connected);
      if (connected) setBackendReachable(true);
      // Was the access taken back? The answer 401 brings the pairing page (see services/api.ts).
      else if (isPhone) void api.health().catch(() => undefined);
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
        if (payload.player) setPlayerStatus(stampStatus(payload.player));
        refreshLibraryData();
        refreshPlayerAndQueue();
        return;
      }

      if (event === 'player_state' && data) {
        const next = stampStatus(data as PlayerStatus);
        setPlayerStatus(next);
        // The queue itself is only transferred again when its content changed.
        if (next.queue_version !== queueVersionRef.current) refreshQueue();
        else setQueue((prev) => (prev ? { ...prev, current_index: next.queue_index } : prev));
        return;
      }

      if (event === 'track_played') {
        setListenToken((n) => n + 1);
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
          completed.phase === 'cancelled' ? tr('Analyse annulée') : tr('Analyse terminée'),
          tr('{added} ajouté(s) · {updated} mis à jour · {missing} absent(s)', { added: completed.added, updated: completed.updated, missing: completed.missing })
        );
        return;
      }

      if (event === 'watcher_event' && data && typeof data === 'object') {
        const ev = data as { type?: string; count?: number; path?: string; dest_path?: string; error?: string; outcome?: string };
        const shortName = (ev.dest_path || ev.path || '').split('/').pop() || undefined;
        if (ev.type === 'batch') {
          notify('info', tr('{count} fichiers modifiés dans vos dossiers', { count: ev.count }));
        } else if (ev.type === 'created' && ev.outcome === 'added') {
          notify('info', tr('Nouveau morceau détecté'), shortName);
        } else if (ev.type === 'modified' && ev.outcome === 'updated') {
          notify('info', tr('Morceau modifié'), shortName);
        } else if (ev.type === 'deleted' && ev.outcome === 'missing') {
          notify('warning', tr('Morceau supprimé ou déplacé'), shortName);
        } else if (ev.type === 'moved') {
          notify('info', tr('Morceau renommé ou déplacé'), shortName);
        } else if (ev.type === 'location_disconnected' || ev.type === 'location_unavailable') {
          notify('warning', tr('Disque déconnecté ou inaccessible'), trServer(ev.error) || ev.path);
        } else if (ev.type === 'location_reconnected') {
          notify('success', tr('Disque reconnecté'), ev.path);
        } else if (ev.type === 'inotify_limit' || ev.type === 'watcher_error') {
          notify('error', tr('Erreur de surveillance'), trServer(ev.error) ?? undefined);
        }
        api
          .getScannerStatus()
          .then((res) => setWatcherStatus(res.watcher))
          .catch(() => undefined);
        return;
      }

      if (event === 'library_notification') {
        const note = data as { action?: string; keys?: string[] } | null;
        // Changing the theme, the columns or the language has nothing to do with the library.
        if (note?.action === 'settings_updated' && note.keys?.every((key) => key === 'appearance' || key === 'general')) return;
        // Several notifications in a row (files copied, tags edited) lead to one refresh.
        window.clearTimeout(libraryTimer);
        libraryTimer = window.setTimeout(() => {
          setRefreshToken((n) => n + 1);
          refreshLibraryData();
        }, 250);
      }
    });

    wsClient.connect();
    return () => {
      window.clearTimeout(libraryTimer);
      unsubStatus();
      unsubEvents();
      wsClient.disconnect();
    };
  }, [bootstrap, notify, refreshLibraryData, refreshPlayerAndQueue, refreshQueue]);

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
        storeQueue(q);
        refreshLibraryData();
      } catch (err) {
        notify('error', tr('Lecture impossible'), err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData, storeQueue]
  );

  const playIds = useCallback(
    async (ids: number[], start: PlayStart, source = 'library') => {
      if (ids.length === 0) return;
      try {
        if (typeof start !== 'number') await api.setShuffle(start === 'shuffle');
        const index = start === 'shuffle' ? Math.floor(Math.random() * ids.length) : start === 'inOrder' ? 0 : start;
        setPlayerStatus(await api.play({ track_id: ids[index], queue_ids: ids, start_index: index, source }));
        storeQueue(await api.getQueue());
        refreshLibraryData();
      } catch (err) {
        notify('error', tr('Lecture impossible'), err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData, storeQueue]
  );

  const handlePlayAll = useCallback(
    (tracks: Track[], shuffle: boolean, source?: string) =>
      playIds(tracks.map((t) => t.id), shuffle ? 'shuffle' : 'inOrder', source),
    [playIds]
  );

  const handlePlayQueueIndex = useCallback(
    async (index: number, track: Track) => {
      try {
        const items = queue?.items ?? [track.id];
        const st = await api.play({ track_id: track.id, queue_ids: items, start_index: index });
        setPlayerStatus(st);
      } catch (err) {
        notify('error', tr('Lecture impossible'), err instanceof Error ? err.message : undefined);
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
      notify('error', tr('Erreur lecteur'), err instanceof Error ? err.message : undefined);
    }
  }, [playerStatus, notify]);

  const handleStop = useCallback(async () => {
    try {
      setPlayerStatus(await api.stop());
    } catch (err) {
      notify('error', tr('Erreur arrêt'), err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const handleNext = useCallback(async () => {
    try {
      setPlayerStatus(await api.next());
    } catch (err) {
      notify('error', tr('Piste suivante impossible'), err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const handlePrevious = useCallback(async () => {
    try {
      setPlayerStatus(await api.previous());
    } catch (err) {
      notify('error', tr('Piste précédente impossible'), err instanceof Error ? err.message : undefined);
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
    // Shown at once, so that holding a key or dragging the slider never waits for the backend.
    setPlayerStatus((prev) => (prev ? { ...prev, volume: vol } : prev));
    try {
      await api.setVolume(vol); // the resulting state comes back in order through the WebSocket
    } catch {
      refreshPlayerAndQueue();
    }
  }, [refreshPlayerAndQueue]);

  const { elsewhere, listenHere } = useBrowserOutput(playerStatus, setPlayerStatus, {
    onPlayPause: handlePlayPause,
    onStop: handleStop,
    onNext: handleNext,
    onPrevious: handlePrevious,
    onSeek: handleSeek,
  });

  const handleToggleMute = useCallback(async () => {
    try {
      setPlayerStatus(await api.setMute());
    } catch (err) {
      notify('error', tr('Erreur lecteur'), err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const handleShortcut = useCallback(
    async (shortcut: PlayerShortcut) => {
      if (shortcut === 'play_pause') return handlePlayPause();
      if (shortcut === 'mute') return handleToggleMute();
      if (shortcut === 'volume_up' || shortcut === 'volume_down') {
        const delta = shortcut === 'volume_up' ? VOLUME_STEP : -VOLUME_STEP;
        return handleVolumeChange(Math.max(0, Math.min(100, (playerStatus?.volume ?? 80) + delta)));
      }
      if (!playerStatus?.current_track && !playerStatus?.queue_length) return;
      if (shortcut === 'next') return handleNext();
      if (shortcut === 'previous') return handlePrevious();
      try {
        // The real position lives in the backend: the last one received here may be old.
        const st = await api.getPlayerStatus();
        if (!st.current_track) return;
        const target = st.position_seconds + (shortcut === 'seek_forward' ? SEEK_STEP_SECONDS : -SEEK_STEP_SECONDS);
        if (st.duration_seconds > 0 && target >= st.duration_seconds) await handleNext();
        else await handleSeek(Math.max(0, target));
      } catch {
        // Ignore transient seek errors.
      }
    },
    [playerStatus, handlePlayPause, handleToggleMute, handleVolumeChange, handleNext, handlePrevious, handleSeek]
  );
  usePlayerShortcuts(handleShortcut);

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

  const addIdsToQueue = useCallback(
    async (ids: number[], label = tr('{ids} morceaux', { ids: ids.length })) => {
      try {
        const updatedQueue = await api.addToQueue(ids);
        storeQueue(updatedQueue);
        setPlayerStatus((prev) => (prev ? { ...prev, queue_length: updatedQueue.length } : prev));
        notify('success', tr('Ajouté à la file d’attente'), label);
      } catch (err) {
        notify('error', tr('Ajout à la file impossible'), err instanceof Error ? err.message : undefined);
      }
    },
    [notify, storeQueue]
  );
  const handleAddToQueue = useCallback((track: Track) => addIdsToQueue([track.id], track.title), [addIdsToQueue]);

  const trackActions = useMemo<TrackActions>(
    () => ({
      playIds: (ids, start) => void playIds(ids, start),
      addIdsToQueue: (ids) => void addIdsToQueue(ids),
      pickPlaylistForIds: (ids) => setPicker({ ids, label: isPlural(ids.length) ? tr('{ids} morceaux', { ids: ids.length }) : tr('1 morceau') }),
      editPersonal: (ids, title) => setPersonal({ ids, title }),
      // The lists refresh by themselves: the server announces the change.
      rate: (trackId, rating) =>
        void discoveryApi
          .updateTrackPrefs(trackId, rating === null ? { clear_rating: true } : { rating })
          .catch((err) => notify('error', tr('Note non enregistrée'), err instanceof Error ? err.message : undefined)),
    }),
    [playIds, addIdsToQueue, notify]
  );

  const handleRemoveFromQueue = useCallback(async (index: number) => {
    try {
      const updatedQueue = await api.removeFromQueue(index);
      storeQueue(updatedQueue);
      setPlayerStatus((prev) => (prev ? { ...prev, queue_length: updatedQueue.length } : prev));
    } catch {
      // Ignore.
    }
  }, []);

  const handleClearQueue = useCallback(async () => {
    try {
      const updatedQueue = await api.clearQueue();
      storeQueue(updatedQueue);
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
          updated.is_favorite ? tr('Ajouté aux favoris') : tr('Retiré des favoris'),
          updated.title
        );
      } catch (err) {
        notify('error', tr('Favori non enregistré'), err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData]
  );

  const handleAddTrackToPlaylist = useCallback(
    async (playlistId: number, trackIds: number[]) => {
      try {
        await api.addTracksToPlaylist(playlistId, trackIds);
        const pl = playlists.find((p) => p.id === playlistId);
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
        notify('success', tr('Ajouté à la playlist'), pl?.name);
      } catch (err) {
        notify('error', tr('Ajout playlist impossible'), err instanceof Error ? err.message : undefined);
      }
    },
    [playlists, notify, refreshLibraryData]
  );

  const handleCreatePlaylistAndAdd = useCallback(
    async (name: string, trackIds: number[]) => {
      try {
        const created = await api.createPlaylist(name);
        await api.addTracksToPlaylist(created.id, trackIds);
        setRefreshToken((n) => n + 1);
        refreshLibraryData();
        notify('success', isPlural(trackIds.length) ? tr('Playlist créée et morceaux ajoutés') : tr('Playlist créée et morceau ajouté'), created.name);
      } catch (err) {
        notify('error', tr('Création playlist impossible'), err instanceof Error ? err.message : undefined);
      }
    },
    [notify, refreshLibraryData]
  );

  const handleStartQuickScan = useCallback(async () => {
    try {
      await api.startScan({ full_rebuild: false });
      notify('info', tr('Analyse incrémentale lancée'));
    } catch (err) {
      notify('warning', tr('Scan indisponible'), err instanceof Error ? err.message : undefined);
    }
  }, [notify]);

  const currentTrackId = playerStatus?.current_track?.id ?? null;
  const isPlaying = playerStatus?.state === 'playing';

  return (
    <div className="h-dvh flex flex-col bg-[#F7F8FA] dark:bg-[#0B0D12] text-slate-900 dark:text-slate-100 overflow-hidden">
      <div className="relative flex flex-1 min-h-0 overflow-hidden">
        <Sidebar
          open={menuOpen}
          onClose={() => setMenuOpen(false)}
          activeSection={section}
          onSelect={(next) => {
            setSection(next);
            setMenuOpen(false);
            setSidePanel((shown) => (window.innerWidth < 768 ? null : shown)); // it covers the page there
            if (next === 'music') setMusicSearchSeed('');
          }}
          theme={theme}
          onToggleTheme={() =>
            void updateAppearance({ theme: theme === 'dark' ? 'light' : 'dark' }).catch(() => notify('error', tr('Thème non enregistré')))
          }
          wsConnected={wsConnected}
          watcherStatus={watcherStatus}
          favoritesCount={stats?.total_favorites ?? 0}
          playlistsCount={stats?.total_playlists ?? playlists.length}
          missingCount={stats?.availability.missing ?? 0}
        />

        <div className="flex-1 flex flex-col min-w-0 min-h-0">
          {/* Clean global search header */}
          <header className="h-14 md:h-16 shrink-0 px-3 md:px-6 flex items-center justify-between gap-2 md:gap-6 border-b border-slate-200/80 dark:border-slate-800/70 bg-white/80 dark:bg-[#0F1218]/90 backdrop-blur">
            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              aria-label={tr('Ouvrir le menu')}
              aria-expanded={menuOpen}
              className="md:hidden shrink-0 p-2.5 rounded-md text-slate-700 dark:text-slate-200"
            >
              <Menu className="w-5 h-5" />
            </button>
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
                <span className="tabular-nums">{tr('Analyse : {discovered} fichiers', { discovered: scannerProgress.discovered })}</span>
              </div>
            )}
          </header>

          {/* Offline warning banner when local backend isn't reachable */}
          {backendReachable === false && (
            <div className="shrink-0 mx-6 mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 px-4 py-3 text-xs text-amber-800 dark:text-amber-200">
              <span className="flex items-center gap-2 font-medium">
                <WifiOff className="w-4 h-4 shrink-0" />{tr('Backend local Musicothèque inaccessible (http://127.0.0.1:8765). Démarrez-le pour afficher votre bibliothèque.')}</span>
              <button
                type="button"
                onClick={() => {
                  bootstrap();
                  wsClient.connect();
                }}
                className="px-3 py-1 rounded-md border border-amber-400/70 dark:border-amber-700 font-semibold hover:bg-amber-100 dark:hover:bg-amber-500/20 whitespace-nowrap"
              >{tr('Réessayer')}</button>
            </div>
          )}

          {playerStatus?.restore_warning && (
            <div className="shrink-0 mx-6 mt-3 flex items-center justify-between gap-3 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200">
              <span>{playerStatus.restore_warning}</span>
            </div>
          )}

          {/* Main scrollable view area */}
          <TrackActionsContext.Provider value={trackActions}>
          <main className="flex-1 overflow-y-auto px-4 py-4 md:px-6 md:py-6">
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
                onToggleFavorite={handleToggleFavorite}
                onAddToQueue={handleAddToQueue}
                onOpenPlaylistPicker={setPickerTrack}
                onError={handleError}
              />
            )}

            {section === 'missing' && <MissingTracksView refreshToken={refreshToken} onNotify={notify} />}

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
                listenToken={listenToken}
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
                playerStatus={playerStatus}
                onOpenEqualizer={() => setEqualizerOpen(true)}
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
          </TrackActionsContext.Provider>
        </div>

        {sidePanel === 'lyrics' && (
          <LyricsPanel
            status={playerStatus}
            onClose={() => setSidePanel(null)}
            onSeek={handleSeek}
            onResync={resyncPosition}
          />
        )}
        <QueueDrawer
          open={sidePanel === 'queue'}
          queue={queue}
          currentTrackId={currentTrackId}
          isPlaying={isPlaying}
          onClose={() => setSidePanel(null)}
          onPlayIndex={handlePlayQueueIndex}
          onRemoveIndex={handleRemoveFromQueue}
          onClear={handleClearQueue}
        />
      </div>

      <PlayerBar
        status={playerStatus}
        soundElsewhere={elsewhere}
        onListenHere={listenHere}
        queueOpen={sidePanel === 'queue'}
        onToggleQueue={() => setSidePanel((prev) => (prev === 'queue' ? null : 'queue'))}
        lyricsOpen={sidePanel === 'lyrics'}
        onToggleLyrics={() => setSidePanel((prev) => (prev === 'lyrics' ? null : 'lyrics'))}
        onOpenEqualizer={() => setEqualizerOpen(true)}
        onPlayPause={handlePlayPause}
        onStop={handleStop}
        onNext={handleNext}
        onPrevious={handlePrevious}
        onSeek={handleSeek}
        onVolumeChange={handleVolumeChange}
        onToggleMute={handleToggleMute}
        onToggleShuffle={handleToggleShuffle}
        onCycleRepeat={handleCycleRepeat}
        onToggleFavorite={handleToggleFavorite}
      />

      <PlaylistPickerModal
        selection={picker}
        playlists={playlists}
        onClose={() => setPicker(null)}
        onSelect={handleAddTrackToPlaylist}
        onCreateAndAdd={handleCreatePlaylistAndAdd}
      />

      {personal && (
        <PersonalDialog
          trackIds={personal.ids}
          title={personal.title}
          onClose={() => setPersonal(null)}
          onSaved={(message) => {
            setPersonal(null);
            notify('success', message);
          }}
        />
      )}

      {equalizerOpen && <EqualizerDialog onClose={() => setEqualizerOpen(false)} />}

      <TagEditorModal
        track={editingTrack}
        onClose={() => setEditingTrack(null)}
        onSaved={(updated, fields) => {
          setRefreshToken((n) => n + 1);
          refreshLibraryData();
          notify('success', tr('Tags enregistrés'), tr('{title} ({fields} champ(s))', { title: updated.title, fields: fields.length }));
        }}
        onError={handleError}
      />

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
