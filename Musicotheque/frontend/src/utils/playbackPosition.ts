import { useEffect, useState } from 'react';
import type { PlayerStatus } from '../types/musicotheque';

/** Position of the real player: the last one it reported, plus the time played since. */
export function positionNow(status: PlayerStatus | null, now: number = performance.now()): number {
  if (!status) return 0;
  const elapsed = status.state === 'playing' && status.received_at ? Math.max(0, (now - status.received_at) / 1000) : 0;
  const position = status.position_seconds + elapsed;
  return status.duration_seconds > 0 ? Math.min(position, status.duration_seconds) : position;
}

export function usePlaybackPosition(status: PlayerStatus | null, intervalMs: number): number {
  const [position, setPosition] = useState(() => positionNow(status));
  useEffect(() => {
    setPosition(positionNow(status));
    if (status?.state !== 'playing') return;
    const timer = window.setInterval(() => setPosition(positionNow(status)), intervalMs);
    return () => window.clearInterval(timer);
  }, [status, intervalMs]);
  return position;
}
