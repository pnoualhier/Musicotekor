import { useState, type FormEvent } from 'react';
import { ListMusic, Plus, X } from 'lucide-react';
import type { PlaylistSummary, Track } from '../types/musicotheque';

interface PlaylistPickerModalProps {
  track: Track | null;
  playlists: PlaylistSummary[];
  onClose: () => void;
  onSelect: (playlistId: number, trackId: number) => Promise<void>;
  onCreateAndAdd: (name: string, trackId: number) => Promise<void>;
}

export function PlaylistPickerModal({
  track,
  playlists,
  onClose,
  onSelect,
  onCreateAndAdd,
}: PlaylistPickerModalProps) {
  const [newName, setNewName] = useState('');
  const [busy, setBusy] = useState(false);

  if (!track) return null;

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = newName.trim();
    if (!cleaned || busy) return;
    setBusy(true);
    try {
      await onCreateAndAdd(cleaned, track.id);
      setNewName('');
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Ajouter à une playlist"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#151821] shadow-xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Ajouter à une playlist
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">
              {track.title}
              {track.artist ? ` · ${track.artist}` : ''}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="p-1.5 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="max-h-64 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/80">
          {playlists.length === 0 ? (
            <p className="px-5 py-6 text-xs text-slate-500 dark:text-slate-400 text-center">
              Aucune playlist enregistrée. Créez-en une ci-dessous.
            </p>
          ) : (
            playlists.map((pl) => (
              <button
                key={pl.id}
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await onSelect(pl.id, track.id);
                    onClose();
                  } finally {
                    setBusy(false);
                  }
                }}
                className="w-full flex items-center justify-between px-5 py-3 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors disabled:opacity-50"
              >
                <span className="flex items-center gap-3 min-w-0">
                  <ListMusic className="w-4 h-4 text-slate-400 shrink-0" />
                  <span className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                    {pl.name}
                  </span>
                </span>
                <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums shrink-0 ml-3">
                  {pl.track_count} {pl.track_count > 1 ? 'titres' : 'titre'}
                </span>
              </button>
            ))
          )}
        </div>

        <form onSubmit={handleCreate} className="flex items-center gap-2 px-5 py-3.5 border-t border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-[#11141C]">
          <input
            type="text"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Nouvelle playlist…"
            className="flex-1 min-w-0 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/50"
          />
          <button
            type="submit"
            disabled={!newName.trim() || busy}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold transition-colors disabled:opacity-40 whitespace-nowrap shrink-0"
          >
            <Plus className="w-3.5 h-3.5" />
            Créer
          </button>
        </form>
      </div>
    </div>
  );
}
