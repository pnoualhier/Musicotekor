export type FileAvailability = 'present' | 'missing' | 'inaccessible' | 'disconnected';
export type RepeatMode = 'off' | 'one' | 'all';
export type PlaybackState = 'stopped' | 'playing' | 'paused' | 'error';

export type NavSection =
  | 'home'
  | 'music'
  | 'artists'
  | 'albums'
  | 'genres'
  | 'playlists'
  | 'favorites'
  | 'missing'
  | 'culture'
  | 'discovery'
  | 'settings'
  | 'system';

export interface Track {
  id: number;
  location_id: number;
  file_path: string;
  relative_path?: string | null;
  filename: string;
  file_format: string;
  file_size: number;
  file_mtime: number;
  title: string;
  artist_id: number | null;
  artist: string | null;
  album_artist_id: number | null;
  album_artist: string | null;
  album_id: number | null;
  album: string | null;
  genre_id: number | null;
  genre: string | null;
  year: number | null;
  track_number: number | null;
  track_total?: number | null;
  disc_number: number | null;
  composer?: string | null;
  author?: string | null;
  comment?: string | null;
  musicbrainz_track_id?: string | null;
  musicbrainz_album_id?: string | null;
  musicbrainz_artist_id?: string | null;
  isrc?: string | null;
  has_cover?: boolean | null;
  cover_source?: string | null;
  duration_seconds: number | null;
  bitrate_kbps: number | null;
  sample_rate_hz: number | null;
  channels: number | null;
  metadata_error: string | null;
  availability: FileAvailability;
  is_favorite: boolean;
  play_count: number;
  last_played_at: string | null;
  indexed_at: string | null;
  updated_at: string | null;
  missing_since: string | null;
  /** Personal information, kept outside the audio file. */
  rating?: number | null;
  personal_tags?: string[];
  has_note?: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface Artist {
  id: number;
  name: string;
  track_count: number;
  album_count: number;
}

export interface Album {
  id: number;
  title: string;
  year: number | null;
  artist_id: number | null;
  artist: string | null;
  track_count: number;
}

export interface AlbumDetail extends Album {
  tracks: Track[];
}

export interface Genre {
  id: number;
  name: string;
  track_count: number;
}

export interface WatcherLocationInfo {
  location_id: number;
  path: string;
  active: boolean;
  status: FileAvailability;
  inotify_limit_hit: boolean;
  retries: number;
  last_error: string | null;
}

export interface WatcherStatus {
  running: boolean;
  pending_events: number;
  inotify_warning: string | null;
  watched_locations: WatcherLocationInfo[];
}

export interface LibraryStats {
  total_tracks: number;
  total_artists: number;
  total_albums: number;
  total_genres: number;
  total_locations: number;
  total_favorites: number;
  total_playlists: number;
  total_duration_seconds: number;
  total_size_bytes: number;
  availability: Record<string, number>;
  formats: Record<string, number>;
  watcher: WatcherStatus;
}

export interface ScanLocation {
  id: number;
  path: string;
  label: string | null;
  enabled: boolean;
  watch_enabled: boolean;
  status: FileAvailability;
  mount_point: string | null;
  device_id: number | null;
  is_removable: boolean;
  last_error: string | null;
  last_scanned_at: string | null;
  last_seen_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  track_count: number;
}

export interface ScannerProgress {
  running: boolean;
  scan_type: string | null;
  phase: string;
  location_id: number | null;
  locations_total: number;
  locations_completed: number;
  discovered: number;
  processed: number;
  added: number;
  updated: number;
  unchanged: number;
  missing: number;
  skipped?: number;
  duration_seconds?: number;
  errors_count: number;
  current_path: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ScanHistoryEntry {
  id: number;
  location_id: number | null;
  scan_type: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  files_discovered: number;
  files_added: number;
  files_updated: number;
  files_unchanged: number;
  files_missing: number;
  files_skipped?: number;
  duration_seconds?: number | null;
  errors_count: number;
  error_summary: string | null;
}

export interface PlaylistSummary {
  id: number;
  name: string;
  description: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  track_count: number;
}

export interface PlaylistTrackEntry {
  position: number;
  track: Track;
}

export interface PlaylistDetail extends PlaylistSummary {
  tracks: PlaylistTrackEntry[];
}

export interface LyricsResponse {
  track_id: number;
  found: boolean;
  synced: boolean;
  source: string | null;
  lines: Array<{ time: number | null; text: string }>;
  metadata: Record<string, string>;
  warnings: string[];
}

export interface ReplayGainInfo {
  track_gain_db: number | null;
  track_peak: number | null;
  album_gain_db: number | null;
  album_peak: number | null;
}

export interface AlbumReplayGain {
  coherent: boolean;
  album_gain_db: number | null;
  album_peak: number | null;
  tracks: number;
  tracks_with_track_gain: number;
  tracks_with_album_gain: number;
}

export interface PlaylistImportReport {
  dry_run: boolean;
  playlist: PlaylistSummary | null;
  name: string;
  encoding: string;
  total_entries: number;
  matched: number;
  duplicates: number;
  duplicates_kept: boolean;
  unavailable: number;
  unmatched_count: number;
  unmatched_by_reason: Record<string, number>;
  unmatched: Array<{ line: number; path: string; label: string | null; reason: string }>;
  matched_by: Record<string, number>;
  warnings: string[];
}

export interface PlaylistExportResult {
  filename: string;
  path: string;
  exported: number;
  unavailable: number;
  skipped: Array<{ id: number; title: string }>;
}

export interface MissingTrack extends Track {
  playlist_entries: number;
  history_entries: number;
}

export interface MissingTracksResponse extends PaginatedResponse<MissingTrack> {
  missing_total: number;
  unreachable_total: number;
}

export interface PurgeConsequences {
  playlist_entries: number;
  playlists: string[];
  history_entries: number;
  culture_links: number;
  favorites: number;
  /** Tracks with a rating, personal tags or a note. */
  personal: number;
}

export interface PurgePreview {
  requested: number;
  purgeable: number;
  found_again: number;
  kept_in_playlists: number;
  refused: number;
  consequences: PurgeConsequences;
}

export interface PurgeResult {
  purged: number;
  recovered: number;
  kept_in_playlists: number;
  refused: number;
  backup: string | null;
  files_deleted: 0;
}

export interface AudioEngineInfo {
  name: string;
  display_name: string;
  is_hardware_output?: boolean;
  available?: boolean;
  priority?: number;
  supports_seek: boolean;
  supports_live_pause: boolean;
  notes: string;
  supports_gapless?: boolean;
  supports_crossfade?: boolean;
  gain_support?: string;
  supports_equalizer?: boolean;
}

export interface PlayerStatus {
  /** Grows with every state the server describes: an answer that took longer must not replace a newer state. */
  revision?: number;
  state: PlaybackState;
  position_seconds: number;
  duration_seconds: number;
  volume: number;
  muted?: boolean;
  shuffle: boolean;
  repeat_mode: RepeatMode;
  current_track: Track | null;
  queue_length: number;
  queue_index: number;
  last_error: string | null;
  restore_warning?: string | null;
  engine: AudioEngineInfo;
  /** Changes whenever the content of the queue changes. */
  queue_version?: number;
  normalization?: { mode: string; gain_db: number; applied: boolean; limited: boolean; reason: string };
  equalizer_active?: boolean;
  /** Only when a page of the interface plays the sound: which one, and what it must play. */
  output?: { client: string | null; device: { id: string; name: string } | null; load: number; seek: number; position: number; gain: number } | null;
  /** Local clock (performance.now) when this state was received; set by the client. */
  received_at?: number;
}

export type DuplicateMode = 'metadata' | 'size' | 'probable' | 'exact';

export interface DuplicateGroup {
  match_type?: string;
  key?: string;
  hash?: string;
  count: number;
  tracks: Array<{
    id: number;
    title: string;
    artist: string | null;
    album: string | null;
    file_path: string;
    file_size: number;
    file_format: string;
    duration_seconds: number | null;
    bitrate_kbps?: number | null;
  }>;
}

export interface BackupEntry {
  filename: string;
  size_bytes: number;
  label: string;
  created_at: string;
}

export interface CoverCacheStats {
  cache_dir: string;
  items: number;
  size_bytes: number;
}

export interface QueueSnapshot {
  items: number[];
  current_index: number;
  current_track_id: number | null;
  shuffle: boolean;
  repeat_mode: RepeatMode;
  length: number;
  version?: number;
  /** Tracks around the current one (a queue may hold the whole library). */
  tracks?: Track[];
  /** Position in `items` of each entry of `tracks`. */
  track_indexes?: number[];
}

export type Language = 'fr' | 'en' | 'system';

export interface Appearance {
  /** null: never chosen. */
  theme: 'dark' | 'light' | 'system' | null;
  accent: 'teal' | 'blue' | 'violet';
  text_size: 'normal' | 'large' | 'xlarge';
  density: 'normal' | 'compact';
  thumbnails: 'small' | 'normal' | 'large';
  covers_in_lists: boolean;
  columns: string[];
}

export interface AppSettings {
  appearance: Appearance;
  locations: Array<{
    path: string;
    label?: string | null;
    enabled?: boolean;
    watch_enabled?: boolean;
    is_removable?: boolean;
  }>;
  supported_extensions: string[];
  excluded_directories: string[];
  exclude_hidden_files: boolean;
  follow_symlinks: boolean;
  watcher: {
    enabled: boolean;
    debounce_seconds: number;
    file_stability_interval_seconds: number;
    file_stability_checks: number;
    file_stability_timeout_seconds: number;
    resync_interval_seconds: number;
    disconnect_check_interval_seconds: number;
    restart_max_retries: number;
    restart_backoff_seconds: number;
  };
  player: {
    preferred_engine: string;
    volume: number;
    repeat_mode: RepeatMode;
    shuffle: boolean;
    restore_queue: boolean;
    gapless: boolean;
    crossfade_enabled: boolean;
    crossfade_seconds: number;
    normalization: 'off' | 'track' | 'album';
    preamp_db: number;
    prevent_clipping: boolean;
  };
  server: {
    host: string;
    port: number;
    allowed_origins: string[];
  };
  general: {
    language: Language;
    log_level: string;
    page_size_default: number;
    page_size_max: number;
  };
}

export interface SettingsResponse {
  config_path: string;
  settings: AppSettings;
}

export interface HealthResponse {
  status: string;
  version: string;
  engine: string;
  watcher_running: boolean;
  websocket_clients: number;
}

export interface ToastMessage {
  id: string;
  tone: 'info' | 'success' | 'warning' | 'error';
  title: string;
  detail?: string;
}

export interface WsEnvelope<T = unknown> {
  event: string;
  timestamp?: string;
  data: T;
}

export type UpdateCheckStatus = 'up_to_date' | 'update_available' | 'error';

export interface UpdateCheckResult {
  checked_at: string;
  current_version: string;
  status: UpdateCheckStatus;
  message: string;
  latest_version: string | null;
  latest_published_at: string | null;
  release_url: string;
  deb_asset: string | null;
  last_success_at: string | null;
}

export interface SystemInfo {
  app_name: string;
  version: string;
  release_date: string;
  installation: { type: 'debian' | 'source'; label: string; path: string; update_hint: string };
  os: string;
  python_version: string;
  python_executable: string;
  audio_engine: string;
  config_file: string;
  database: string;
  releases_url: string;
  update_check: UpdateCheckResult | null;
}

export interface EqualizerProfile {
  id: string;
  name: string;
  bands: number[];
  builtin: boolean;
}

export interface EqualizerState {
  enabled: boolean;
  bands: number[];
  /** Null when the sliders match no profile. */
  profile: string | null;
  profiles: EqualizerProfile[];
  frequencies_hz: number[];
  limit_db: number;
  supported: boolean;
  engine: string;
}

/** Access from a phone (settings of the computer). */
export interface PhoneAccessState {
  enabled: boolean;
  running: boolean;
  error: string | null;
  port: number;
  urls: string[];
  code: { value: string; expires_in: number } | null;
  devices: Array<{ id: string; name: string; paired_at: number; last_seen: number; connected: boolean }>;
}
