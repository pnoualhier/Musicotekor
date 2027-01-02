import { tr } from '../i18n';
import { useState } from 'react';
import { AlertTriangle, Download, FolderOutput } from 'lucide-react';
import { ApiError, api, getPlaylistDownloadUrl } from '../services/api';
import type { PlaylistSummary } from '../types/musicotheque';
import { Dialog, fieldClass, primaryButtonClass, secondaryButtonClass } from './Dialog';

interface PlaylistExportDialogProps {
  playlist: PlaylistSummary;
  onClose: () => void;
  onExported: (path: string, exported: number, skipped: number) => void;
}

const LAST_DIR_KEY = 'musicotheque-export-dir';

export function PlaylistExportDialog({ playlist, onClose, onExported }: PlaylistExportDialogProps) {
  const [directory, setDirectory] = useState(() => window.localStorage.getItem(LAST_DIR_KEY) ?? '');
  const [format, setFormat] = useState<'m3u8' | 'm3u'>('m3u8');
  const [relative, setRelative] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsOverwrite, setNeedsOverwrite] = useState(false);

  const save = async (overwrite: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.exportPlaylist(playlist.id, {
        directory: directory.trim(),
        format,
        relative_paths: relative,
        overwrite,
      });
      window.localStorage.setItem(LAST_DIR_KEY, directory.trim());
      onExported(res.path, res.exported, res.skipped.length);
      onClose();
    } catch (err) {
      setNeedsOverwrite(err instanceof ApiError && err.status === 409);
      setError(err instanceof Error ? err.message : tr('Export impossible.'));
    } finally {
      setBusy(false);
    }
  };

  const change = <T,>(setter: (v: T) => void) => (v: T) => {
    setter(v);
    setNeedsOverwrite(false);
    setError(null);
  };

  return (
    <Dialog title={tr('Exporter la playlist')} subtitle={playlist.name} onClose={onClose} widthClass="max-w-lg">
      <form
        className="p-5 space-y-4 text-xs text-slate-700 dark:text-slate-300"
        onSubmit={(e) => {
          e.preventDefault();
          if (directory.trim()) save(false);
        }}
      >
        <label className="block space-y-1">
          <span className="font-medium">{tr('Format')}</span>
          <select value={format} onChange={(e) => change(setFormat)(e.target.value as 'm3u8' | 'm3u')} className={fieldClass}>
            <option value="m3u8">{tr('M3U8 (recommandé)')}</option>
            <option value="m3u">M3U</option>
          </select>
        </label>

        <label className="block space-y-1">
          <span className="font-medium">{tr('Dossier de destination')}</span>
          <input
            data-autofocus
            value={directory}
            onChange={(e) => change(setDirectory)(e.target.value)}
            placeholder={tr('/home/vous/Documents')}
            className={fieldClass}
          />
        </label>

        <label className="flex items-start gap-2">
          <input type="checkbox" checked={relative} onChange={(e) => change(setRelative)(e.target.checked)} className="accent-teal-600 mt-0.5" />
          <span>{tr('Chemins relatifs à ce dossier, pour déplacer la playlist avec la musique')}</span>
        </label>

        {error && (
          <p role="alert" className="flex items-start gap-2 rounded-lg border border-rose-300 dark:border-rose-900 bg-rose-50 dark:bg-rose-500/10 px-3 py-2 text-rose-800 dark:text-rose-200">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            {error}
          </p>
        )}

        <div className="flex flex-wrap justify-end gap-2 pt-1">
          <a href={getPlaylistDownloadUrl(playlist.id, format)} download className={secondaryButtonClass}>
            <Download className="w-3.5 h-3.5" />{tr('Télécharger…')}</a>
          {needsOverwrite ? (
            <button type="button" disabled={busy} onClick={() => save(true)} className={primaryButtonClass}>{tr('Remplacer le fichier existant')}</button>
          ) : (
            <button type="submit" disabled={busy || !directory.trim()} className={primaryButtonClass}>
              <FolderOutput className="w-3.5 h-3.5" />{tr('Enregistrer dans ce dossier')}</button>
          )}
        </div>
      </form>
    </Dialog>
  );
}
