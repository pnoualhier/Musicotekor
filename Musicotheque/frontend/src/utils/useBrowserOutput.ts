import { useCallback, useEffect, useRef, useState } from 'react';
import { api, getAlbumCoverUrl } from '../services/api';
import type { PlayerStatus } from '../types/musicotheque';
import { BrowserOutput } from './browserOutput';

interface Commands {
  onPlayPause: () => void;
  onStop: () => void;
  onNext: () => void;
  onPrevious: () => void;
  onSeek: (seconds: number) => void;
}

/** Plays the sound in this page when the « browser » engine is chosen (see BrowserOutput). */
export function useBrowserOutput(
  status: PlayerStatus | null,
  setStatus: (status: PlayerStatus) => void,
  commands: Commands
): { elsewhere: boolean; listenHere: () => void } {
  const ref = useRef<BrowserOutput | null>(null);
  const [client, setClient] = useState<string | null>(null);
  const latest = useRef({ status, commands, setStatus });
  latest.current = { status, commands, setStatus };

  useEffect(() => {
    const output = new BrowserOutput(new Audio(), {
      claim: async (id, unplayable) => latest.current.setStatus(await api.claimBrowserOutput(id, unplayable)),
      report: api.reportBrowserOutput,
      release: api.releaseBrowserOutput,
    });
    ref.current = output;
    setClient(output.client);
    output.sync(latest.current.status);
    const leave = () => output.leave();
    window.addEventListener('pagehide', leave);
    return () => {
      window.removeEventListener('pagehide', leave);
      output.dispose();
      ref.current = null;
    };
  }, []);

  useEffect(() => ref.current?.sync(status), [status]);

  const isBrowser = status?.engine.name === 'browser';
  const here = isBrowser && client !== null && status?.output?.client === client;
  const track = status?.current_track ?? null;
  const state = status?.state;

  // The browser's own controls (media keys, lock screen) act on the Core player, like every other button.
  useEffect(() => {
    const session = navigator.mediaSession;
    if (!session || !here) return;
    const act = (wanted: 'playing' | 'paused') => () => {
      if ((latest.current.status?.state === 'playing') !== (wanted === 'playing')) latest.current.commands.onPlayPause();
    };
    const handlers: Array<[MediaSessionAction, MediaSessionActionHandler]> = [
      ['play', act('playing')],
      ['pause', act('paused')],
      ['stop', () => latest.current.commands.onStop()],
      ['nexttrack', () => latest.current.commands.onNext()],
      ['previoustrack', () => latest.current.commands.onPrevious()],
      ['seekto', (details) => details.seekTime !== undefined && latest.current.commands.onSeek(details.seekTime)],
    ];
    const set = (action: MediaSessionAction, handler: MediaSessionActionHandler | null) => {
      try {
        session.setActionHandler(action, handler);
      } catch {
        // Action unknown to this browser.
      }
    };
    handlers.forEach(([action, handler]) => set(action, handler));
    return () => {
      handlers.forEach(([action]) => set(action, null));
      session.metadata = null;
      session.playbackState = 'none';
    };
  }, [here]);

  useEffect(() => {
    const session = navigator.mediaSession;
    if (!session || !here) return;
    session.playbackState = state === 'playing' ? 'playing' : state === 'paused' ? 'paused' : 'none';
    const cover = getAlbumCoverUrl(track?.album_id);
    session.metadata = track
      ? new MediaMetadata({
          title: track.title,
          artist: track.artist ?? '',
          album: track.album ?? '',
          artwork: cover ? [{ src: cover }] : [],
        })
      : null;
  }, [here, state, track?.id, track?.title, track?.artist, track?.album, track?.album_id]);

  const listenHere = useCallback(() => void ref.current?.takeOver().catch(() => undefined), []);
  return { elsewhere: Boolean(isBrowser && client && status?.output?.client && !here), listenHere };
}
