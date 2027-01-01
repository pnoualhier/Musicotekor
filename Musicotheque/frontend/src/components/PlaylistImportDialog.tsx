import { useRef, useState } from 'react';
import { AlertTriangle, FileUp } from 'lucide-react';
import { api } from '../services/api';
import type { PlaylistImportReport } from '../types/musicotheque';
import { Dialog, fieldClass, primaryButtonClass, secondaryButtonClass } from './Dialog';

interface PlaylistImportDialogProps {
  onClose: () => void;
  onImported: (report: PlaylistImportReport) => void;
}

const MAX_BYTES = 5 * 1024 * 1024;

const REASONS: Record<string, string> = {
  not_found: 'absent de la bibliothèque',
  ambiguous: 'plusieurs morceaux possibles',
  remote: 'adresse réseau, non prise en charge',
  invalid: 'chemin illisible',
};

export async function fileToBase64(file: Blob): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

/** Choose a playlist file, read the matching report, then confirm. */
export function PlaylistImportDialog({ onClose, onImported }: PlaylistImportDialogProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<{ filename: string; content_base64: string } | null>(null);
  const [report, setReport] = useState<PlaylistImportReport | null>(null);
  const [name, setName] = useState('');
  const [baseDir, setBaseDir] = useState('');
  const [keepDuplicates, setKeepDuplicates] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (
    src: { filename: string; content_base64: string },
    dryRun: boolean,
    duplicates = keepDuplicates
  ) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.importPlaylist({
        ...src,
        base_dir: baseDir.trim() || null,
        name: dryRun ? null : name.trim() || null,
        keep_duplicates: duplicates,
        dry_run: dryRun,
      });
      if (dryRun) {
        setReport(res);
        setName((prev) => prev || res.name);
      } else {
        onImported(res);
        onClose();
      }
    } catch (err) {
      if (dryRun) setReport(null);
      setError(err instanceof Error ? err.message : 'Import impossible.');
    } finally {
      setBusy(false);
    }
  };

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setReport(null);
    setName('');
    setError(null);
    if (!/\.m3u8?$/i.test(file.name)) {
      setSource(null);
      setError('Choisissez un fichier .m3u ou .m3u8.');
      return;
    }
    if (file.size > MAX_BYTES) {
      setSource(null);
      setError('Playlist trop volumineuse (maximum 5 Mo).');
      return;
    }
    const next = { filename: file.name, content_base64: await fileToBase64(file) };
    setSource(next);
    await run(next, true);
  };

  return (
    <Dialog title="Importer une playlist" subtitle="Fichiers M3U et M3U8" onClose={onClose} widthClass="max-w-xl">
      <div className="p-5 space-y-4 text-xs text-slate-700 dark:text-slate-300">
        <div className="flex flex-wrap items-center gap-3">
          <input
            ref={inputRef}
            type="file"
            accept=".m3u,.m3u8,audio/x-mpegurl"
            aria-label="Fichier de playlist"
            className="sr-only"
            tabIndex={-1}
            onChange={(e) => {
              handleFile(e.target.files?.[0]);
              e.target.value = '';
            }}
          />
          <button type="button" data-autofocus onClick={() => inputRef.current?.click()} disabled={busy} className={secondaryButtonClass}>
            <FileUp className="w-3.5 h-3.5" />
            Choisir un fichier…
          </button>
          <span className="truncate">{source?.filename ?? 'Aucun fichier choisi'}</span>
        </div>

        {error && (
          <p role="alert" className="flex items-start gap-2 rounded-lg border border-rose-300 dark:border-rose-900 bg-rose-50 dark:bg-rose-500/10 px-3 py-2 text-rose-800 dark:text-rose-200">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            {error}
          </p>
        )}

        {source && (
          <details className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2">
            <summary className="cursor-pointer font-medium">Des morceaux ne sont pas retrouvés ?</summary>
            <label className="block mt-2 space-y-1">
              <span>Dossier où se trouvait la playlist (pour les chemins relatifs)</span>
              <input value={baseDir} onChange={(e) => setBaseDir(e.target.value)} placeholder="/home/vous/Musique" className={fieldClass} />
            </label>
            <button type="button" disabled={busy} onClick={() => run(source, true)} className={`${secondaryButtonClass} mt-2`}>
              Vérifier à nouveau
            </button>
          </details>
        )}

        {report && source && (
          <>
            <div role="status" className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161A23] px-3 py-2.5 space-y-1">
              <p className="font-semibold text-slate-900 dark:text-slate-100">
                {report.matched} morceau(x) retrouvé(s) sur {report.total_entries}
              </p>
              {report.unmatched_count > 0 && <p>{report.unmatched_count} non retrouvé(s), ignoré(s)</p>}
              {report.duplicates > 0 && (
                <p>
                  {report.duplicates} doublon(s) {report.duplicates_kept ? 'conservé(s)' : 'ignoré(s)'}
                </p>
              )}
              {report.unavailable > 0 && <p>{report.unavailable} dont le fichier est actuellement indisponible</p>}
              {report.warnings.map((w) => (
                <p key={w} className="text-amber-800 dark:text-amber-300">
                  {w}
                </p>
              ))}
            </div>

            {report.unmatched.length > 0 && (
              <ul aria-label="Morceaux non retrouvés" tabIndex={0} className="max-h-36 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800">
                {report.unmatched.map((u) => (
                  <li key={u.line} className="px-3 py-1.5">
                    <span className="block truncate" title={u.path}>
                      Ligne {u.line} : {u.label || u.path}
                    </span>
                    <span className="text-slate-500 dark:text-slate-400">{REASONS[u.reason] ?? u.reason}</span>
                  </li>
                ))}
              </ul>
            )}

            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={keepDuplicates}
                disabled={busy}
                onChange={(e) => {
                  setKeepDuplicates(e.target.checked);
                  run(source, true, e.target.checked);
                }}
                className="accent-teal-600"
              />
              Garder les doublons présents dans le fichier
            </label>

            <label className="block space-y-1">
              <span className="font-medium">Nom de la playlist</span>
              <input value={name} maxLength={256} onChange={(e) => setName(e.target.value)} className={fieldClass} />
            </label>
          </>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" onClick={onClose} className={secondaryButtonClass}>
            Annuler
          </button>
          <button
            type="button"
            disabled={busy || !source || !report || report.matched === 0}
            onClick={() => source && run(source, false)}
            className={primaryButtonClass}
          >
            {busy ? 'Vérification…' : 'Créer la playlist'}
          </button>
        </div>
      </div>
    </Dialog>
  );
}
