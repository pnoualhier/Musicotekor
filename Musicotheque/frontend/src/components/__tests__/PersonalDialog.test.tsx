import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { discoveryApi } from '../../services/discoveryApi';
import { PersonalDialog } from '../PersonalDialog';
import { StarRating } from '../StarRating';

describe('étoiles', () => {
  it('se règlent à la souris et au clavier, et se retirent', async () => {
    const change = vi.fn();
    const { rerender, container } = render(<StarRating label="Note : A" value={null} onChange={change} />);
    const stars = screen.getByRole('slider', { name: 'Note : A' });
    expect(stars).toHaveAttribute('aria-valuetext', 'Pas de note');
    await userEvent.click(container.querySelector('[data-star="4"]')!);
    rerender(<StarRating label="Note : A" value={4} onChange={change} />);
    expect(stars).toHaveAttribute('aria-valuetext', '4 étoiles sur 5');
    await userEvent.click(container.querySelector('[data-star="4"]')!);
    stars.focus();
    await userEvent.keyboard('{ArrowRight}{ArrowLeft}2{0}4');
    expect(change.mock.calls.map((c) => c[0])).toEqual([4, null, 5, 3, 2, null]);
  });
});

describe('note, tags et annotation', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(discoveryApi, 'listPersonalTags').mockResolvedValue({ items: [{ name: 'nuit', track_count: 2 }], suggestions: ['voyage'] });
    vi.spyOn(discoveryApi, 'getTrackPrefs').mockResolvedValue({
      track_id: 1, rating: 3, mood_tags: ['été'], notes: 'Vu à Lyon', radio_excluded: false, exclude_from_stats: false,
    });
  });
  const one = [1];
  const two = [1, 2];

  it('modifie un morceau : note, tags sans doublon, annotation', async () => {
    const save = vi.spyOn(discoveryApi, 'updateTrackPrefs').mockResolvedValue({} as never);
    const onSaved = vi.fn();
    render(<PersonalDialog trackIds={one} title="A" onClose={vi.fn()} onSaved={onSaved} />);
    await waitFor(() => expect(screen.getByLabelText('Mon annotation', { exact: false })).toHaveValue('Vu à Lyon'));
    await userEvent.type(screen.getByLabelText('Nouveau tag'), 'ETE{Enter}');
    await userEvent.click(screen.getByRole('button', { name: 'voyage' }));
    await userEvent.type(screen.getByLabelText('Nouveau tag'), 'route'); // not confirmed: kept all the same
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(save).toHaveBeenCalledWith(1, { rating: 3, mood_tags: ['été', 'voyage', 'route'], notes: 'Vu à Lyon' });
    expect(onSaved).toHaveBeenCalled();
  });

  it('sur plusieurs morceaux, ne change que ce qui est demandé', async () => {
    const save = vi.spyOn(discoveryApi, 'updateManyTrackPrefs').mockResolvedValue({ changed: 2 });
    render(<PersonalDialog trackIds={two} title="2 morceaux" onClose={vi.fn()} onSaved={vi.fn()} />);
    expect(screen.queryByText('Mon annotation')).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'nuit' }));
    await userEvent.type(screen.getByLabelText('Nouveau tag'), 'soir{Enter}');
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(save).toHaveBeenCalledWith({ track_ids: [1, 2], add_tags: ['soir'], remove_tags: ['nuit'] });
  });

  it('garde la saisie si le serveur refuse', async () => {
    vi.spyOn(discoveryApi, 'updateTrackPrefs').mockRejectedValue(new Error('20 tags personnels au plus par morceau.'));
    render(<PersonalDialog trackIds={one} title="A" onClose={vi.fn()} onSaved={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Enregistrer' })).toBeEnabled());
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('20 tags');
    expect(screen.getByText('été')).toBeInTheDocument();
  });
});
