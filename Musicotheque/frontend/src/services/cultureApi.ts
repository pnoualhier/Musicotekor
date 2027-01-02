import { tr, trServer } from '../i18n';
import type {
  CultureAlbumDetail,
  CultureAlbumSummary,
  CultureArticle,
  CultureArtistDetail,
  CultureArtistSummary,
  CultureCollection,
  CultureGlossaryTerm,
  CultureGuidedPath,
  CultureMatchRow,
  CulturePaginated,
  CultureSearchResponse,
  CultureSongDetail,
  CultureSongSummary,
  CultureStats,
  CultureTimelineEvent,
} from '../types/culture';

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

async function cultureRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...(init.body ? { 'Content-Type': 'application/json' } : {}),
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = tr('Erreur HTTP {status}', { status: res.status });
    try {
      const body = await res.json();
      if (body && typeof body.detail === 'string') detail = body.detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(trServer(detail));
  }
  return (await res.json()) as T;
}

export const cultureApi = {
  getStats: () => cultureRequest<CultureStats>('/api/culture/stats'),

  runImport: (runMatching = true) =>
    cultureRequest<{
      import: {
        run_id: number | null;
        source_project: string;
        status: string;
        totals: {
          inserted: number;
          updated: number;
          unchanged: number;
          rejected: number;
          incomplete: number;
          ambiguous: number;
          media_inserted: number;
        };
      };
      matching: Record<string, number> | null;
    }>('/api/culture/import', {
      method: 'POST',
      body: JSON.stringify({ run_matching: runMatching }),
    }),

  search: (q: string, limit = 6) =>
    cultureRequest<CultureSearchResponse>(`/api/culture/search${buildQuery({ q, limit })}`),

  listArtists: (params: {
    search?: string;
    region?: string;
    style?: string;
    local_only?: boolean;
    offset?: number;
    limit?: number;
  } = {}) => cultureRequest<CulturePaginated<CultureArtistSummary>>(`/api/culture/artists${buildQuery(params)}`),

  getArtist: (artistId: number) => cultureRequest<CultureArtistDetail>(`/api/culture/artists/${artistId}`),

  listAlbums: (params: {
    search?: string;
    artist_id?: number;
    format?: string;
    local_only?: boolean;
    offset?: number;
    limit?: number;
  } = {}) => cultureRequest<CulturePaginated<CultureAlbumSummary>>(`/api/culture/albums${buildQuery(params)}`),

  getAlbum: (albumId: number) => cultureRequest<CultureAlbumDetail>(`/api/culture/albums/${albumId}`),

  listSongs: (params: {
    search?: string;
    artist_id?: number;
    album_id?: number;
    style?: string;
    analyzed_only?: boolean;
    local_only?: boolean;
    offset?: number;
    limit?: number;
  } = {}) => cultureRequest<CulturePaginated<CultureSongSummary>>(`/api/culture/songs${buildQuery(params)}`),

  getSong: (songId: number) => cultureRequest<CultureSongDetail>(`/api/culture/songs/${songId}`),

  listArticles: (category?: string) =>
    cultureRequest<{ items: CultureArticle[]; categories: string[] }>(
      `/api/culture/articles${buildQuery({ category })}`
    ),

  listGlossary: (params: { search?: string; category?: string } = {}) =>
    cultureRequest<{ items: CultureGlossaryTerm[]; categories: string[] }>(
      `/api/culture/glossary${buildQuery(params)}`
    ),

  listTimeline: () => cultureRequest<{ items: CultureTimelineEvent[] }>('/api/culture/timeline'),

  listGuidedPaths: () => cultureRequest<{ items: CultureGuidedPath[] }>('/api/culture/guided-paths'),

  listCollections: () => cultureRequest<{ items: CultureCollection[] }>('/api/culture/collections'),

  listMatches: (params: { confidence?: string; offset?: number; limit?: number } = {}) =>
    cultureRequest<CulturePaginated<CultureMatchRow>>(`/api/culture/matches${buildQuery(params)}`),

  runMatching: () =>
    cultureRequest<Record<string, number>>('/api/culture/matches/run', { method: 'POST' }),

  updateMatch: (linkId: number, confidence_level: 'manual_confirmed' | 'manual_rejected', notes?: string) =>
    cultureRequest<{ id: number; confidence_level: string }>(`/api/culture/matches/${linkId}`, {
      method: 'PATCH',
      body: JSON.stringify({ confidence_level, notes }),
    }),

  createManualLink: (culture_song_id: number, track_id: number, version_label?: string, notes?: string) =>
    cultureRequest<{ id: number; confidence_level: string }>('/api/culture/matches', {
      method: 'POST',
      body: JSON.stringify({ culture_song_id, track_id, version_label, notes }),
    }),

  deleteMatch: (linkId: number) =>
    cultureRequest<{ deleted: boolean }>(`/api/culture/matches/${linkId}`, { method: 'DELETE' }),
};
