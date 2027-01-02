import { tr } from '../i18n';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type TracksQuery } from '../services/api';
import type { Track } from '../types/musicotheque';

export const LIST_PAGE = 100;
const SCROLL_PAUSE_MS = 60;

export interface TrackList {
  /** Every matching track, in order. */
  ids: number[];
  /** Same length as `ids`; rows not received yet are undefined. */
  tracks: Array<Track | undefined>;
  loading: boolean;
  onVisibleRange: (start: number, end: number) => void;
}

/**
 * A list of any length: ids come at once (small), rows come by pages as they become visible.
 * When the library changes, the rows on screen are refreshed in place, without going blank.
 */
export function useTrackList(
  query: TracksQuery | null,
  refreshToken: number,
  onError: (message: string) => void
): TrackList {
  const key = query ? JSON.stringify(query) : '';
  const [list, setList] = useState<{ key: string; ids: number[]; tracks: Array<Track | undefined> }>({
    key: '', ids: [], tracks: [],
  });
  const [loading, setLoading] = useState(Boolean(key));
  const generation = useRef(0);
  const shownKey = useRef('');
  const pages = useRef(new Set<number>());
  const visible = useRef<[number, number]>([0, LIST_PAGE]);
  const timer = useRef<number | undefined>(undefined);

  const loadVisible = useCallback(
    (run: number, count: number) => {
      const [start, end] = visible.current;
      const last = Math.min(count, end) - 1;
      for (let page = Math.floor(start / LIST_PAGE); page <= Math.floor(last / LIST_PAGE); page += 1) {
        if (pages.current.has(page)) continue;
        pages.current.add(page);
        const offset = page * LIST_PAGE;
        api
          .getTracks({ ...(JSON.parse(shownKey.current) as TracksQuery), offset, limit: LIST_PAGE })
          .then((res) => {
            if (run !== generation.current) return;
            setList((prev) => {
              const tracks = prev.tracks.slice();
              const ids = prev.ids.slice();
              res.items.forEach((track, i) => {
                if (offset + i >= ids.length) return;
                tracks[offset + i] = track;
                ids[offset + i] = track.id;
              });
              return { ...prev, ids, tracks };
            });
          })
          .catch((err) => {
            if (run !== generation.current) return;
            pages.current.delete(page);
            onError(err instanceof Error ? err.message : tr('Impossible de charger les morceaux.'));
          });
      }
    },
    [onError]
  );

  useEffect(() => {
    const run = ++generation.current;
    if (!key) {
      shownKey.current = '';
      setList({ key: '', ids: [], tracks: [] });
      setLoading(false);
      return;
    }
    const sameQuery = shownKey.current === key;
    if (!sameQuery) setLoading(true);
    // Short pause: one request per typing pause, not per letter.
    const start = window.setTimeout(async () => {
      try {
        const { ids } = await api.getTrackIds(JSON.parse(key) as TracksQuery);
        if (run !== generation.current) return;
        shownKey.current = key;
        pages.current = new Set();
        if (!sameQuery) visible.current = [0, LIST_PAGE];
        setList((prev) => {
          const known = new Map(prev.tracks.flatMap((t) => (t ? [[t.id, t] as const] : [])));
          return { key, ids, tracks: ids.map((id) => known.get(id)) };
        });
        loadVisible(run, ids.length);
      } catch (err) {
        if (run === generation.current) onError(err instanceof Error ? err.message : tr('Impossible de charger les morceaux.'));
      } finally {
        if (run === generation.current) setLoading(false);
      }
    }, 120);
    return () => window.clearTimeout(start);
  }, [key, refreshToken, onError, loadVisible]);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const count = list.ids.length;
  const onVisibleRange = useCallback(
    (start: number, end: number) => {
      visible.current = [start, end];
      window.clearTimeout(timer.current);
      // Dragging the scrollbar across the whole library only loads the place where it stops.
      timer.current = window.setTimeout(() => {
        if (shownKey.current) loadVisible(generation.current, count);
      }, SCROLL_PAUSE_MS);
    },
    [count, loadVisible]
  );

  return { ids: list.ids, tracks: list.tracks, loading, onVisibleRange };
}
