import { useEffect, useRef, useState } from 'react';
import { BookOpen, Disc3, Mic2, Music2, Play, Search, X } from 'lucide-react';
import { api } from '../services/api';
import { cultureApi } from '../services/cultureApi';
import type { CultureSearchResponse } from '../types/culture';
import type { Album, Artist, Track } from '../types/musicotheque';
import { formatDuration } from '../utils/format';

interface GlobalSearchBarProps {
  onPlayTrack: (track: Track, context: Track[]) => void;
  onSelectArtist: (artistId: number) => void;
  onSelectAlbum: (albumId: number) => void;
  onSelectCultureArtist: (artistId: number) => void;
  onSelectCultureAlbum: (albumId: number) => void;
  onSelectCultureSong: (songId: number) => void;
  onSelectCultureArticle: (articleId: number) => void;
  onShowAllResults: (query: string) => void;
}

export function GlobalSearchBar({
  onPlayTrack,
  onSelectArtist,
  onSelectAlbum,
  onSelectCultureArtist,
  onSelectCultureAlbum,
  onSelectCultureSong,
  onSelectCultureArticle,
  onShowAllResults,
}: GlobalSearchBarProps) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [artists, setArtists] = useState<Artist[]>([]);
  const [albums, setAlbums] = useState<Album[]>([]);
  const [culture, setCulture] = useState<CultureSearchResponse | null>(null);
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
      setCulture(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const [trRes, arRes, alRes, cuRes] = await Promise.all([
          api.getTracks({ search: trimmed, sort_by: 'relevance', limit: 5 }),
          api.getArtists(trimmed, 0, 3),
          api.getAlbums({ search: trimmed, limit: 3 }),
          cultureApi.search(trimmed, 4).catch(() => null),
        ]);
        if (!cancelled) {
          setTracks(trRes.items);
          setArtists(arRes.items);
          setAlbums(alRes.items);
          setCulture(cuRes);
        }
      } catch {
        if (!cancelled) {
          setTracks([]);
          setArtists([]);
          setAlbums([]);
          setCulture(null);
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

  const hasCultureResults = Boolean(
    culture &&
      (culture.artists.length > 0 ||
        culture.albums.length > 0 ||
        culture.songs.length > 0 ||
        culture.articles.length > 0)
  );
  const hasResults = tracks.length > 0 || artists.length > 0 || albums.length > 0 || hasCultureResults;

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
          placeholder="Rechercher dans la bibliothèque et Culture…"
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
              setCulture(null);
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
                    Bibliothèque locale · Morceaux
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
                    Bibliothèque locale · Artistes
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
                    Bibliothèque locale · Albums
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

              {hasCultureResults && culture && (
                <div className="py-1.5 bg-slate-50/60 dark:bg-slate-900/40">
                  <p className="px-4 py-1 text-[11px] font-semibold text-teal-700 dark:text-teal-400">
                    Catalogue culturel · Chansonor
                  </p>
                  {culture.songs.map((sg) => (
                    <button
                      key={`cs-${sg.id}`}
                      type="button"
                      onClick={() => {
                        onSelectCultureSong(sg.id);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-1.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Music2 className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                        <span className="min-w-0">
                          <span className="block text-sm text-slate-900 dark:text-slate-100 truncate">
                            {sg.title}
                          </span>
                          <span className="block text-xs text-slate-500 dark:text-slate-400 truncate">
                            {[sg.artist_name, sg.year].filter(Boolean).join(' · ')}
                          </span>
                        </span>
                      </span>
                      <span
                        className={`text-[11px] shrink-0 ${
                          sg.has_local
                            ? 'text-emerald-700 dark:text-emerald-400 font-medium'
                            : 'text-slate-400'
                        }`}
                      >
                        {sg.has_local ? 'En local' : 'Catalogue'}
                      </span>
                    </button>
                  ))}
                  {culture.artists.map((ar) => (
                    <button
                      key={`ca-${ar.id}`}
                      type="button"
                      onClick={() => {
                        onSelectCultureArtist(ar.id);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-1.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Mic2 className="w-3.5 h-3.5 text-teal-600/80 dark:text-teal-400/80 shrink-0" />
                        <span className="text-sm text-slate-900 dark:text-slate-100 truncate">{ar.name}</span>
                      </span>
                      <span className="text-[11px] text-slate-400 shrink-0">Fiche artiste</span>
                    </button>
                  ))}
                  {culture.albums.map((al) => (
                    <button
                      key={`cal-${al.id}`}
                      type="button"
                      onClick={() => {
                        onSelectCultureAlbum(al.id);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-1.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Disc3 className="w-3.5 h-3.5 text-teal-600/80 dark:text-teal-400/80 shrink-0" />
                        <span className="text-sm text-slate-900 dark:text-slate-100 truncate">
                          {al.title}
                          {al.artist_name ? ` · ${al.artist_name}` : ''}
                        </span>
                      </span>
                      <span className="text-[11px] text-slate-400 shrink-0">Album culturel</span>
                    </button>
                  ))}
                  {culture.articles.map((art) => (
                    <button
                      key={`cart-${art.id}`}
                      type="button"
                      onClick={() => {
                        onSelectCultureArticle(art.id);
                        setOpen(false);
                      }}
                      className="w-full flex items-center justify-between gap-3 px-4 py-1.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <BookOpen className="w-3.5 h-3.5 text-teal-600/80 dark:text-teal-400/80 shrink-0" />
                        <span className="text-sm text-slate-900 dark:text-slate-100 truncate">{art.title}</span>
                      </span>
                      <span className="text-[11px] text-slate-400 shrink-0">Article</span>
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
                Voir tous les résultats locaux pour « {query.trim()} »
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
