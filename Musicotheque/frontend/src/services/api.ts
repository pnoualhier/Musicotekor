import type {
  Album,
  AlbumDetail,
  AppSettings,
  Artist,
  AudioEngineInfo,
  BackupEntry,
  CoverCacheStats,
  DuplicateGroup,
  DuplicateMode,
  Genre,
  HealthResponse,
  LibraryStats,
  PaginatedResponse,
  PlayerStatus,
  PlaylistDetail,
  PlaylistSummary,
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
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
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
  // When served directly from FastAPI on 127.0.0.1:8765 or via Vite proxy, relative URLs work cleanly.
  if (typeof window !== 'undefined' && (window.location.port === '8765' || window.location.port === '5173')) {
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
      let detail = `Erreur HTTP ${response.status}`;
      try {
        const errJson = await response.json();
        if (errJson && typeof errJson.detail === 'string') {
          detail = errJson.detail;
        }
      } catch {
        // Keep generic HTTP error text.
      }
      throw new ApiError(response.status, detail);
    }

    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError(0, 'Délai dépassé lors de la communication avec le backend local.');
    }
    throw new ApiError(0, 'Backend local inaccessible. Vérifiez que Musicothèque est démarré.');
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
  sort_by?: string;
  sort_dir?: 'asc' | 'desc';
  offset?: number;
  limit?: number;
}

export const api = {
  // System
  health: () => request<HealthResponse>('/api/health', {}, 4000),

  // Library
  getStats: () => request<LibraryStats>('/api/library/stats'),
  getTracks: (query: TracksQuery = {}) =>
    request<PaginatedResponse<Track>>(`/api/library/tracks${buildQuery(query as Record<string, string | number | boolean | undefined>)}`),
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
  getPlayerStatus: () => request<PlayerStatus>('/api/player/status'),
  getEngines: () => request<{ active: string; engines: AudioEngineInfo[] }>('/api/player/engines'),
  selectEngine: (engine: string) =>
    request<PlayerStatus>('/api/player/engines/select', {
      method: 'POST',
      body: JSON.stringify({ engine }),
    }),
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
    request<PlayerStatus>('/api/player/play', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  pause: () => request<PlayerStatus>('/api/player/pause', { method: 'POST' }),
  stop: () => request<PlayerStatus>('/api/player/stop', { method: 'POST' }),
  next: () => request<PlayerStatus>('/api/player/next', { method: 'POST' }),
  previous: () => request<PlayerStatus>('/api/player/previous', { method: 'POST' }),
  seek: (positionSeconds: number) =>
    request<PlayerStatus>('/api/player/seek', {
      method: 'POST',
      body: JSON.stringify({ position_seconds: positionSeconds }),
    }),
  setVolume: (volume: number) =>
    request<PlayerStatus>('/api/player/volume', {
      method: 'POST',
      body: JSON.stringify({ volume: Math.round(volume) }),
    }),
  setMute: (muted?: boolean) =>
    request<PlayerStatus>('/api/player/mute', {
      method: 'POST',
      body: JSON.stringify(muted === undefined ? {} : { muted }),
    }),
  setShuffle: (enabled: boolean) =>
    request<PlayerStatus>('/api/player/shuffle', {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  setRepeat: (mode: RepeatMode) =>
    request<PlayerStatus>('/api/player/repeat', {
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
  removeTrackFromPlaylist: (playlistId: number, trackId: number) =>
    request<{ deleted: boolean }>(`/api/playlists/${playlistId}/tracks/${trackId}`, {
      method: 'DELETE',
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
  updateSettings: (patch: Partial<AppSettings>) =>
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
