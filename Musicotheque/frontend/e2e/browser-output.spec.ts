import { chromium, expect, test, type Page } from '@playwright/test';

/** The sound played by a real page: real files, real decoding (Playwright mutes the browser itself). */

// Recording a trace counts as a click in the page, and the browser would then never refuse to play.
test.use({ trace: 'off' });

type Sound = { time: number; paused: boolean; volume: number; muted: boolean; src: string };

const status = async (page: Page) => (await page.request.get('/api/player/status')).json();
const player = (page: Page) => page.getByRole('contentinfo');
const nav = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name }).click();
/** The Core element is the first one made by the application. */
const keepAudio = (page: Page) =>
  page.addInitScript(() => {
    const made: HTMLAudioElement[] = [];
    const Original = window.Audio;
    Object.assign(window, { sounds: made });
    window.Audio = function (src?: string) {
      const audio = new Original(src);
      made.push(audio);
      return audio;
    } as unknown as typeof Audio;
  });
const sound = (page: Page): Promise<Sound> =>
  page.evaluate(() => {
    const a = (window as unknown as { sounds: HTMLAudioElement[] }).sounds.at(-1)!;
    return { time: a.currentTime, paused: a.paused, volume: a.volume, muted: a.muted, src: a.getAttribute('src') ?? '' };
  });
const play = async (page: Page, title: string) => {
  await nav(page, 'Toute la musique');
  await page.getByRole('row', { name: new RegExp(title) }).first().dblclick();
  await expect.poll(async () => (await sound(page)).time).toBeGreaterThan(0.5);
};
const select = (page: Page, engine: string) => page.request.post('/api/player/engines/select', { data: { engine } });

let problems: string[] = [];
test.beforeEach(async ({ page }) => {
  problems = [];
  page.on('pageerror', (e) => problems.push(e.message));
  page.on('response', (r) => r.status() >= 500 && problems.push(`${r.status()} ${r.url()}`));
  await page.request.post('/api/player/stop');
  await page.request.post('/api/player/queue/clear');
  await keepAudio(page);
  await page.goto('/');
});
test.afterEach(async ({ page }) => {
  await page.request.post('/api/player/stop');
  await select(page, 'null');
  expect(problems).toEqual([]);
});

test('choisit le navigateur, lit, met en pause, avance, règle le volume et enchaîne', async ({ page }) => {
  await nav(page, 'Paramètres');
  await page.getByRole('button', { name: /^Navigateur/ }).click();
  await expect.poll(async () => (await status(page)).output?.client ?? null).not.toBeNull();
  const played = (await (await page.request.get('/api/discovery/history')).json()).items.length;

  await play(page, 'Blue Road');
  const first = (await status(page)).current_track;
  expect((await sound(page)).src).toContain(`/tracks/${first.id}/stream`);
  expect(Math.abs((await status(page)).position_seconds - (await sound(page)).time)).toBeLessThan(0.6);

  await player(page).getByRole('button', { name: 'Pause' }).click();
  await expect.poll(async () => (await sound(page)).paused).toBe(true);
  const held = (await sound(page)).time;
  await page.waitForTimeout(600);
  expect((await sound(page)).time).toBe(held);
  await page.keyboard.press('Space');
  await expect.poll(async () => (await sound(page)).time).toBeGreaterThan(held + 0.2);

  await page.request.post('/api/player/volume', { data: { volume: 35 } });
  await expect.poll(async () => (await sound(page)).volume).toBeCloseTo(0.35, 2);
  await page.request.post('/api/player/mute', { data: { muted: true } });
  await expect.poll(async () => (await sound(page)).muted).toBe(true);
  await page.request.post('/api/player/mute', { data: { muted: false } });

  await page.request.post('/api/player/seek', { data: { position_seconds: 38 } });
  await expect.poll(async () => (await sound(page)).time).toBeGreaterThanOrEqual(38);
  // The end of the file, decoded by the browser, moves the Core queue.
  await expect.poll(async () => (await status(page)).current_track.id, { timeout: 8000 }).not.toBe(first.id);
  const next = await status(page);
  expect([next.state, next.queue_index > 0]).toEqual(['playing', true]);
  await expect.poll(async () => (await sound(page)).src).toContain(`/tracks/${next.current_track.id}/stream`);
  await expect.poll(async () => (await sound(page)).time).toBeGreaterThan(0.3);
  const history = (await (await page.request.get('/api/discovery/history')).json()).items;
  expect(history.length).toBe(played + 1);
  expect([history[0].track_id, history[0].status]).toEqual([first.id, 'completed']);
  expect(history[0].listened_seconds).toBeLessThan(15); // what was heard, not the length of the track

  await player(page).getByRole('button', { name: 'Arrêt' }).click();
  await expect.poll(async () => (await sound(page)).src).toBe('');
});

test('une pause décidée par le navigateur met le lecteur en pause', async ({ page }) => {
  await select(page, 'browser');
  await play(page, 'Blue Road');
  await page.evaluate(() => (window as unknown as { sounds: HTMLAudioElement[] }).sounds.at(-1)!.pause());
  await expect(player(page).getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  expect((await status(page)).state).toBe('paused');
});

test('deux pages : une seule joue, l’autre commande, le son change de page et la fermeture met en pause', async ({ page, context }) => {
  await select(page, 'browser');
  await play(page, 'Blue Road');
  const other = await context.newPage();
  await keepAudio(other);
  await other.goto('/');
  await expect(player(other).getByText('Le son sort dans une autre page de Musicotekor.')).toBeVisible();
  expect((await sound(other)).src).toBe('');
  await player(other).getByRole('button', { name: 'Suivant' }).click();
  await expect.poll(async () => (await sound(page)).src).toContain(`/tracks/${(await status(page)).current_track.id}/stream`);

  await expect.poll(async () => (await sound(page)).time).toBeGreaterThan(1);
  await player(other).getByRole('button', { name: 'Écouter ici' }).click();
  await expect.poll(async () => (await sound(other)).time).toBeGreaterThan(1);
  await expect.poll(async () => (await sound(page)).src).toBe('');
  await expect(player(page).getByText('Le son sort dans une autre page de Musicotekor.')).toBeVisible();

  await other.close({ runBeforeUnload: true });
  await expect.poll(async () => (await status(page)).state).toBe('paused');
  await expect(player(page).getByText(/Aucune page ne joue le son/)).toBeVisible();
  const held = (await status(page)).position_seconds;
  await player(page).getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect.poll(async () => (await sound(page)).time).toBeGreaterThan(held);
  await expect(player(page).getByText(/Aucune page ne joue le son/)).toBeHidden();
});

test('le navigateur refuse de jouer sans clic : la lecture attend, puis reprend', async ({ page: first, baseURL }) => {
  await first.goto('about:blank'); // the sound must go to the page that nobody has clicked in
  const strict = await chromium.launch({ args: ['--autoplay-policy=document-user-activation-required'] });
  try {
    const page = await (await strict.newContext({ baseURL })).newPage();
    await keepAudio(page);
    await page.goto('/');
    await select(page, 'browser');
    await expect.poll(async () => (await status(page)).output?.client ?? null).not.toBeNull();
    const { items } = await (await page.request.get('/api/library/tracks')).json();
    await page.request.post('/api/player/play', { data: { track_id: items[0].id } }); // from elsewhere, e.g. MPRIS
    await expect(player(page).getByText(/Le navigateur attend un clic/)).toBeVisible();
    expect((await status(page)).state).toBe('paused');
    await player(page).getByRole('button', { name: 'Lecture', exact: true }).click();
    await expect.poll(async () => (await sound(page)).time).toBeGreaterThan(0.3);
  } finally {
    await strict.close();
  }
});

test('le blind test ne touche ni la file, ni l’historique, ni les compteurs du lecteur', async ({ page }) => {
  await select(page, 'browser');
  await play(page, 'Blue Road');
  await player(page).getByRole('button', { name: 'Pause' }).click();
  await expect.poll(async () => (await status(page)).state).toBe('paused');
  const picture = async () => {
    const s = await status(page);
    const tracks = (await (await page.request.get('/api/library/tracks')).json()).items;
    const queue = await (await page.request.get('/api/player/queue?include_tracks=false')).json();
    const history = (await (await page.request.get('/api/discovery/history')).json()).items.length;
    return [s.state, s.current_track.id, s.position_seconds, queue.items, queue.current_index, history, tracks.map((t: { play_count: number }) => t.play_count)];
  };
  const before = await picture();
  await nav(page, 'Discovery');
  await page.getByRole('button', { name: 'Jeux musicaux' }).first().click();
  await page.getByRole('button', { name: 'Nouvelle partie' }).click();
  await page.getByRole('button', { name: /^Écouter \(/ }).click();
  const clip = page.locator('audio');
  await expect.poll(() => clip.evaluate((a: HTMLAudioElement) => a.currentTime)).toBeGreaterThan(0.5);
  await page.getByRole('button', { name: 'Arrêter l’extrait' }).click();
  expect(await picture()).toEqual(before);
});
