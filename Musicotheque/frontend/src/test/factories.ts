import type { PlayerStatus, Track } from '../types/musicotheque';

export function makeTrack(id: number, patch: Partial<Track> = {}): Track {
  return {
    id, location_id: 1, file_path: `/music/${id}.mp3`, filename: `${id}.mp3`, file_format: 'mp3', file_size: 1000,
    file_mtime: 0, title: `Titre ${id}`, artist_id: 1, artist: 'Artiste', album_artist_id: 1, album_artist: 'Artiste',
    album_id: 1, album: 'Album', genre_id: 1, genre: 'Rock', year: 2000, track_number: id, disc_number: 1,
    duration_seconds: 180, bitrate_kbps: 128, sample_rate_hz: 44100, channels: 2, metadata_error: null,
    availability: 'present', is_favorite: false, play_count: 0, last_played_at: null, indexed_at: null,
    updated_at: null, missing_since: null, ...patch,
  };
}

export function makeStatus(patch: Partial<PlayerStatus> = {}): PlayerStatus {
  return {
    state: 'playing', position_seconds: 30, duration_seconds: 180, volume: 50, muted: false, shuffle: false,
    repeat_mode: 'off', current_track: makeTrack(1), queue_length: 3, queue_index: 0, last_error: null,
    engine: { name: 'null', display_name: 'Moteur virtuel', supports_seek: true, supports_live_pause: true, notes: '' },
    ...patch,
  };
}
