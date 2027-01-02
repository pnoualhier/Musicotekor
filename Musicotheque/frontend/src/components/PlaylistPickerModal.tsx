import { tr, trn } from '../i18n';
import { useState, type FormEvent } from 'react';
import { ListMusic, Plus } from 'lucide-react';
import { Dialog } from './Dialog';
import type { PlaylistSummary } from '../types/musicotheque';

interface PlaylistPickerModalProps {
  selection: { ids: number[]; label: string } | null;
  playlists: PlaylistSummary[];
  onClose: () => void;
  onSelect: (playlistId: number, trackIds: number[]) => Promise<void>;
  onCreateAndAdd: (name: string, trackIds: number[]) => Promise<void>;
}

export function PlaylistPickerModal({
  selection,
  playlists,
  onClose,
  onSelect,
  onCreateAndAdd,
}: PlaylistPickerModalProps) {
  const [newName, setNewName] = useState('');
  const [busy, setBusy] = useState(false);

  if (!selection) return null;

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = newName.trim();
    if (!cleaned || busy) return;
    setBusy(true);
    try {
      await onCreateAndAdd(cleaned, selection.ids);
      setNewName('');
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      title={tr('Ajouter à une playlist')}
      subtitle={selection.label}
      onClose={onClose}
    >
        <div className="max-h-64 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/80">
          {playlists.length === 0 ? (
            <p className="px-5 py-6 text-xs text-slate-500 dark:text-slate-400 text-center">{tr('Aucune playlist enregistrée. Créez-en une ci-dessous.')}</p>
          ) : (
            playlists.map((pl) => (
              <button
                key={pl.id}
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await onSelect(pl.id, selection.ids);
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
                  {trn(pl.track_count, '{n} titre', '{n} titres', { n: pl.track_count })}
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
            placeholder={tr('Nouvelle playlist…')}
            aria-label={tr('Nom de la nouvelle playlist')}
            className="flex-1 min-w-0 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/50"
          />
          <button
            type="submit"
            disabled={!newName.trim() || busy}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold transition-colors disabled:opacity-40 whitespace-nowrap shrink-0"
          >
            <Plus className="w-3.5 h-3.5" />{tr('Créer')}</button>
        </form>
    </Dialog>
  );
}
