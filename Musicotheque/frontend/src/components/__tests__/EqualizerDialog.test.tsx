import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest';
import { api, ApiError } from '../../services/api';
import type { EqualizerState } from '../../types/musicotheque';
import { EqualizerDialog } from '../EqualizerDialog';

const flat = Array(10).fill(0) as number[];
const rock = [4, 3, 2, 0, -1, -0.5, 1, 2.5, 3.5, 3.5];
const state = (patch: Partial<EqualizerState> = {}): EqualizerState => ({
  enabled: true, bands: flat, profile: 'flat', limit_db: 12, supported: true, engine: 'VLC',
  frequencies_hz: [31.25, 62.5, 125, 250, 500, 1000, 2000, 4000, 8000, 16000],
  profiles: [
    { id: 'flat', name: 'Neutre', bands: flat, builtin: true },
    { id: 'rock', name: 'Rock', bands: rock, builtin: true },
  ],
  ...patch,
});

describe('égaliseur', () => {
  let update: MockInstance<typeof api.updateEqualizer>;
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, 'getEqualizer').mockResolvedValue(state());
    update = vi.spyOn(api, 'updateEqualizer').mockImplementation(async (patch) =>
      state({
        ...(patch.enabled === undefined ? {} : { enabled: patch.enabled }),
        ...(patch.bands ? { bands: patch.bands, profile: null } : {}),
        ...(patch.profile === 'rock' ? { bands: rock, profile: 'rock' } : {}),
      }));
  });

  it('applique un profil et montre ses réglages', async () => {
    render(<EqualizerDialog onClose={vi.fn()} />);
    await userEvent.selectOptions(await screen.findByLabelText('Profil'), 'Rock');
    expect(update).toHaveBeenCalledWith({ profile: 'rock' });
    await waitFor(() => expect(screen.getByLabelText('31 Hz')).toHaveValue('4'));
    expect(screen.getByLabelText('1 kHz')).toHaveAttribute('aria-orientation', 'vertical');
  });

  it('envoie une seule requête pour un curseur déplacé rapidement', async () => {
    render(<EqualizerDialog onClose={vi.fn()} />);
    const slider = await screen.findByLabelText('1 kHz');
    for (const value of ['1', '2', '3', '5']) fireEvent.change(slider, { target: { value } });
    await waitFor(() => expect(update).toHaveBeenCalled());
    expect(update).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledWith({ bands: [0, 0, 0, 0, 0, 5, 0, 0, 0, 0] });
    expect(await screen.findByText('Réglage libre')).toBeInTheDocument();
  });

  it('enregistre le dernier réglage même si la fenêtre se ferme aussitôt', async () => {
    const { unmount } = render(<EqualizerDialog onClose={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText('1 kHz'), { target: { value: '5' } });
    unmount();
    expect(update).toHaveBeenCalledWith({ bands: [0, 0, 0, 0, 0, 5, 0, 0, 0, 0] });
  });

  it('demande avant de remplacer un profil du même nom', async () => {
    const save = vi.spyOn(api, 'saveEqualizerProfile')
      .mockRejectedValueOnce(new ApiError(409, 'Un profil nommé « Salon » existe déjà.'))
      .mockResolvedValueOnce(state());
    render(<EqualizerDialog onClose={vi.fn()} />);
    await userEvent.type(await screen.findByLabelText('Nom du profil personnel'), 'Salon');
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer comme profil' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('existe déjà');
    await userEvent.click(screen.getByRole('button', { name: 'Remplacer ce profil' }));
    expect(save.mock.calls.map((c) => c[2])).toEqual([false, true]);
  });

  it('ne propose la suppression que pour un profil personnel', async () => {
    const mine = { id: 'user:A/B', name: 'A/B', bands: flat, builtin: false };
    vi.mocked(api.getEqualizer).mockResolvedValue(state({ profile: mine.id, profiles: [...state().profiles, mine] }));
    const remove = vi.spyOn(api, 'deleteEqualizerProfile').mockResolvedValue(state());
    render(<EqualizerDialog onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer ce profil' }));
    expect(remove).toHaveBeenCalledWith('A/B');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Supprimer ce profil' })).not.toBeInTheDocument());
  });

  it('montre aussitôt l’activation, et l’annule si le serveur la refuse', async () => {
    let refuse: (error: Error) => void = () => undefined;
    update.mockImplementationOnce(() => new Promise((_, reject) => { refuse = reject; }));
    render(<EqualizerDialog onClose={vi.fn()} />);
    const box = await screen.findByLabelText('Activer l’égaliseur');
    await userEvent.click(box);
    expect(box).not.toBeChecked();
    refuse(new Error('Serveur injoignable.'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Serveur injoignable.');
    expect(box).toBeChecked();
  });

  it('dit clairement quand le moteur ne le permet pas, sans réglage actif', async () => {
    vi.mocked(api.getEqualizer).mockResolvedValue(state({ supported: false, engine: 'Qt Multimedia' }));
    render(<EqualizerDialog onClose={vi.fn()} />);
    expect(await screen.findByText(/Qt Multimedia.*ne permet pas l’égaliseur/)).toBeInTheDocument();
    expect(screen.getByLabelText('1 kHz')).toBeDisabled();
    expect(screen.getByLabelText('Activer l’égaliseur')).toBeDisabled();
  });
});
