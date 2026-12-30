import type { Track } from './musicotheque';

export type DiscoveryTab =
  | 'home'
  | 'radios'
  | 'smart_playlists'
  | 'recommendations'
  | 'stats'
  | 'history'
  | 'games';

export type DiscoveryPeriod = 'day' | 'week' | 'month' | 'year' | 'all';
export type GameDifficulty = 'easy' | 'medium' | 'hard';
export type GameType = 'blind_test' | 'covers' | 'years' | 'quiz';
export type RadioType = 'artist' | 'style' | 'decade' | 'period' | 'mood' | 'smart';

export interface DiscoveryStatsGeneral {
  total_tracks: number;
  present_tracks: number;
  total_artists: number;
  total_albums: number;
  total_genres: number;
  total_duration_seconds: number;
  total_size_bytes: number;
  listened_tracks_count: number;
  total_listened_seconds: number;
  significant_sessions: number;
}

export interface DiscoveryStatsProgress {
  explored_tracks: number;
  unexplored_tracks: number;
  explored_percentage: number;
  unexplored_artists: number;
  unexplored_albums: number;
  recently_discovered_tracks: number;
  recent_styles_explored: string[];
  library_decades: Array<{ decade: string; track_count: number }>;
}

export interface DiscoveryStatsResponse {
  period: DiscoveryPeriod;
  general: DiscoveryStatsGeneral;
  listening: {
    top_artists: Array<{ id: number; name: string; plays: number; listened_seconds: number }>;
    top_albums: Array<{ id: number; title: string; artist: string | null; year: number | null; plays: number; listened_seconds: number }>;
    top_tracks: Array<{ id: number; title: string; artist: string | null; album: string | null; year: number | null; is_favorite: boolean; plays: number; listened_seconds: number }>;
    top_genres: Array<{ name: string; plays: number; listened_seconds: number }>;
    top_decades: Array<{ decade: string; plays: number; listened_seconds: number; library_tracks: number }>;
    activity: Array<{ bucket: string; listened_seconds: number; plays: number }>;
  };
  discovery: DiscoveryStatsProgress;
}

export interface RecommendedTrack {
  track: Track;
  score: number;
  reason: string;
  confidence: 'fort' | 'modéré' | 'exploration';
}

export interface CultureArtistDiscovery {
  culture_artist_id: number;
  name: string;
  region: string | null;
  styles: string[];
  tagline: string | null;
  reason: string;
  confidence: string;
}

export interface RecommendationsResponse {
  basis: string;
  tracks: RecommendedTrack[];
  culture_discoveries: CultureArtistDiscovery[];
}

export interface CultureHomePick {
  culture_song_id: number;
  title: string;
  artist_name: string | null;
  year: number | null;
  style: string | null;
  has_analysis: boolean;
  track: Track;
}

export interface RadioSession {
  id: number;
  name: string;
  radio_type: RadioType;
  seed: Record<string, unknown>;
  queue_ids: number[];
  tracks: Track[];
  current_index: number;
  is_active: boolean;
  excluded_track_ids?: number[];
  explanation?: string[];
  updated_at: string;
}

export interface RadioFacets {
  artists: Array<{ id: number; name: string; track_count: number }>;
  styles: Array<{ name: string; track_count: number }>;
  decades: Array<{ decade: number; label: string; track_count: number }>;
  moods: Array<{ name: string; track_count: number }>;
}

export interface DiscoveryHomeResponse {
  stats_summary: DiscoveryStatsGeneral;
  discovery_progress: DiscoveryStatsProgress;
  active_radio: RadioSession | null;
  resume_listening: Track[];
  latest_discoveries: Track[];
  recent_artists: Array<{ id: number; name: string }>;
  recent_albums: Array<{ id: number; title: string; artist: string | null; year: number | null }>;
  often_played: Track[];
  rediscover: Track[];
  favorite_suggestions: RecommendedTrack[];
  culture_picks: CultureHomePick[];
  culture_artist_discoveries: CultureArtistDiscovery[];
  facets: {
    decades: Array<{ decade: number; label: string; track_count: number }>;
    styles: Array<{ name: string; track_count: number }>;
    moods: Array<{ name: string; track_count: number }>;
  };
}

export interface ListeningHistoryItem {
  id: number;
  track_id: number;
  started_at: string;
  ended_at: string | null;
  listened_seconds: number;
  duration_seconds: number | null;
  end_position_seconds: number;
  source: string;
  status: 'completed' | 'interrupted' | 'skipped';
  is_significant: boolean;
  excluded_from_stats: boolean;
  track: Track | null;
}

export interface ListeningHistoryResponse {
  items: ListeningHistoryItem[];
  total: number;
  offset: number;
  limit: number;
}

export interface TrackDiscoveryPref {
  track_id: number;
  rating: number | null;
  mood_tags: string[];
  radio_excluded: boolean;
  exclude_from_stats: boolean;
  notes: string | null;
}

export interface SmartPlaylistRules {
  artist?: string;
  album?: string;
  genre?: string;
  style?: string;
  folder?: string;
  file_format?: string;
  mood?: string;
  year_min?: number;
  year_max?: number;
  duration_min?: number;
  duration_max?: number;
  play_count_min?: number;
  play_count_max?: number;
  rating_min?: number;
  never_played?: boolean;
  is_favorite?: boolean;
  has_culture?: boolean;
  last_played_before_days?: number;
  added_within_days?: number;
}

export type SmartPlaylistSortBy =
  | 'title'
  | 'artist'
  | 'year'
  | 'play_count'
  | 'duration_seconds'
  | 'last_played_at'
  | 'indexed_at'
  | 'rating';

export interface SmartPlaylistSummary {
  id: number;
  name: string;
  description: string | null;
  icon: string | null;
  is_preset: boolean;
  rules: SmartPlaylistRules;
  sort_by: SmartPlaylistSortBy;
  sort_dir: 'asc' | 'desc';
  limit_count: number;
  track_count: number;
  created_at: string;
  updated_at: string;
}

export interface SmartPlaylistDetail extends SmartPlaylistSummary {
  tracks: Array<Track & { rating?: number | null }>;
}

export interface DiscoveryGoal {
  code: string;
  title: string;
  description: string;
  target_value: number;
  current_value: number;
  unlocked: boolean;
  unlocked_at: string | null;
}

export interface GameSessionItem {
  id: number;
  game_type: GameType;
  difficulty: GameDifficulty;
  score: number;
  max_score: number;
  correct_count: number;
  attempts_count: number;
  completed_at: string | null;
}

export interface GamesSummaryResponse {
  total_score: number;
  level: number;
  games_played: number;
  history: GameSessionItem[];
  goals: DiscoveryGoal[];
}

export interface BlindTestRound {
  round_id: number;
  track_id: number;
  stream_url: string;
  start_seconds: number;
  clip_seconds: number;
  prompt: string;
  options: string[];
}

export interface BlindTestResponse {
  game_type: 'blind_test';
  mode: 'title' | 'artist' | 'album';
  difficulty: GameDifficulty;
  rounds: BlindTestRound[];
  empty_reason?: string;
}

export interface BlindTestCheckResponse {
  correct: boolean;
  expected: string;
  points: number;
  track: {
    id: number;
    title: string;
    artist: string | null;
    album: string | null;
    year: number | null;
  };
}

export interface CoverGameRound {
  round_id: number;
  album_id: number;
  cover_url: string;
  has_year: boolean;
  prompt: string;
  options: string[];
}

export interface CoverGameResponse {
  game_type: 'covers';
  difficulty: GameDifficulty;
  rounds: CoverGameRound[];
  empty_reason?: string;
}

export interface CoverCheckResponse {
  correct: boolean;
  expected_album: string;
  expected_artist: string | null;
  expected_year: number | null;
  year_bonus: number;
  points: number;
}

export interface YearsGameRound {
  round_id: number;
  item_type: 'track' | 'culture_song';
  item_id: number;
  title: string;
  artist: string;
  tolerance: number;
}

export interface YearsGameResponse {
  game_type: 'years';
  difficulty: GameDifficulty;
  rounds: YearsGameRound[];
  empty_reason?: string;
}

export interface YearsCheckResponse {
  correct: boolean;
  expected_year: number;
  delta: number;
  tolerance: number;
  points: number;
  label: string;
}

export interface QuizQuestion {
  question_id: number;
  question: string;
  options: string[];
  answer: string;
  source_note: string;
}

export interface QuizResponse {
  game_type: 'quiz';
  difficulty: GameDifficulty;
  questions: QuizQuestion[];
  empty_reason?: string;
}
