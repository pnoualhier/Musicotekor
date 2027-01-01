import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { usePlayerShortcuts, type PlayerShortcut } from '../shortcuts';

function Harness({ onShortcut, onClick, modal = false }: { onShortcut: (s: PlayerShortcut) => void; onClick?: () => void; modal?: boolean }) {
  usePlayerShortcuts(onShortcut);
  return (
    <div>
      <input aria-label="texte" />
      <textarea aria-label="zone" />
      <select aria-label="choix"><option>a</option><option>b</option></select>
      <input type="range" aria-label="curseur" />
      <div role="textbox" contentEditable aria-label="riche" suppressContentEditableWarning tabIndex={0} />
      <div role="menu"><button role="menuitem">entrée</button></div>
      <button onClick={onClick}>bouton</button>
      {modal && <div role="dialog" aria-modal="true"><button>dans la fenêtre</button></div>}
    </div>
  );
}

function WithoutMenu({ onShortcut, onClick, modal }: { onShortcut: (s: PlayerShortcut) => void; onClick?: () => void; modal?: boolean }) {
  usePlayerShortcuts(onShortcut);
  return (
    <div>
      <input aria-label="texte" />
      <textarea aria-label="zone" />
      <select aria-label="choix"><option>a</option><option>b</option></select>
      <input type="range" aria-label="curseur" />
      <button onClick={onClick}>bouton</button>
      {modal && <div role="dialog" aria-modal="true"><button>dans la fenêtre</button></div>}
    </div>
  );
}

describe('raccourcis du lecteur', () => {
  it('associe chaque touche à sa commande', async () => {
    const spy = vi.fn();
    render(<WithoutMenu onShortcut={spy} />);
    await userEvent.keyboard(' {ArrowRight}{ArrowLeft}{ArrowUp}{ArrowDown}mM');
    await userEvent.keyboard('{Control>}{ArrowRight}{ArrowLeft}{/Control}');
    expect(spy.mock.calls.map(([s]) => s)).toEqual([
      'play_pause', 'next', 'previous', 'volume_up', 'volume_down', 'mute', 'mute', 'seek_forward', 'seek_backward',
    ]);
  });

  it('ignore les autres combinaisons', async () => {
    const spy = vi.fn();
    render(<WithoutMenu onShortcut={spy} />);
    await userEvent.keyboard('{Alt>}{ArrowRight}{/Alt}{Shift>}{ArrowRight}{/Shift}{Meta>}m{/Meta}{Control>}m{/Control}a');
    expect(spy).not.toHaveBeenCalled();
  });

  it.each(['texte', 'zone', 'choix', 'curseur'])('laisse ses touches au champ « %s »', async (label) => {
    const spy = vi.fn();
    render(<WithoutMenu onShortcut={spy} />);
    screen.getByLabelText(label).focus();
    await userEvent.keyboard(' m{ArrowUp}{ArrowRight}{Control>}{ArrowRight}{/Control}');
    expect(spy).not.toHaveBeenCalled();
  });

  it('se tait quand un menu ou une fenêtre est ouvert', async () => {
    const spy = vi.fn();
    const { unmount } = render(<Harness onShortcut={spy} />);
    await userEvent.keyboard(' m{ArrowRight}');
    unmount();
    render(<WithoutMenu onShortcut={spy} modal />);
    await userEvent.keyboard(' m{ArrowRight}');
    expect(spy).not.toHaveBeenCalled();
  });

  it('Espace active un bouton atteint au clavier, mais met en pause après un simple clic de souris', async () => {
    const spy = vi.fn();
    const click = vi.fn();
    render(<WithoutMenu onShortcut={spy} onClick={click} />);
    const button = screen.getByText('bouton');
    button.focus();
    const visible = vi.spyOn(button, 'matches').mockImplementation(() => true); // :focus-visible
    await userEvent.keyboard(' ');
    expect(click).toHaveBeenCalledTimes(1);
    expect(spy).not.toHaveBeenCalled();
    visible.mockImplementation(() => false);
    await userEvent.keyboard(' ');
    expect(click).toHaveBeenCalledTimes(1);
    expect(spy).toHaveBeenCalledExactlyOnceWith('play_pause');
  });

  it('une touche maintenue ne répète que le volume', async () => {
    const spy = vi.fn();
    render(<WithoutMenu onShortcut={spy} />);
    await userEvent.keyboard('{ArrowUp>3/}{ArrowRight>3/}{ >3/}');
    expect(spy.mock.calls.map(([s]) => s)).toEqual(['volume_up', 'volume_up', 'volume_up', 'next', 'play_pause']);
  });
});
