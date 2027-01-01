import { useEffect, useState, type ReactNode } from 'react';
import { api } from '../services/api';
import type { LyricsResponse, ReplayGainInfo, Track } from '../types/musicotheque';
import { formatDb } from '../utils/audio';
import { availabilityLabel, formatDuration, formatFileSize } from '../utils/format';
import { Dialog, secondaryButtonClass } from './Dialog';

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[9rem_minmax(0,1fr)] gap-3 py-1.5">
      <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
      <dd className="text-slate-900 dark:text-slate-100 break-words">{children}</dd>
    </div>
  );
}

export function TrackDetailsDialog({ track, onClose }: { track: Track; onClose: () => void }) {
  const [gain, setGain] = useState<ReplayGainInfo | 'error' | null>(null);
  const [lyrics, setLyrics] = useState<LyricsResponse | 'error' | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.getTrackReplayGain(track.id).then((r) => !cancelled && setGain(r)).catch(() => !cancelled && setGain('error'));
    api.getLyrics(track.id).then((r) => !cancelled && setLyrics(r)).catch(() => !cancelled && setLyrics('error'));
    return () => {
      cancelled = true;
    };
  }, [track.id]);

  const describe = (value: number | null, peak: number | null) =>
    value === null
      ? 'Absent'
      : `${formatDb(value)}${peak === null ? ', crête inconnue' : `, crête ${peak.toLocaleString('fr-FR', { maximumFractionDigits: 3 })}`}`;

  return (
    <Dialog title="Détails du morceau" subtitle={track.title} onClose={onClose} widthClass="max-w-lg">
      <div className="p-5 text-xs">
        <dl className="divide-y divide-slate-100 dark:divide-slate-800/60">
          <Row label="Artiste">{track.artist || '—'}</Row>
          <Row label="Album">{track.album || '—'}</Row>
          <Row label="Durée">{formatDuration(track.duration_seconds)}</Row>
          <Row label="Format">
            {track.file_format.toUpperCase()}
            {track.bitrate_kbps ? ` · ${track.bitrate_kbps} kbit/s` : ''}
            {track.sample_rate_hz ? ` · ${(track.sample_rate_hz / 1000).toLocaleString('fr-FR')} kHz` : ''}
            {` · ${formatFileSize(track.file_size)}`}
          </Row>
          <Row label="ReplayGain morceau">
            {gain === null ? 'Lecture…' : gain === 'error' ? 'Illisible' : describe(gain.track_gain_db, gain.track_peak)}
          </Row>
          <Row label="ReplayGain album">
            {gain === null ? 'Lecture…' : gain === 'error' ? 'Illisible' : describe(gain.album_gain_db, gain.album_peak)}
          </Row>
          <Row label="Paroles">
            {lyrics === null
              ? 'Recherche…'
              : lyrics === 'error'
                ? 'Illisibles'
                : !lyrics.found
                  ? 'Aucune'
                  : lyrics.synced
                    ? 'Synchronisées'
                    : 'Non synchronisées'}
          </Row>
          <Row label="État">{availabilityLabel(track.availability)}</Row>
          <Row label="Fichier">
            <span className="font-mono-tabular break-all select-text">{track.file_path}</span>
          </Row>
        </dl>
        <div className="flex justify-end pt-4">
          <button type="button" onClick={onClose} className={secondaryButtonClass}>
            Fermer
          </button>
        </div>
      </div>
    </Dialog>
  );
}
