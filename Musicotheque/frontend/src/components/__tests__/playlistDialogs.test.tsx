import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ApiError, api } from '../../services/api';
import type { PlaylistImportReport } from '../../types/musicotheque';
import { PlaylistExportDialog } from '../PlaylistExportDialog';
import { PlaylistImportDialog } from '../PlaylistImportDialog';

const report = (patch: Partial<PlaylistImportReport> = {}): PlaylistImportReport => ({
  dry_run: true, playlist: null, name: 'Été', encoding: 'utf-8', total_entries: 3, matched: 2, duplicates: 0,
  duplicates_kept: false, unavailable: 0, unmatched_count: 1, unmatched_by_reason: { not_found: 1 },
  unmatched: [{ line: 4, path: 'x/perdu.mp3', label: 'Daho - Perdu', reason: 'not_found' }], matched_by: {},
  warnings: [], ...patch,
});
const file = (name: string, text = 'é.mp3') => new File([text], name);

describe('import de playlist', () => {
  it("montre le rapport avant de créer quoi que ce soit, puis crée avec le nom choisi", async () => {
    const importPlaylist = vi.spyOn(api, 'importPlaylist').mockResolvedValue(report());
    const onImported = vi.fn();
    const onClose = vi.fn();
    render(<PlaylistImportDialog onClose={onClose} onImported={onImported} />);
    await userEvent.upload(screen.getByLabelText('Fichier de playlist'), file('liste.m3u8'));
    expect(await screen.findByText('2 morceau(x) retrouvé(s) sur 3')).toBeInTheDocument();
    expect(screen.getByText('Ligne 4 : Daho - Perdu')).toBeInTheDocument();
    expect(importPlaylist).toHaveBeenCalledTimes(1);
    expect(importPlaylist.mock.calls[0][0]).toMatchObject({ dry_run: true, content_base64: 'w6kubXAz' });

    const name = screen.getByLabelText('Nom de la playlist');
    await userEvent.clear(name);
    await userEvent.type(name, 'Vacances');
    await userEvent.click(screen.getByRole('button', { name: 'Créer la playlist' }));
    await waitFor(() => expect(onImported).toHaveBeenCalled());
    expect(importPlaylist.mock.calls[1][0]).toMatchObject({ dry_run: false, name: 'Vacances' });
    expect(onClose).toHaveBeenCalled();
  });

  it('refuse un mauvais fichier et affiche les erreurs du serveur', async () => {
    const importPlaylist = vi.spyOn(api, 'importPlaylist').mockRejectedValue(new ApiError(400, 'Ce fichier est binaire.'));
    render(<PlaylistImportDialog onClose={vi.fn()} onImported={vi.fn()} />);
    const input = screen.getByLabelText('Fichier de playlist');
    await userEvent.upload(input, file('virus.sh'), { applyAccept: false });
    expect(await screen.findByRole('alert')).toHaveTextContent('.m3u ou .m3u8');
    expect(importPlaylist).not.toHaveBeenCalled();
    await userEvent.upload(input, file('a.m3u'));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Ce fichier est binaire.'));
    expect(screen.getByRole('button', { name: 'Créer la playlist' })).toBeDisabled();
  });
});

describe('export de playlist', () => {
  const playlist = { id: 7, name: 'Route', description: null, track_count: 2 };

  it("ne remplace un fichier existant qu'après confirmation", async () => {
    const exportPlaylist = vi
      .spyOn(api, 'exportPlaylist')
      .mockRejectedValueOnce(new ApiError(409, '« Route.m3u8 » existe déjà dans ce dossier.'))
      .mockResolvedValueOnce({ filename: 'Route.m3u8', path: '/x/Route.m3u8', exported: 2, unavailable: 0, skipped: [] });
    const onExported = vi.fn();
    render(<PlaylistExportDialog playlist={playlist} onClose={vi.fn()} onExported={onExported} />);
    await userEvent.type(screen.getByLabelText('Dossier de destination'), '/x');
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer dans ce dossier' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('existe déjà');
    await userEvent.click(screen.getByRole('button', { name: 'Remplacer le fichier existant' }));
    await waitFor(() => expect(onExported).toHaveBeenCalledWith('/x/Route.m3u8', 2, 0));
    expect(exportPlaylist.mock.calls.map(([, p]) => p.overwrite)).toEqual([false, true]);
  });

  it('propose aussi le téléchargement dans le format choisi', async () => {
    render(<PlaylistExportDialog playlist={playlist} onClose={vi.fn()} onExported={vi.fn()} />);
    await userEvent.selectOptions(screen.getByLabelText('Format'), 'm3u');
    expect(screen.getByRole('link', { name: 'Télécharger…' })).toHaveAttribute(
      'href', expect.stringContaining('/api/playlists/7/export?format=m3u')
    );
  });
});
