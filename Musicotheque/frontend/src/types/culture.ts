import type { Track } from './musicotheque';

export type CultureTab =
  | 'overview'
  | 'artists'
  | 'albums'
  | 'songs'
  | 'timeline'
  | 'encyclopedia'
  | 'glossary'
  | 'paths'
  | 'collections'
  | 'matches';

export interface CultureMedia {
  id: number;
  url: string;
  thumbnail_url: string | null;
  alt: string | null;
  kind: string;
  color: string | null;
  author: string | null;
  credit: string | null;
  attribution: string | null;
  attribution_required: boolean;
  license: string | null;
  license_url: string | null;
  source: string | null;
  source_url: string | null;
  source_entity_id: string | null;
  retrieved_at: string | null;
  reusable_offline: boolean;
}

export interface CultureImportSummary {
  id: number;
  source_project: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  inserted: number;
  updated: number;
  unchanged: number;
  rejected: number;
  incomplete: number;
  ambiguous: number;
}

export interface CultureStats {
  catalog_loaded: boolean;
  artists: number;
  albums: number;
  songs: number;
  songs_with_analysis: number;
  articles: number;
  glossary_terms: number;
  timeline_events: number;
  guided_paths: number;
  collections: number;
  media_records: number;
  reusable_media_records: number;
  matched_songs: number;
  certain_links: number;
  probable_links: number;
  ambiguous_links: number;
  regions: string[];
  styles: string[];
  last_import: CultureImportSummary | null;
}

export interface CultureArtistSummary {
  id: number;
  source_project: string;
  source_id: string;
  name: string;
  entity_type: string;
  years_active: string | null;
  birth_year: number | null;
  death_year: number | null;
  region: string | null;
  country: string | null;
  styles: string[];
  tagline: string | null;
  wikidata_id: string | null;
  musicbrainz_id: string | null;
  portrait_status: string;
  verification_status: string;
  source_url: string | null;
  license_note: string | null;
  image: CultureMedia | null;
  song_count: number;
  album_count: number;
  local_track_count: number;
}

export interface CultureAlbumSummary {
  id: number;
  source_project: string;
  source_id: string;
  title: string;
  artist_id: number | null;
  artist_name: string | null;
  year: number | null;
  release_date: string | null;
  label: string | null;
  country: string | null;
  format: string | null;
  genre: string | null;
  mood: string | null;
  description: string | null;
  commercial_success: string | null;
  tracks_count: number | null;
  song_count: number;
  local_owned_count: number;
  source_url: string | null;
  license_note: string | null;
  image: CultureMedia | null;
}

export interface CultureSongSummary {
  id: number;
  source_project: string;
  source_id: string;
  title: string;
  artist_id: number | null;
  artist_name: string | null;
  album_id: number | null;
  album_title: string | null;
  author: string | null;
  composer: string | null;
  year: number | null;
  duration_text: string | null;
  duration_seconds: number | null;
  style: string | null;
  story: string | null;
  has_analysis: boolean;
  verification_status: string;
  source_url: string | null;
  license_note: string | null;
  image: CultureMedia | null;
  local_count: number;
  has_local: boolean;
  ambiguous_count: number;
}

export interface CultureTrackMatch {
  link_id: number;
  confidence_level: 'certain' | 'probable' | 'ambiguous' | 'manual_confirmed' | 'manual_rejected';
  score: number;
  match_method?: string;
  version_label: string | null;
  is_user_verified?: boolean;
  notes?: string | null;
  track: Track;
}

export interface CultureSongAnalysis {
  is_curated: boolean;
  verse_summaries: Array<{ label: string; summary: string }>;
  message: string | null;
  metaphors: string[];
  historical_context: string | null;
  personal_interpretation: string | null;
  themes: string[];
}

export interface CultureArticleRef {
  id: number;
  source_id: string;
  title: string;
  subtitle: string | null;
  category: string | null;
  period?: string | null;
}

export interface CultureArtistDetail extends CultureArtistSummary {
  aliases: string[];
  biography: string | null;
  historical_context: string | null;
  influences: string[];
  gallery: CultureMedia[];
  albums: CultureAlbumSummary[];
  songs: CultureSongSummary[];
  local_tracks: Track[];
  related_articles: CultureArticleRef[];
  linked_local_artist_ids: number[];
}

export interface CultureAlbumDetail extends CultureAlbumSummary {
  gallery: CultureMedia[];
  songs: Array<CultureSongSummary & { local_matches: CultureTrackMatch[] }>;
  playable_tracks: Track[];
}

export interface CultureSongDetail extends CultureSongSummary {
  arranger: string | null;
  analysis: CultureSongAnalysis | null;
  historical_context: string | null;
  reprises: string[];
  distinctions: string[];
  musicbrainz_id: string | null;
  isrc: string | null;
  wikidata_id: string | null;
  gallery: CultureMedia[];
  local_matches: CultureTrackMatch[];
  ambiguous_matches: CultureTrackMatch[];
  related_articles: CultureArticleRef[];
}

export interface CultureArticle {
  id: number;
  source_id: string;
  title: string;
  subtitle: string | null;
  category: string | null;
  period: string | null;
  reading_time: string | null;
  color: string | null;
  summary: string | null;
  key_dates: Array<{ year?: string | number; label?: string; text?: string } | string>;
  sections: Array<{ title?: string; heading?: string; content?: string; body?: string; text?: string; paragraphs?: string[] }>;
  related_artists: Array<{ id: number; name: string }>;
  related_songs: Array<{ id: number; title: string; artist_name: string | null }>;
  related_albums: Array<{ id: number; title: string; artist_name: string | null }>;
  sources: Array<{ label?: string; title?: string; url?: string } | string>;
}

export interface CultureGlossaryTerm {
  id: number;
  source_id: string;
  term: string;
  category: string | null;
  subcategory: string | null;
  definition: string;
  everyday_meaning: string | null;
  song_meaning: string | null;
  examples: Array<string | { title?: string; artist?: string; note?: string }>;
  related_terms: string[];
}

export interface CultureTimelineEvent {
  id: number;
  source_id: string;
  year: number | null;
  period: string | null;
  category: string | null;
  title: string;
  sources: Array<{ label?: string; title?: string; url?: string } | string>;
  image: CultureMedia | null;
}

export interface CultureGuidedPath {
  id: number;
  source_id: string;
  title: string;
  subtitle: string | null;
  theme_label: string | null;
  duration_label: string | null;
  color: string | null;
  introduction: string | null;
  conclusion: string | null;
  steps: Array<{
    title?: string;
    period?: string;
    summary?: string;
    body?: string;
    note?: string;
    artistId?: string;
    songId?: string;
    articleId?: string;
    keyIdea?: string;
    listeningTip?: string;
  }>;
}

export interface CultureCollection {
  id: number;
  source_id: string;
  title: string;
  subtitle: string | null;
  description: string | null;
  color: string | null;
}

export interface CultureMatchRow {
  id: number;
  culture_song_id: number;
  track_id: number;
  confidence_level: 'certain' | 'probable' | 'ambiguous' | 'manual_confirmed' | 'manual_rejected';
  score: number;
  match_method: string;
  version_label: string | null;
  is_user_verified: boolean;
  notes: string | null;
  culture_song: {
    id: number;
    title: string;
    artist_name: string | null;
    album_title: string | null;
    year: number | null;
  } | null;
  track: Track | null;
}

export interface CultureSearchResponse {
  artists: CultureArtistSummary[];
  albums: CultureAlbumSummary[];
  songs: CultureSongSummary[];
  articles: Array<{ id: number; title: string; category: string | null; period: string | null }>;
  timeline: Array<{ id: number; year: number | null; title: string; period: string | null }>;
  glossary: Array<{ id: number; term: string; category: string | null; definition: string }>;
}

export interface CulturePaginated<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}
