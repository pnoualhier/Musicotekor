import { tr, locale } from '../i18n';
import { useEffect, useState, type ReactNode } from 'react';
import { api } from '../services/api';
import { discoveryApi } from '../services/discoveryApi';
import type { TrackDiscoveryPref } from '../types/discovery';
import type { LyricsResponse, ReplayGainInfo, Track } from '../types/musicotheque';
import { formatDb } from '../utils/audio';
import { availabilityLabel, formatDuration, formatFileSize } from '../utils/format';
import { useTrackActions } from '../utils/trackActions';
import { Dialog, secondaryButtonClass } from './Dialog';
import { ratingText } from './StarRating';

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

  const [prefs, setPrefs] = useState<TrackDiscoveryPref | 'error' | null>(null);
  const actions = useTrackActions();

  useEffect(() => {
    let cancelled = false;
    discoveryApi.getTrackPrefs(track.id).then((r) => !cancelled && setPrefs(r)).catch(() => !cancelled && setPrefs('error'));
    api.getTrackReplayGain(track.id).then((r) => !cancelled && setGain(r)).catch(() => !cancelled && setGain('error'));
    api.getLyrics(track.id).then((r) => !cancelled && setLyrics(r)).catch(() => !cancelled && setLyrics('error'));
    return () => {
      cancelled = true;
    };
  }, [track.id]);

  const describe = (value: number | null, peak: number | null) =>
    value === null
      ? tr('Absent')
      : `${formatDb(value)}${peak === null ? tr(', crête inconnue') : tr(', crête {v}', { v: peak.toLocaleString(locale(), { maximumFractionDigits: 3 }) })}`;

  return (
    <Dialog title={tr('Détails du morceau')} subtitle={track.title} onClose={onClose} widthClass="max-w-lg">
      <div className="p-5 text-xs">
        <dl className="divide-y divide-slate-100 dark:divide-slate-800/60">
          <Row label={tr('Artiste')}>{track.artist || '—'}</Row>
          <Row label={tr('Album')}>{track.album || '—'}</Row>
          <Row label={tr('Durée')}>{formatDuration(track.duration_seconds)}</Row>
          <Row label={tr('Format')}>
            {track.file_format.toUpperCase()}
            {track.bitrate_kbps ? tr(' · {bitrate_kbps} kbit/s', { bitrate_kbps: track.bitrate_kbps }) : ''}
            {track.sample_rate_hz ? tr(' · {v} kHz', { v: (track.sample_rate_hz / 1000).toLocaleString(locale()) }) : ''}
            {` · ${formatFileSize(track.file_size)}`}
          </Row>
          <Row label={tr('Ma note')}>{prefs === null ? tr('Lecture…') : prefs === 'error' ? tr('Illisible') : ratingText(prefs.rating)}</Row>
          {prefs !== null && prefs !== 'error' && prefs.mood_tags.length > 0 && <Row label={tr('Mes tags')}>{prefs.mood_tags.join(', ')}</Row>}
          {prefs !== null && prefs !== 'error' && prefs.notes && (
            <Row label={tr('Mon annotation')}><span className="whitespace-pre-wrap select-text">{prefs.notes}</span></Row>
          )}
          <Row label={tr('ReplayGain morceau')}>
            {gain === null ? tr('Lecture…') : gain === 'error' ? tr('Illisible') : describe(gain.track_gain_db, gain.track_peak)}
          </Row>
          <Row label={tr('ReplayGain album')}>
            {gain === null ? tr('Lecture…') : gain === 'error' ? tr('Illisible') : describe(gain.album_gain_db, gain.album_peak)}
          </Row>
          <Row label={tr('Paroles')}>
            {lyrics === null
              ? tr('Recherche…')
              : lyrics === 'error'
                ? tr('Illisibles')
                : !lyrics.found
                  ? tr('Aucune')
                  : lyrics.synced
                    ? tr('Synchronisées')
                    : tr('Non synchronisées')}
          </Row>
          <Row label={tr('État')}>{availabilityLabel(track.availability)}</Row>
          <Row label={tr('Fichier')}>
            <span className="font-mono-tabular break-all select-text">{track.file_path}</span>
          </Row>
        </dl>
        <div className="flex justify-end gap-2 pt-4">
          {actions && (
            <button
              type="button" className={secondaryButtonClass}
              onClick={() => {
                onClose();
                actions.editPersonal([track.id], track.title);
              }}
            >{tr('Note, tags et annotation…')}</button>
          )}
          <button type="button" onClick={onClose} className={secondaryButtonClass}>{tr('Fermer')}</button>
        </div>
      </div>
    </Dialog>
  );
}
