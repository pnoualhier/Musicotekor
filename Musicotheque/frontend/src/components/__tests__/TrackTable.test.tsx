import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../services/api';
import { makeTrack } from '../../test/factories';
import { TrackActionsContext, type TrackActions } from '../../utils/trackActions';
import { AllMusicView } from '../../views/AllMusicView';
import { remapSelection, TrackTable } from '../TrackTable';

const many = Array.from({ length: 50_000 }, (_, i) => makeTrack(i + 1));
const actions = { playIds: vi.fn(), addIdsToQueue: vi.fn(), pickPlaylistForIds: vi.fn(), editPersonal: vi.fn(), rate: vi.fn() } satisfies TrackActions;
const handlers = {
  onPlayTrack: vi.fn(), onToggleFavorite: vi.fn(), onAddToQueue: vi.fn(), onOpenPlaylistPicker: vi.fn(),
};

function table(props: Partial<Parameters<typeof TrackTable>[0]> = {}) {
  return (
    <TrackActionsContext.Provider value={actions}>
      <div style={{ overflowY: 'auto' }} data-testid="scroller">
        <TrackTable tracks={many.slice(0, 5)} currentTrackId={null} isPlaying={false} {...handlers} {...props} />
      </div>
    </TrackActionsContext.Provider>
  );
}
const rows = () => Array.from(document.querySelectorAll<HTMLElement>('tr[data-index]'));
const row = (index: number) => document.querySelector<HTMLElement>(`tr[data-index="${index}"]`)!;
const selected = () => rows().filter((r) => r.getAttribute('aria-selected') === 'true').map((r) => Number(r.dataset.index));

beforeEach(() => vi.clearAllMocks());

describe('tableau de 50 000 morceaux', () => {
  it('passe de vide à rempli, et inversement', () => {
    const { rerender } = render(table({ tracks: [] }));
    expect(rows()).toHaveLength(0);
    rerender(table());
    expect(rows()).toHaveLength(5);
    rerender(table({ tracks: [] }));
    expect(rows()).toHaveLength(0);
  });

  it('ne crée que les lignes visibles et garde la hauteur totale', () => {
    render(table({ tracks: many }));
    expect(rows().length).toBeLessThan(60);
    expect(screen.getByRole('grid')).toHaveAttribute('aria-rowcount', '50001');
    const filler = document.querySelector<HTMLElement>('tr[aria-hidden] td')!;
    expect(parseInt(filler.style.height, 10)).toBe((50_000 - rows().length) * 45);
  });

  it('affiche les lignes atteintes en défilant', async () => {
    render(table({ tracks: many }));
    const scroller = screen.getByTestId('scroller');
    const body = document.querySelector('tbody')!;
    vi.spyOn(body, 'getBoundingClientRect').mockReturnValue({ top: -45 * 30_000 } as DOMRect);
    fireEvent.scroll(scroller);
    await waitFor(() => expect(row(30_000)).toBeInTheDocument());
    expect(rows().length).toBeLessThan(60);
    expect(row(0)).not.toBeInTheDocument();
  });

  it('atteint la fin au clavier et sélectionne tout sans afficher toutes les lignes', async () => {
    const user = userEvent.setup();
    render(table({ tracks: many }));
    const body = document.querySelector('tbody')!;
    const scroller = screen.getByTestId('scroller');
    vi.spyOn(body, 'getBoundingClientRect').mockImplementation(() => ({ top: -scroller.scrollTop }) as DOMRect);
    act(() => row(0).focus());
    await user.keyboard('{End}');
    expect(row(49_999)).toHaveFocus();
    await user.keyboard('{Control>}a{/Control}');
    await user.click(screen.getByRole('button', { name: 'Ajouter à la file' }));
    expect(actions.addIdsToQueue.mock.calls[0][0]).toHaveLength(50_000);
  });
});

describe('sélection et clavier', () => {
  it('Ctrl et Maj sélectionnent plusieurs lignes, dans l’ordre de la liste', async () => {
    const user = userEvent.setup();
    render(table());
    await user.click(screen.getByText('Titre 4'));
    expect(screen.queryByRole('toolbar')).toBeNull();
    await user.keyboard('{Control>}');
    await user.click(screen.getByText('Titre 2'));
    await user.keyboard('{/Control}');
    expect(selected()).toEqual([1, 3]);
    await user.click(screen.getByRole('button', { name: 'Lire' }));
    expect(actions.playIds).toHaveBeenCalledWith([2, 4], 'inOrder');
    await user.keyboard('{Shift>}');
    await user.click(screen.getByText('Titre 5'));
    await user.keyboard('{/Shift}');
    expect(selected()).toEqual([1, 2, 3, 4]);
    await user.click(screen.getByRole('button', { name: 'Désélectionner' }));
    expect(selected()).toEqual([]);
  });

  it('flèches, Entrée, Maj + flèche et Échap', async () => {
    const user = userEvent.setup();
    render(table());
    act(() => row(0).focus());
    await user.keyboard('{ArrowDown}{ArrowDown}');
    expect(row(2)).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(handlers.onPlayTrack).toHaveBeenCalledWith(expect.objectContaining({ id: 3 }), expect.any(Array));
    await user.keyboard('{Shift>}{ArrowDown}{/Shift}');
    expect(selected()).toEqual([2, 3]);
    await user.keyboard('{Escape}');
    expect(selected()).toEqual([]);
  });

  it('un seul arrêt de tabulation par ligne active', () => {
    render(table());
    expect(rows().map((r) => r.tabIndex)).toEqual([0, -1, -1, -1, -1]);
    expect(within(row(1)).getAllByRole('button').every((b) => b.tabIndex === -1)).toBe(true);
  });

  it('suit les morceaux choisis quand la liste change', () => {
    expect(remapSelection([1, 2, 3], [3, 9, 1, 2], new Set([0, 2]))).toEqual(new Set([0, 2]));
    expect(remapSelection([7, 7, 8], [8, 7, 7], new Set([0]))).toEqual(new Set([1]));
    expect(remapSelection([1, 2], [2], new Set([0]))).toEqual(new Set());
  });
});

describe('menu contextuel', () => {
  it('se parcourt au clavier et rend le focus', async () => {
    const user = userEvent.setup();
    render(table());
    await user.click(screen.getByRole('button', { name: 'Actions : Titre 2' }));
    const items = within(screen.getByRole('menu')).getAllByRole('menuitem');
    expect(items[0]).toHaveFocus();
    await user.keyboard('{ArrowUp}');
    expect(items[items.length - 1]).toHaveFocus();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).toBeNull();
    expect(row(1)).toHaveFocus();
  });

  it('agit sur la sélection seulement si la ligne en fait partie', async () => {
    const user = userEvent.setup();
    render(table());
    act(() => row(0).focus());
    await user.keyboard('{Shift>}{ArrowDown}{/Shift}');
    fireEvent.contextMenu(row(1), { clientX: 10, clientY: 10 });
    await user.click(screen.getByRole('menuitem', { name: 'Ajouter à une playlist…' }));
    expect(actions.pickPlaylistForIds).toHaveBeenCalledWith([1, 2]);
    fireEvent.contextMenu(row(4), { clientX: 10, clientY: 10 });
    await user.click(screen.getByRole('menuitem', { name: 'Ajouter à la file' }));
    expect(handlers.onAddToQueue).toHaveBeenCalledWith(expect.objectContaining({ id: 5 }));
    expect(selected()).toEqual([]);
  });
});

describe('Toute la musique', () => {
  const view = (refreshToken = 0) => (
    <TrackActionsContext.Provider value={actions}>
      <AllMusicView stats={null} refreshToken={refreshToken} currentTrackId={null} isPlaying={false} {...handlers} onError={vi.fn()} />
    </TrackActionsContext.Provider>
  );

  it('charge les identifiants puis seulement les lignes utiles, et lit la liste entière', async () => {
    const user = userEvent.setup();
    const ids = vi.spyOn(api, 'getTrackIds').mockResolvedValue({ ids: many.map((t) => t.id) });
    const pages = vi.spyOn(api, 'getTracks').mockImplementation(async (q = {}) => ({
      items: many.slice(q.offset, (q.offset ?? 0) + (q.limit ?? 0)), total: many.length, offset: q.offset ?? 0, limit: q.limit ?? 0,
    }));
    const { rerender } = render(view());
    expect(await screen.findByText('Titre 1')).toBeInTheDocument();
    expect(screen.getByText('50000 morceaux')).toBeInTheDocument();
    expect(pages).toHaveBeenCalledTimes(1);
    await user.dblClick(screen.getByText('Titre 3'));
    expect(actions.playIds.mock.calls[0][0]).toHaveLength(50_000);
    expect(actions.playIds.mock.calls[0][1]).toBe(2);

    // A refresh of the library keeps the rows on screen while it loads.
    rerender(view(1));
    expect(screen.getByText('Titre 1')).toBeInTheDocument();
    await waitFor(() => expect(ids).toHaveBeenCalledTimes(2));

    await user.type(screen.getByRole('searchbox', { name: 'Filtrer la bibliothèque' }), 'soleil');
    await waitFor(() => expect(ids).toHaveBeenLastCalledWith(expect.objectContaining({ search: 'soleil', sort_by: 'relevance' })));
    expect(ids.mock.calls.length).toBeLessThanOrEqual(4);
  });
});
