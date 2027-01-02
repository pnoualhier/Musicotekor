import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest';
import { discoveryApi } from '../../services/discoveryApi';
import type { SmartPlaylistDetail, SmartPlaylistSummary, SmartRuleSet } from '../../types/discovery';
import { buildRules, describeRules, draftRules, parseDuration } from '../../utils/smartRules';
import { SmartPlaylistEditor } from '../SmartPlaylistEditor';

const rules: SmartRuleSet = {
  match: 'all',
  conditions: [
    { field: 'duration', op: 'between', value: [90, 210] },
    { match: 'any', conditions: [{ field: 'favorite', op: 'present' }, { field: 'rating', op: 'gte', value: 4 }] },
  ],
};
const playlist: SmartPlaylistSummary = {
  id: 7, name: 'Courts', description: null, icon: null, is_preset: false, rules: {}, normalized_rules: rules, error: null,
  depends_on_listening: false, sort_by: 'title', sort_dir: 'asc', limit_count: 50, track_count: 1, total_matching: 1,
  created_at: '', updated_at: '',
};

describe('règles', () => {
  it('se relisent et se renvoient à l’identique', () => {
    expect(buildRules(rules.match, draftRules(rules))).toEqual(rules);
    expect(describeRules(rules)).toBe('Durée (min:s) est entre 1:30 et 3:30 et (Favori oui ou Ma note est au moins 4)');
  });
  it('comprend les durées en minutes ou en secondes', () => {
    expect(['3:30', '210', '0:05', 'abc', '3:75', ''].map(parseDuration)).toEqual([210, 210, 5, null, null, null]);
  });
});

describe('éditeur de playlist intelligente', () => {
  let preview: MockInstance<typeof discoveryApi.previewSmartPlaylist>;
  beforeEach(() => {
    vi.restoreAllMocks();
    preview = vi.spyOn(discoveryApi, 'previewSmartPlaylist')
      .mockResolvedValue({ total_matching: 340, track_count: 100, tracks: [], reading_files: null });
  });

  it('construit des règles, montre le résultat, puis crée', async () => {
    const create = vi.spyOn(discoveryApi, 'createSmartPlaylist').mockResolvedValue({ ...playlist, tracks: [] } as SmartPlaylistDetail);
    const onSaved = vi.fn();
    render(<SmartPlaylistEditor source={null} copy={false} onClose={vi.fn()} onSaved={onSaved} />);
    expect(screen.getByRole('status')).toHaveTextContent('Complétez les règles');
    expect(screen.getByRole('button', { name: 'Créer' })).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Nom'), 'Années 80');
    await userEvent.selectOptions(screen.getByLabelText('Critère de la règle 1'), 'Année');
    await userEvent.selectOptions(screen.getByLabelText('Comparaison de la règle 1'), 'est entre');
    fireEvent.change(screen.getByLabelText('Valeur de la règle 1'), { target: { value: '1980' } });
    fireEvent.change(screen.getByLabelText('Seconde valeur de la règle 1'), { target: { value: '1989' } });
    await userEvent.selectOptions(screen.getByLabelText('Combinaison des règles'), 'any');
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter un groupe' }));
    const group = screen.getByRole('group', { name: /Groupe 2/ });
    await userEvent.click(within(group).getByRole('button', { name: 'Retirer la règle 2.2' }));
    await userEvent.selectOptions(screen.getByLabelText('Critère de la règle 2.1'), 'Favori');
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('340 morceaux correspondent, 100 seront gardés.'));
    await userEvent.click(screen.getByRole('button', { name: 'Créer' }));
    expect(create).toHaveBeenCalledWith(expect.objectContaining({
      name: 'Années 80',
      rules: { match: 'any', conditions: [
        { field: 'year', op: 'between', value: [1980, 1989] },
        { match: 'all', conditions: [{ field: 'favorite', op: 'present' }] },
      ] },
    }));
    expect(onSaved).toHaveBeenCalledWith(expect.anything(), true);
  });

  it('montre le refus du serveur sans perdre la saisie', async () => {
    preview.mockRejectedValue(new Error('Valeur incorrecte pour une règle : un nombre est attendu.'));
    render(<SmartPlaylistEditor source={playlist} copy={false} onClose={vi.fn()} onSaved={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('un nombre est attendu');
    expect(screen.getByLabelText('Valeur de la règle 1')).toHaveValue('1:30');
  });

  it('copie une sélection fournie sans la modifier', async () => {
    const create = vi.spyOn(discoveryApi, 'createSmartPlaylist').mockResolvedValue({ ...playlist, tracks: [] } as SmartPlaylistDetail);
    const update = vi.spyOn(discoveryApi, 'updateSmartPlaylist');
    render(<SmartPlaylistEditor source={{ ...playlist, is_preset: true }} copy onClose={vi.fn()} onSaved={vi.fn()} />);
    expect(screen.getByLabelText('Nom')).toHaveValue('Courts (copie)');
    await userEvent.click(screen.getByRole('button', { name: 'Créer' }));
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ rules }));
    expect(update).not.toHaveBeenCalled();
  });
});
