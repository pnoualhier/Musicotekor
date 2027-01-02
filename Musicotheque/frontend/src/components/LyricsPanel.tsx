import { tr, trServer } from '../i18n';
import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { api } from '../services/api';
import type { LyricsResponse, PlayerStatus } from '../types/musicotheque';
import { usePlaybackPosition } from '../utils/playbackPosition';

const SOURCES: Record<string, string> = {
  lrc: tr('fichier .lrc'),
  txt: tr('fichier texte'),
  tag: tr('tags du morceau'),
  tag_synced: tr('tags du morceau'),
};
const RESYNC_MS = 10_000;

interface LyricsPanelProps {
  status: PlayerStatus | null;
  onClose: () => void;
  onSeek: (seconds: number) => void;
  /** Ask the backend for the real position, so that a long song never drifts. */
  onResync: () => void;
}

/** Index of the line being sung, -1 before the first one. */
export function activeLine(lines: LyricsResponse['lines'], position: number): number {
  let low = 0;
  let high = lines.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if ((lines[mid].time ?? 0) <= position) low = mid + 1;
    else high = mid;
  }
  return low - 1;
}

export function LyricsPanel({ status, onClose, onSeek, onResync }: LyricsPanelProps) {
  const track = status?.current_track ?? null;
  const trackId = track?.id ?? null;
  const [lyrics, setLyrics] = useState<LyricsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const position = usePlaybackPosition(status, 200);
  const activeRef = useRef<HTMLButtonElement>(null);
  const playing = status?.state === 'playing';

  useEffect(() => {
    setLyrics(null);
    setError(null);
    if (trackId === null) return;
    let cancelled = false;
    api
      .getLyrics(trackId)
      .then((res) => !cancelled && setLyrics(res))
      .catch((err) => !cancelled && setError(err instanceof Error ? err.message : tr('Paroles illisibles.')));
    return () => {
      cancelled = true;
    };
  }, [trackId]);

  const synced = Boolean(lyrics?.synced);
  useEffect(() => {
    if (!synced || !playing) return;
    const timer = window.setInterval(onResync, RESYNC_MS);
    return () => window.clearInterval(timer);
  }, [synced, playing, onResync]);

  const current = lyrics?.synced ? activeLine(lyrics.lines, position) : -1;
  useEffect(() => {
    const smooth = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    activeRef.current?.scrollIntoView({ block: 'center', behavior: smooth ? 'smooth' : 'auto' });
  }, [current]);

  return (
    <aside
      className="w-80 max-md:absolute max-md:inset-0 max-md:z-20 max-md:w-full shrink-0 border-l border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#11141C] flex flex-col"
      aria-label={tr('Paroles')}
    >
      <div className="h-14 shrink-0 px-4 flex items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Paroles')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
            {track ? track.title : tr('Aucune lecture en cours')}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={tr('Fermer les paroles')}
          className="p-1.5 rounded text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-4" tabIndex={0} aria-label={tr('Texte des paroles')} role="region">
        {error ? (
          <p role="alert" className="text-xs text-rose-700 dark:text-rose-300">{error}</p>
        ) : !track ? (
          <p className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">{tr('Lancez un morceau pour voir ses paroles.')}</p>
        ) : !lyrics ? (
          <p className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">{tr('Chargement…')}</p>
        ) : !lyrics.found ? (
          <div className="py-8 text-center">
            <p className="text-sm font-medium text-slate-700 dark:text-slate-300">{tr('Pas de paroles pour ce morceau')}</p>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{tr('Ajoutez un fichier .lrc ou .txt du même nom à côté du morceau.')}</p>
          </div>
        ) : lyrics.synced ? (
          <ol className="space-y-1">
            {lyrics.lines.map((line, idx) => (
              <li key={idx}>
                <button
                  ref={idx === current ? activeRef : undefined}
                  type="button"
                  onClick={() => onSeek(line.time ?? 0)}
                  aria-current={idx === current ? 'true' : undefined}
                  className={`w-full min-h-6 rounded px-2 py-1 text-left text-sm transition-colors hover:bg-slate-100 dark:hover:bg-slate-800 ${
                    idx === current
                      ? 'font-semibold text-teal-700 dark:text-teal-300'
                      : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  {line.text || '♪'}
                </button>
              </li>
            ))}
          </ol>
        ) : (
          <div className="text-sm leading-6 text-slate-700 dark:text-slate-300 whitespace-pre-wrap select-text">
            {lyrics.lines.map((line) => line.text).join('\n')}
          </div>
        )}
      </div>

      {lyrics && (lyrics.found || lyrics.warnings.length > 0) && (
        <div className="shrink-0 px-4 py-2 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-500 dark:text-slate-400 space-y-0.5">
          {lyrics.found && (
            <p>
              {lyrics.synced ? tr('Synchronisées') : tr('Non synchronisées')} · {SOURCES[lyrics.source ?? ''] ?? lyrics.source}
            </p>
          )}
          {lyrics.warnings.map((w) => (
            <p key={w}>{trServer(w)}</p>
          ))}
        </div>
      )}
    </aside>
  );
}
