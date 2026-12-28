import { useEffect, useRef, useState } from 'react';
import { Disc3, Mic2, Play, Search, X } from 'lucide-react';
import { api } from '../services/api';
import type { Album, Artist, Track } from '../types/musicotheque';
import { formatDuration } from '../utils/format';

interface GlobalSearchBarProps {
  onPlayTrack: (track: Track, context: Track[]) => void;
  onSelectArtist: (artistId: number) => void;
  onSelectAlbum: (albumId: number) => void;
  onShowAllResults: (query: string) => void;
}

export function GlobalSearchBar({
  onPlayTrack,
  onSelectArtist,
  onSelectAlbum,
  onShowAllResults,
}: GlobalSearchBarProps) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [artists, setArtists] = useState<Artist[]>([]);
  const [albums, setAlbums] = useState<Album[]>([]);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        containerRef.current?.querySelector('input')?.focus();
      }
    };
    window.addEventListener('mousedown', onOutside);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('mousedown', onOutside);
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setTracks([]);
      setArtists([]);
      setAlbums([]);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const [trRes, arRes, alRes] = await Promise.all([
          api.getTracks({ search: trimmed, limit: 6 }),
          api.getArtists(trimmed, 0, 4),
          api.getAlbums({ search: trimmed, limit: 4 }),
        ]);
        if (!cancelled) {
          setTracks(trRes.items);
          setArtists(arRes.items);
          setAlbums(alRes.items);
        }
      } catch {
        if (!cancelled) {
          setTracks([]);
          setArtists([]);
          setAlbums([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 180);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  const hasResults = tracks.length > 0 || artists.length > 0 || albums.length > 0;

  return (
    <div ref={containerRef} className="relative w-full max-w-md">
      <div className="relative flex items-center">
        <Search className="w-4 h-4 text-slate-400 absolute left-3 pointer-events-none" />
        <input
          type="search"
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && query.trim()) {
              setOpen(false);
              onShowAllResults(query.trim());
            }
          }}
          placeholder="Rechercher un titre, artiste, album, genre, fichier…"
          aria-label="Recherche globale"
          className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-[#151922] pl-9 pr-8 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40 focus:border-teal-500/60"
        />
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery('');
              setTracks([]);
              setArtists([]);
              setAlbums([]);
            }}
            aria-label="Effacer la recherche"
            className="p-1 rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 absolute right-2"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {open && query.trim() && (
        <div className="absolute left-0 right-0 mt-1.5 z-40 rounded-xl border border-slate-200 dark:border-slate-700/90 bg-white dark:bg-[#151922] shadow-xl overflow-hidden max-h-[70vh] overflow-y-auto">
          {loading ? (
            <p className="px-4 py-4 text-xs text-slate-500 dark:text-slate-400">Recherche en cours…</p>
          ) : !hasResults ? (
            <p className="px-4 py-4 text-xs text-slate-500 dark:text-slate-400">
              Aucun résultat pour « {query.trim()} ».
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800/80">
              {tracks.length > 0 && (
                <div className="py-1.5">
                  <p className="px-4 py-1 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                    Morceaux
                  </p>
                  {tracks.map((tr) => (
                    <button
                      key={tr.id}
                      type="button"
                      onClick={() => {
                        onPlayTrack(tr, tracks);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-2 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Play className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                        <span className="min-w-0">
                          <span className="block text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                            {tr.title}
                          </span>
                          <span className="block text-xs text-slate-500 dark:text-slate-400 truncate">
                            {tr.artist || 'Artiste inconnu'}
                            {tr.album ? ` · ${tr.album}` : ''}
                          </span>
                        </span>
                      </span>
                      <span className="text-xs font-mono-tabular text-slate-400 shrink-0">
                        {formatDuration(tr.duration_seconds)}
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {artists.length > 0 && (
                <div className="py-1.5">
                  <p className="px-4 py-1 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                    Artistes
                  </p>
                  {artists.map((ar) => (
                    <button
                      key={ar.id}
                      type="button"
                      onClick={() => {
                        onSelectArtist(ar.id);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-2 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Mic2 className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        <span className="text-sm text-slate-900 dark:text-slate-100 truncate">{ar.name}</span>
                      </span>
                      <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums shrink-0">
                        {ar.track_count} {ar.track_count > 1 ? 'titres' : 'titre'}
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {albums.length > 0 && (
                <div className="py-1.5">
                  <p className="px-4 py-1 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                    Albums
                  </p>
                  {albums.map((al) => (
                    <button
                      key={al.id}
                      type="button"
                      onClick={() => {
                        onSelectAlbum(al.id);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-2 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Disc3 className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        <span className="text-sm text-slate-900 dark:text-slate-100 truncate">
                          {al.title}
                          {al.artist ? ` · ${al.artist}` : ''}
                        </span>
                      </span>
                      {al.year && (
                        <span className="text-xs font-mono-tabular text-slate-400 shrink-0">{al.year}</span>
                      )}
                    </button>
                  ))}
                </div>
              )}

              <button
                type="button"
                onClick={() => {
                  onShowAllResults(query.trim());
                  setOpen(false);
                }}
                className="w-full px-4 py-2 text-center text-xs font-medium text-teal-600 dark:text-teal-400 hover:bg-slate-50 dark:hover:bg-slate-800/60"
              >
                Voir tous les résultats pour « {query.trim()} »
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
