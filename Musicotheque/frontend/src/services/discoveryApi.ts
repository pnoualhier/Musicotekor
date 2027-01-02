import { tr, currentLanguage } from '../i18n';
import { ApiError, getApiBaseUrl } from './api';
import type {
  BlindTestCheckResponse,
  BlindTestResponse,
  CoverCheckResponse,
  CoverGameResponse,
  DiscoveryHomeResponse,
  DiscoveryStatsResponse,
  GameDifficulty,
  GameType,
  GamesSummaryResponse,
  HistoryFilters,
  HistorySort,
  ListeningHistoryItem,
  ListeningHistoryResponse,
  QuizResponse,
  RadioFacets,
  RadioSession,
  RadioType,
  RecommendationsResponse,
  SmartPlaylistDetail,
  PeriodChoice,
  PersonalTags,
  SmartPlaylistPreview,
  SmartRuleSet,
  SmartPlaylistSortBy,
  SmartPlaylistSummary,
  TrackDiscoveryPref,
  YearsCheckResponse,
  YearsGameResponse,
} from '../types/discovery';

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
        // Ignore non-JSON error bodies.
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
      throw new ApiError(0, tr('Délai dépassé lors de la communication avec le backend local.'));
    }
    throw new ApiError(0, tr('Backend local inaccessible.'));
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

export function resolveDiscoveryMediaUrl(relativePath: string): string {
  if (!relativePath) return '';
  if (/^https?:\/\//i.test(relativePath)) return relativePath;
  return `${getApiBaseUrl()}${relativePath}`;
}

export const discoveryApi = {
  getHome: () => request<DiscoveryHomeResponse>('/api/discovery/home'),
  getStats: (when: PeriodChoice, refresh = false) =>
    request<DiscoveryStatsResponse>(`/api/discovery/stats${buildQuery({ ...when, refresh: refresh || undefined })}`, {}, 30000),
  statsExportUrl: (when: PeriodChoice, format: 'csv' | 'json') =>
    `${getApiBaseUrl()}/api/discovery/stats/export${buildQuery({ ...when, format, lang: currentLanguage() })}`,
  getRecommendations: (limit = 24) =>
    request<RecommendationsResponse>(`/api/discovery/recommendations${buildQuery({ limit })}`),

  // History & track prefs
  getHistory: (params: HistoryFilters & { sort_by?: HistorySort; sort_dir?: 'asc' | 'desc'; offset?: number; limit?: number }) =>
    request<ListeningHistoryResponse>(`/api/discovery/history${buildQuery({ ...params })}`),
  historyExportUrl: (filters: HistoryFilters, format: 'csv' | 'json') =>
    `${getApiBaseUrl()}/api/discovery/history/export${buildQuery({ ...filters, format, lang: currentLanguage() })}`,
  setHistoryExcluded: (entryId: number, excluded_from_stats: boolean) =>
    request<Pick<ListeningHistoryItem, 'id' | 'excluded_from_stats'>>(`/api/discovery/history/${entryId}`, {
      method: 'PATCH',
      body: JSON.stringify({ excluded_from_stats }),
    }),
  deleteHistory: (entryId: number) =>
    request<{ deleted: boolean; id: number }>(`/api/discovery/history/${entryId}`, {
      method: 'DELETE',
    }),
  getTrackPrefs: (trackId: number) => request<TrackDiscoveryPref>(`/api/discovery/tracks/${trackId}/prefs`),
  updateTrackPrefs: (
    trackId: number,
    payload: {
      rating?: number | null;
      clear_rating?: boolean;
      mood_tags?: string[];
      radio_excluded?: boolean;
      exclude_from_stats?: boolean;
      notes?: string;
    }
  ) =>
    request<TrackDiscoveryPref>(`/api/discovery/tracks/${trackId}/prefs`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  updateManyTrackPrefs: (payload: {
    track_ids: number[];
    rating?: number;
    clear_rating?: boolean;
    add_tags: string[];
    remove_tags: string[];
  }) =>
    request<{ changed: number }>('/api/discovery/tracks/prefs', { method: 'POST', body: JSON.stringify(payload) }),
  listPersonalTags: () => request<PersonalTags>('/api/discovery/tags'),

  // Smart playlists
  listSmartPlaylists: () => request<{ items: SmartPlaylistSummary[] }>('/api/discovery/smart-playlists'),
  getSmartPlaylist: (playlistId: number, seed?: number) =>
    request<SmartPlaylistDetail>(`/api/discovery/smart-playlists/${playlistId}${buildQuery({ seed })}`),
  previewSmartPlaylist: (payload: {
    rules: SmartRuleSet;
    sort_by: SmartPlaylistSortBy;
    sort_dir: 'asc' | 'desc';
    limit_count: number;
  }) =>
    request<SmartPlaylistPreview>('/api/discovery/smart-playlists/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createSmartPlaylist: (payload: {
    name: string;
    description?: string;
    icon?: string;
    rules: SmartRuleSet;
    sort_by: SmartPlaylistSortBy;
    sort_dir: 'asc' | 'desc';
    limit_count: number;
  }) =>
    request<SmartPlaylistDetail>('/api/discovery/smart-playlists', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateSmartPlaylist: (
    playlistId: number,
    payload: {
      name?: string;
      description?: string;
      rules?: SmartRuleSet;
      sort_by?: SmartPlaylistSortBy;
      sort_dir?: 'asc' | 'desc';
      limit_count?: number;
    }
  ) =>
    request<SmartPlaylistDetail>(`/api/discovery/smart-playlists/${playlistId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSmartPlaylist: (playlistId: number) =>
    request<{ deleted: boolean; id: number }>(`/api/discovery/smart-playlists/${playlistId}`, {
      method: 'DELETE',
    }),

  // Radios
  getRadioFacets: () => request<RadioFacets>('/api/discovery/radios/facets'),
  listRadios: (limit = 10) => request<{ items: RadioSession[] }>(`/api/discovery/radios${buildQuery({ limit })}`),
  getActiveRadio: () => request<{ radio: RadioSession | null }>('/api/discovery/radios/active'),
  createRadio: (payload: { radio_type: RadioType; seed: Record<string, unknown>; limit?: number }) =>
    request<RadioSession>('/api/discovery/radios', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  excludeFromRadio: (radioId: number, track_id: number) =>
    request<RadioSession>(`/api/discovery/radios/${radioId}/exclude`, {
      method: 'POST',
      body: JSON.stringify({ track_id }),
    }),

  // Games
  getGamesSummary: () => request<GamesSummaryResponse>('/api/discovery/games/summary'),
  startBlindTest: (params: {
    count?: number;
    difficulty?: GameDifficulty;
    clip_seconds?: number;
    mode?: 'title' | 'artist' | 'album';
  }) => request<BlindTestResponse>(`/api/discovery/games/blind-test${buildQuery(params)}`),
  checkBlindTest: (payload: {
    track_id: number;
    mode: 'title' | 'artist' | 'album';
    answer: string;
    difficulty: GameDifficulty;
  }) =>
    request<BlindTestCheckResponse>('/api/discovery/games/blind-test/check', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  startCoverGame: (params: { count?: number; difficulty?: GameDifficulty }) =>
    request<CoverGameResponse>(`/api/discovery/games/covers${buildQuery(params)}`),
  checkCover: (payload: {
    album_id: number;
    answer: string;
    year_guess?: number;
    difficulty: GameDifficulty;
  }) =>
    request<CoverCheckResponse>('/api/discovery/games/covers/check', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  startYearsGame: (params: { count?: number; difficulty?: GameDifficulty }) =>
    request<YearsGameResponse>(`/api/discovery/games/years${buildQuery(params)}`),
  checkYears: (payload: {
    item_type: 'track' | 'culture_song';
    item_id: number;
    year_guess: number;
    difficulty: GameDifficulty;
  }) =>
    request<YearsCheckResponse>('/api/discovery/games/years/check', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  startQuiz: (params: { count?: number; difficulty?: GameDifficulty }) =>
    request<QuizResponse>(`/api/discovery/games/quiz${buildQuery(params)}`),
  saveGameSession: (payload: {
    game_type: GameType;
    difficulty: GameDifficulty;
    score: number;
    max_score: number;
    correct_count: number;
    attempts_count: number;
    details?: Record<string, unknown>;
  }) =>
    request<GamesSummaryResponse['history'][number]>('/api/discovery/games/sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
