import { tr, trServer } from '../i18n';
import type {
  AlbumReplayGain,
  LyricsResponse,
  ReplayGainInfo,
  Album,
  AlbumDetail,
  Appearance,
  AppSettings,
  Artist,
  AudioEngineInfo,
  BackupEntry,
  CoverCacheStats,
  DuplicateGroup,
  DuplicateMode,
  EqualizerState,
  Genre,
  HealthResponse,
  LibraryStats,
  MissingTracksResponse,
  PaginatedResponse,
  PhoneAccessState,
  PlayerStatus,
  PlaylistDetail,
  PlaylistExportResult,
  PlaylistImportReport,
  PlaylistSummary,
  PurgePreview,
  PurgeResult,
  QueueSnapshot,
  RepeatMode,
  ScanHistoryEntry,
  ScanLocation,
  ScannerProgress,
  SettingsResponse,
  SystemInfo,
  Track,
  UpdateCheckResult,
  WatcherStatus,
} from '../types/musicotheque';

export class ApiError extends Error {
  status: number;
  /** As the server wrote it; `message` is in the language of the interface. */
  detail: string;

  constructor(status: number, detail: string) {
    super(trServer(detail));
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const envBase = (import.meta as unknown as { env?: Record<string, string | undefined> }).env?.VITE_API_BASE_URL;
  if (envBase && envBase.trim()) {
    return envBase.trim().replace(/\/+$/, '');
  }
  // Served by the backend (whatever its port) or by the Vite proxy: same origin. Only `vite preview`
  // (4173) and pages without an HTTP origin need the default address of the backend.
  if (typeof window !== 'undefined' && /^https?:$/.test(window.location.protocol) && window.location.port !== '4173') {
    return '';
  }
  return 'http://127.0.0.1:8765';
}

export function getWsUrl(): string {
  const base = getApiBaseUrl();
  if (base) {
    const wsBase = base.replace(/^http:/i, 'ws:').replace(/^https:/i, 'wss:');
    return `${wsBase}/ws`;
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/ws`;
}

export function getAlbumCoverUrl(albumId: number | null | undefined): string | null {
  if (!albumId) return null;
  return `${getApiBaseUrl()}/api/library/albums/${albumId}/cover`;
}

export function getPlaylistDownloadUrl(playlistId: number, format: 'm3u8' | 'm3u'): string {
  return `${getApiBaseUrl()}/api/playlists/${playlistId}/export?format=${format}`;
}

let interfaceOpen = false;
export const markInterfaceOpen = () => {
  interfaceOpen = true;
};

async function request<T>(path: string, options: RequestInit = {}, timeoutMs = 15000): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  try {
    const response = await fetch(`${getApiBaseUrl()}${path}`, {
      ...options,
      headers,
      signal: options.signal ?? controller.signal,
    });

    if (!response.ok) {
      let detail = tr('Erreur HTTP {status}', { status: response.status });
      try {
        const errJson = await response.json();
        if (errJson && typeof errJson.detail === 'string') {
          detail = errJson.detail;
        }
      } catch {
        // Keep generic HTTP error text.
      }
      // The access was taken back on the computer: the start page asks for a code again.
      if (response.status === 401 && interfaceOpen) window.location.reload();
      throw new ApiError(response.status, detail);
    }

    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError(0, tr('Délai dépassé lors de la communication avec le backend local.'));
    }
    throw new ApiError(0, tr('Backend local inaccessible. Vérifiez que Musicothèque est démarré.'));
  } finally {
    window.clearTimeout(timer);
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      sp.set(key, String(value));
    }
  });
  const s = sp.toString();
  return s ? `?${s}` : '';
}

export interface TracksQuery {
  search?: string;
  artist_id?: number;
  album_id?: number;
  genre_id?: number;
  location_id?: number;
  availability?: string;
  file_format?: string;
  year_min?: number;
  year_max?: number;
  duration_min?: number;
  duration_max?: number;
  has_cover?: boolean;
  favorite_only?: boolean;
  played_only?: boolean;
  rating_min?: number;
  unrated?: boolean;
  personal_tag?: string;
  sort_by?: string;
  sort_dir?: 'asc' | 'desc';
  offset?: number;
  limit?: number;
}

/** Every player state is dated, so that the playing position can be followed between two states. */
export function stampStatus(status: PlayerStatus): PlayerStatus {
  return { ...status, received_at: performance.now() };
}

/** Answers and WebSocket messages travel separately: keeps the newest of two states. */
export function newerStatus(shown: PlayerStatus | null, received: PlayerStatus | null): PlayerStatus | null {
  return shown?.revision && received?.revision && received.revision < shown.revision ? shown : received;
}

async function playerRequest(path: string, init?: RequestInit): Promise<PlayerStatus> {
  return stampStatus(await request<PlayerStatus>(path, init));
}

async function getArtistImage(artistId: number): Promise<{ blob: Blob; source: string } | null> {
  const response = await fetch(`${getApiBaseUrl()}/api/library/artists/${artistId}/image`);
  if (!response.ok) {
    await response.body?.cancel(); // otherwise the connection stays busy, and browsers allow only six
    return null;
  }
  return { blob: await response.blob(), source: response.headers.get('X-Image-Source') ?? 'album' };
}

export const api = {
  getArtistImage,
  setArtistImage: (artistId: number, contentBase64: string) =>
    request<{ source: string }>(
      `/api/library/artists/${artistId}/image`,
      { method: 'PUT', body: JSON.stringify({ content_base64: contentBase64 }) },
      60000
    ),
  removeArtistImage: (artistId: number) =>
    request<{ removed: boolean }>(`/api/library/artists/${artistId}/image`, { method: 'DELETE' }),
  getLyrics: (trackId: number) => request<LyricsResponse>(`/api/library/tracks/${trackId}/lyrics`),
  getTrackReplayGain: (trackId: number) => request<ReplayGainInfo>(`/api/library/tracks/${trackId}/replaygain`),
  getAlbumReplayGain: (albumId: number) =>
    request<AlbumReplayGain>(`/api/library/albums/${albumId}/replaygain`, undefined, 60000),
  // System
  health: () => request<HealthResponse>('/api/health', {}, 4000),

  // Library
  getStats: () => request<LibraryStats>('/api/library/stats'),
  getTracks: (query: TracksQuery = {}) =>
    request<PaginatedResponse<Track>>(`/api/library/tracks${buildQuery(query as Record<string, string | number | boolean | undefined>)}`),
  /** Ids of every matching track, in order: the whole list, without its content. */
  getTrackIds: (query: TracksQuery = {}) =>
    request<{ ids: number[] }>(`/api/library/track-ids${buildQuery(query as Record<string, string | number | boolean | undefined>)}`),
  rebuildSearchIndex: () => request<{ indexed: number }>('/api/library/search-index/rebuild', { method: 'POST' }),
  getTrack: (trackId: number) => request<Track>(`/api/library/tracks/${trackId}`),
  updateTrackMetadata: (
    trackId: number,
    patch: {
      title?: string | null;
      artist?: string | null;
      album?: string | null;
      album_artist?: string | null;
      genre?: string | null;
      year?: number | null;
      track_number?: number | null;
      disc_number?: number | null;
      composer?: string | null;
      author?: string | null;
      comment?: string | null;
    },
    confirmWrite: boolean
  ) =>
    request<{ track: Track; written_fields: string[] }>(`/api/library/tracks/${trackId}/metadata`, {
      method: 'PATCH',
      body: JSON.stringify({ ...patch, confirm_write: confirmWrite }),
    }),
  getCoverCacheStats: () => request<CoverCacheStats>('/api/library/covers/cache'),
  purgeCoverCache: (removeAll = false) =>
    request<{ removed_files: number; freed_bytes: number }>('/api/library/covers/cache/purge', {
      method: 'POST',
      body: JSON.stringify({ remove_all: removeAll }),
    }),
  getFavorites: (search?: string, offset = 0, limit = 200) =>
    request<PaginatedResponse<Track>>(`/api/library/favorites${buildQuery({ search, offset, limit })}`),
  setFavorite: (trackId: number, isFavorite?: boolean) =>
    request<Track>(`/api/library/tracks/${trackId}/favorite`, {
      method: 'POST',
      body: JSON.stringify(isFavorite === undefined ? {} : { is_favorite: isFavorite }),
    }),
  getArtists: (search?: string, offset = 0, limit = 200) =>
    request<PaginatedResponse<Artist>>(`/api/library/artists${buildQuery({ search, offset, limit })}`),
  getAlbums: (params: { search?: string; artist_id?: number; offset?: number; limit?: number } = {}) =>
    request<PaginatedResponse<Album>>(`/api/library/albums${buildQuery(params)}`),
  getAlbumDetail: (albumId: number) => request<AlbumDetail>(`/api/library/albums/${albumId}`),
  getMissingTracks: (
    params: { search?: string; location_id?: number; playlists?: string; offset?: number; limit?: number } = {}
  ) => request<MissingTracksResponse>(`/api/library/missing${buildQuery(params)}`),
  previewMissingPurge: (trackIds: number[], includeInPlaylists: boolean) =>
    request<PurgePreview>('/api/library/missing/preview', {
      method: 'POST',
      body: JSON.stringify({ track_ids: trackIds, include_in_playlists: includeInPlaylists }),
    }),
  purgeMissing: (trackIds: number[], includeInPlaylists: boolean) =>
    request<PurgeResult>(
      '/api/library/missing/purge',
      {
        method: 'POST',
        body: JSON.stringify({ track_ids: trackIds, include_in_playlists: includeInPlaylists, confirm: true }),
      },
      60000
    ),
  getGenres: () => request<{ items: Genre[] }>('/api/library/genres'),
  getDuplicates: (mode: DuplicateMode = 'metadata') =>
    request<{ mode: string; groups: DuplicateGroup[] }>(
      `/api/library/duplicates${buildQuery({ mode })}`
    ),

  // Scanner & locations
  getScannerStatus: () => request<{ scanner: ScannerProgress; watcher: WatcherStatus }>('/api/scanner/status'),
  startScan: (payload: { location_ids?: number[]; full_rebuild?: boolean } = {}) =>
    request<{ started: boolean; status: ScannerProgress }>('/api/scanner/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  stopScan: () => request<{ stopped: boolean }>('/api/scanner/stop', { method: 'POST' }),
  getScanHistory: (limit = 30) => request<{ items: ScanHistoryEntry[] }>(`/api/scanner/history${buildQuery({ limit })}`),

  getLocations: () => request<{ items: ScanLocation[] }>('/api/locations'),
  addLocation: (payload: { path: string; label?: string; watch_enabled?: boolean; is_removable?: boolean }) =>
    request<ScanLocation>('/api/locations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateLocation: (
    locationId: number,
    payload: { label?: string; enabled?: boolean; watch_enabled?: boolean; is_removable?: boolean }
  ) =>
    request<ScanLocation>(`/api/locations/${locationId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  relinkLocation: (locationId: number, newPath: string) =>
    request<ScanLocation & { tracks_remapped?: number; tracks_present_after_relink?: number }>(
      `/api/locations/${locationId}/relink`,
      {
        method: 'POST',
        body: JSON.stringify({ new_path: newPath }),
      }
    ),
  deleteLocation: (locationId: number) =>
    request<{ deleted: boolean; id: number }>(`/api/locations/${locationId}`, {
      method: 'DELETE',
    }),

  // Player
  getPlayerStatus: () => playerRequest('/api/player/status'),
  getEqualizer: () => request<EqualizerState>('/api/player/equalizer'),
  updateEqualizer: (patch: { enabled?: boolean; bands?: number[]; profile?: string }) =>
    request<EqualizerState>('/api/player/equalizer', { method: 'PUT', body: JSON.stringify(patch) }),
  saveEqualizerProfile: (name: string, bands: number[], replace = false) =>
    request<EqualizerState>('/api/player/equalizer/profiles', {
      method: 'POST',
      body: JSON.stringify({ name, bands, replace }),
    }),
  deleteEqualizerProfile: (name: string) =>
    request<EqualizerState>(`/api/player/equalizer/profiles/${encodeURIComponent(name)}`, { method: 'DELETE' }),
  getEngines: () => request<{ active: string; engines: AudioEngineInfo[] }>('/api/player/engines'),
  selectEngine: (engine: string) =>
    playerRequest('/api/player/engines/select', {
      method: 'POST',
      body: JSON.stringify({ engine }),
    }),
  claimBrowserOutput: (client: string, unplayable: string[]) =>
    playerRequest('/api/player/browser/claim', { method: 'POST', body: JSON.stringify({ client, unplayable }) }),
  /** From a phone: the sound comes here. */
  listenOnThisPhone: (client: string, unplayable: string[]) =>
    playerRequest('/api/remote/listen', { method: 'POST', body: JSON.stringify({ client, unplayable }) }),
  listenOnTheComputer: () => playerRequest('/api/player/output/computer', { method: 'POST' }),
  pairPhone: (code: string, name: string) =>
    request<{ name: string }>('/api/remote/pair', { method: 'POST', body: JSON.stringify({ code, name }) }),
  getPhoneAccess: () => request<PhoneAccessState>('/api/remote'),
  setPhoneAccess: (enabled: boolean) => request<PhoneAccessState>('/api/remote', { method: 'PUT', body: JSON.stringify({ enabled }) }),
  newPhoneCode: () => request<PhoneAccessState>('/api/remote/code', { method: 'POST' }),
  cancelPhoneCode: () => request<PhoneAccessState>('/api/remote/code', { method: 'DELETE' }),
  forgetPhone: (id: string) => request<PhoneAccessState>(`/api/remote/devices/${id}`, { method: 'DELETE' }),
  reportBrowserOutput: (body: object) =>
    request<{ accepted: boolean }>('/api/player/browser/report', { method: 'POST', body: JSON.stringify(body) }),
  /** Sent while the page closes: an ordinary request would be cancelled. */
  releaseBrowserOutput: (client: string) =>
    void navigator.sendBeacon(
      `${getApiBaseUrl()}/api/player/browser/release`,
      new Blob([JSON.stringify({ client })], { type: 'application/json' })
    ),
  getQueue: () => request<QueueSnapshot>('/api/player/queue?include_tracks=true'),
  setQueue: (trackIds: number[], startIndex = 0) =>
    request<QueueSnapshot>('/api/player/queue', {
      method: 'PUT',
      body: JSON.stringify({ track_ids: trackIds, start_index: startIndex }),
    }),
  addToQueue: (trackIds: number[]) =>
    request<QueueSnapshot>('/api/player/queue/add', {
      method: 'POST',
      body: JSON.stringify({ track_ids: trackIds }),
    }),
  removeFromQueue: (index: number) =>
    request<QueueSnapshot>(`/api/player/queue/${index}`, {
      method: 'DELETE',
    }),
  clearQueue: () => request<QueueSnapshot>('/api/player/queue/clear', { method: 'POST' }),
  play: (payload: { track_id?: number; queue_ids?: number[]; start_index?: number; source?: string } = {}) =>
    playerRequest('/api/player/play', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  pause: () => playerRequest('/api/player/pause', { method: 'POST' }),
  stop: () => playerRequest('/api/player/stop', { method: 'POST' }),
  next: () => playerRequest('/api/player/next', { method: 'POST' }),
  previous: () => playerRequest('/api/player/previous', { method: 'POST' }),
  seek: (positionSeconds: number) =>
    playerRequest('/api/player/seek', {
      method: 'POST',
      body: JSON.stringify({ position_seconds: positionSeconds }),
    }),
  setVolume: (volume: number) =>
    playerRequest('/api/player/volume', {
      method: 'POST',
      body: JSON.stringify({ volume: Math.round(volume) }),
    }),
  setMute: (muted?: boolean) =>
    playerRequest('/api/player/mute', {
      method: 'POST',
      body: JSON.stringify(muted === undefined ? {} : { muted }),
    }),
  setShuffle: (enabled: boolean) =>
    playerRequest('/api/player/shuffle', {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  setRepeat: (mode: RepeatMode) =>
    playerRequest('/api/player/repeat', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),

  // Playlists
  getPlaylists: () => request<{ items: PlaylistSummary[] }>('/api/playlists'),
  getPlaylistDetail: (playlistId: number) => request<PlaylistDetail>(`/api/playlists/${playlistId}`),
  createPlaylist: (name: string, description?: string) =>
    request<PlaylistSummary>('/api/playlists', {
      method: 'POST',
      body: JSON.stringify({ name, description: description || null }),
    }),
  updatePlaylist: (playlistId: number, payload: { name?: string; description?: string }) =>
    request<PlaylistSummary>(`/api/playlists/${playlistId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deletePlaylist: (playlistId: number) =>
    request<{ deleted: boolean; id: number }>(`/api/playlists/${playlistId}`, {
      method: 'DELETE',
    }),
  addTracksToPlaylist: (playlistId: number, trackIds: number[]) =>
    request<{ playlist_id: number; added: number }>(`/api/playlists/${playlistId}/tracks`, {
      method: 'POST',
      body: JSON.stringify({ track_ids: trackIds }),
    }),
  removePlaylistEntry: (playlistId: number, position: number) =>
    request<{ deleted: boolean }>(`/api/playlists/${playlistId}/entries/${position}`, {
      method: 'DELETE',
    }),
  importPlaylist: (payload: {
    content_base64: string;
    filename: string;
    base_dir?: string | null;
    name?: string | null;
    keep_duplicates: boolean;
    dry_run: boolean;
  }) =>
    request<PlaylistImportReport>('/api/playlists/import', { method: 'POST', body: JSON.stringify(payload) }, 60000),
  exportPlaylist: (
    playlistId: number,
    payload: { directory: string; format: 'm3u8' | 'm3u'; relative_paths: boolean; overwrite: boolean }
  ) =>
    request<PlaylistExportResult>(`/api/playlists/${playlistId}/export`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reorderPlaylist: (playlistId: number, trackIds: number[]) =>
    request<{ playlist_id: number; count: number }>(`/api/playlists/${playlistId}/reorder`, {
      method: 'PUT',
      body: JSON.stringify({ track_ids: trackIds }),
    }),

  // System
  getSystemInfo: () => request<SystemInfo>('/api/system/info'),
  // GitHub may take up to 10 s to answer: leave the backend time to report a clear error.
  checkForUpdates: () =>
    request<UpdateCheckResult>('/api/system/check-updates', { method: 'POST' }, 30000),

  // Settings & Backups
  getSettings: () => request<SettingsResponse>('/api/settings'),
  updateSettings: (patch: Partial<Omit<AppSettings, 'appearance'>> & { appearance?: Partial<Appearance> }) =>
    request<SettingsResponse>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  getBackups: () => request<{ backups_dir: string; items: BackupEntry[] }>('/api/settings/backups'),
  createBackup: (label = 'manual') =>
    request<BackupEntry & { integrity?: string }>('/api/settings/backups', {
      method: 'POST',
      body: JSON.stringify({ label }),
    }),
  restoreBackup: (filename: string, confirmRestore: boolean) =>
    request<{ restored_from: string; safety_backup: string | null; integrity: string }>(
      '/api/settings/backups/restore',
      {
        method: 'POST',
        body: JSON.stringify({ filename, confirm_restore: confirmRestore }),
      }
    ),
};
