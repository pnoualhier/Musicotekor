import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { formatBucket, parseServerDate } from '../../utils/format';
import { ActivityChart, timeTicks } from '../ActivityChart';
import { PeriodPicker, periodProblem } from '../PeriodPicker';

describe('dates', () => {
  it('lit les dates du serveur en temps universel', () => {
    expect(parseServerDate('2026-07-01T22:30:00').toISOString()).toBe('2026-07-01T22:30:00.000Z');
    expect(parseServerDate('2026-07-01T22:30:00.123456+00:00').toISOString()).toBe('2026-07-01T22:30:00.123Z');
    expect(parseServerDate('2026-07-01T22:30:00Z').getTime()).toBe(Date.UTC(2026, 6, 1, 22, 30));
  });
  it('nomme les étapes du graphique sans changer de jour', () => {
    expect(formatBucket('2026-07-01', 'day')).toBe('1 juil.');
    expect(formatBucket('2026-07-01T05', 'hour')).toBe('5 h');
    expect(formatBucket('2026-07', 'month', true)).toBe('juillet 2026');
    expect(formatBucket('2026', 'year')).toBe('2026');
  });
});

describe('graphique du temps d’écoute', () => {
  it.each([[40, [0, 60]], [600, [0, 300, 600]], [7200, [0, 1800, 3600, 5400, 7200]], [360_000, [0, 120_000, 240_000, 360_000]]])(
    'gradue %d s avec des valeurs rondes', (max, expected) => {
      const ticks = timeTicks(max);
      expect(ticks[ticks.length - 1]).toBeGreaterThanOrEqual(max);
      expect(ticks.length).toBeLessThanOrEqual(5);
      if (max !== 360_000) expect(ticks).toEqual(expected);
    }
  );
  it('se lit au clavier et en tableau, jours vides compris', () => {
    render(<ActivityChart unit="day" items={[
      { bucket: '2026-07-01', listened_seconds: 120, plays: 3 }, { bucket: '2026-07-02', listened_seconds: 0, plays: 0 },
    ]} />);
    const chart = screen.getByRole('group', { name: /Graphique/ });
    fireEvent.keyDown(chart, { key: 'ArrowRight' });
    expect(chart).toHaveTextContent('2 min');
    fireEvent.keyDown(chart, { key: 'ArrowRight' });
    fireEvent.keyDown(chart, { key: 'ArrowRight' });
    expect(chart).toHaveTextContent('0 écoute');
    expect(screen.getAllByRole('row', { hidden: true })).toHaveLength(2);
  });
});

describe('choix de la période', () => {
  it('propose des dates et signale celles qui sont impossibles', async () => {
    const change = vi.fn();
    const { rerender } = render(<PeriodPicker value={{ period: 'month' }} onChange={change} />);
    await userEvent.click(screen.getByRole('button', { name: 'Dates…' }));
    expect(change.mock.calls[0][0]).toMatchObject({ period: 'custom', start: expect.stringMatching(/^\d{4}-\d\d-\d\d$/) });
    rerender(<PeriodPicker value={{ period: 'custom', start: '2026-02-02', end: '2026-02-01' }} onChange={change} />);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(periodProblem({ period: 'custom' })).not.toBeNull();
    expect(periodProblem({ period: 'custom', end: '2026-02-01' })).toBeNull();
  });
});
