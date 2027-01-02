import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../services/api';
import { makeTrack } from '../../test/factories';
import type { MissingTrack, PurgePreview } from '../../types/musicotheque';
import { MissingTracksView } from '../MissingTracksView';

const missing = (id: number, entries = 0): MissingTrack => ({
  ...makeTrack(id, { availability: 'missing', missing_since: '2026-12-01T10:00:00Z' }),
  playlist_entries: entries, history_entries: 0,
});
const preview = (patch: Partial<PurgePreview> = {}): PurgePreview => ({
  requested: 2, purgeable: 1, found_again: 0, kept_in_playlists: 1, refused: 0,
  consequences: { playlist_entries: 0, playlists: [], history_entries: 3, culture_links: 0, favorites: 0, personal: 2 }, ...patch,
});

describe('fichiers absents', () => {
  beforeEach(() => {
    vi.spyOn(api, 'getLocations').mockResolvedValue({ items: [] });
    vi.spyOn(api, 'getMissingTracks').mockResolvedValue({
      items: [missing(1), missing(2, 1)], total: 2, offset: 0, limit: 100, missing_total: 2, unreachable_total: 4,
    });
  });

  it("annonce les conséquences et ne purge qu'après confirmation", async () => {
    const previewSpy = vi.spyOn(api, 'previewMissingPurge').mockResolvedValue(preview());
    const purge = vi.spyOn(api, 'purgeMissing').mockResolvedValue({
      purged: 1, recovered: 0, kept_in_playlists: 1, refused: 0, backup: 'b.db', files_deleted: 0,
    });
    const notify = vi.fn();
    render(<MissingTracksView refreshToken={0} onNotify={notify} />);
    await screen.findByText('Titre 1 — Artiste');
    expect(screen.getByText(/disque déconnecté ou inaccessible/)).toBeInTheDocument();
    const button = screen.getByRole('button', { name: /Retirer de la bibliothèque/ });
    expect(button).toBeDisabled();

    await userEvent.click(screen.getByLabelText('Sélectionner toute la page'));
    expect(screen.getByRole('status')).toHaveTextContent('2 sélectionnés');
    await userEvent.click(button);
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('1 entrée sera retirée');
    expect(dialog).toHaveTextContent('Aucun fichier audio ne sera supprimé');
    expect(dialog).toHaveTextContent('3 écoutes de l’historique');
    expect(within(dialog).getByRole('button', { name: 'Annuler' })).toHaveFocus();
    expect(purge).not.toHaveBeenCalled();

    await userEvent.click(within(dialog).getByRole('checkbox'));
    await waitFor(() => expect(previewSpy).toHaveBeenLastCalledWith([1, 2], true));
    await userEvent.click(within(dialog).getByRole('checkbox'));
    await waitFor(() => expect(previewSpy).toHaveBeenLastCalledWith([1, 2], false));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Retirer 1 entrée' }));
    await waitFor(() => expect(purge).toHaveBeenCalledWith([1, 2], false));
    expect(notify).toHaveBeenCalledWith('success', expect.any(String), 'Aucun fichier audio n’a été supprimé.');
  });

  it('Échap annule sans rien purger et rend le focus', async () => {
    vi.spyOn(api, 'previewMissingPurge').mockResolvedValue(preview());
    const purge = vi.spyOn(api, 'purgeMissing');
    render(<MissingTracksView refreshToken={0} onNotify={vi.fn()} />);
    await userEvent.click(await screen.findByLabelText('Sélectionner Titre 1'));
    const button = screen.getByRole('button', { name: /Retirer de la bibliothèque/ });
    await userEvent.click(button);
    await screen.findByRole('dialog');
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(button).toHaveFocus();
    expect(purge).not.toHaveBeenCalled();
  });
});
