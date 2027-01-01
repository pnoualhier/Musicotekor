import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';

const nav = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name }).click();
const player = (page: Page) => page.getByRole('contentinfo');
const status = async (page: Page) => (await page.request.get('/api/player/status')).json();
const filter = (page: Page) => page.getByRole('searchbox', { name: 'Filtrer la bibliothèque' });

let problems: string[] = [];
test.beforeEach(async ({ page }) => {
  problems = [];
  page.on('pageerror', (e) => problems.push(e.message));
  page.on('request', (r) => {
    // Nothing may leave the test backend: neither the Internet nor another running instance.
    if (!r.url().startsWith(test.info().project.use.baseURL!) && /^(http|ws)/.test(r.url())) problems.push(r.url());
  });
  page.on('response', (r) => {
    if (r.status() >= 500) problems.push(`${r.status()} ${r.url()}`);
  });
  await page.request.post('/api/player/stop');
  await page.request.post('/api/player/queue/clear');
  await page.goto('/');
});
test.afterEach(() => expect(problems).toEqual([]));

test('démarre, affiche la bibliothèque et cherche sans accents', async ({ page }) => {
  await expect(page.getByRole('heading', { name: 'Musicothèque' }).or(page.getByText('Musicothèque').first())).toBeVisible();
  await nav(page, 'Toute la musique');
  await expect(page.getByText('6 morceaux')).toBeVisible();
  await filter(page).fill('etoile zoe');
  await expect(page.getByText('1 morceau', { exact: true })).toBeVisible();
  await expect(page.getByRole('row', { name: /Étoile du matin/ })).toBeVisible();
  await filter(page).fill('introuvable');
  await expect(page.getByText('Aucun morceau trouvé')).toBeVisible();
});

test('recherche globale avec Ctrl + K', async ({ page }) => {
  await page.keyboard.press('Control+k');
  await page.keyboard.type('riviere');
  await expect(page.getByText('Rivière').first()).toBeVisible();
});

test('lit, met en pause, reprend, passe au suivant et s’arrête', async ({ page }) => {
  await nav(page, 'Toute la musique');
  await page.getByRole('row', { name: /Blue Road/ }).first().dblclick();
  await expect(player(page).getByRole('button', { name: 'Pause' })).toBeVisible();
  const first = (await status(page)).current_track.title;
  await expect(player(page).getByText(first, { exact: true })).toBeVisible();
  await player(page).getByRole('button', { name: 'Pause' }).click();
  await expect.poll(async () => (await status(page)).state).toBe('paused');
  await page.keyboard.press('Space');
  await expect.poll(async () => (await status(page)).state).toBe('playing');
  await player(page).getByRole('button', { name: 'Suivant' }).click();
  await expect.poll(async () => (await status(page)).current_track.title).not.toBe(first);
  await player(page).getByRole('button', { name: 'Arrêt' }).click();
  await expect.poll(async () => (await status(page)).state).toBe('stopped');
});

test('tout au clavier : liste, lecture, sélection, file', async ({ page }) => {
  await nav(page, 'Toute la musique');
  await page.locator('tr[data-index="0"]').focus();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect.poll(async () => (await status(page)).queue_index).toBe(1);
  await page.keyboard.press('Shift+ArrowDown');
  await page.keyboard.press('Shift+ArrowDown');
  await expect(page.getByText('3 morceaux sélectionnés')).toBeVisible();
  await page.keyboard.press('Shift+F10');
  await expect(page.getByRole('menuitem').first()).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect.poll(async () => (await status(page)).queue_length).toBe(9);
  await expect(page.locator('tr[data-index="3"]')).toBeFocused();
});

test('volume à la souris et au clavier', async ({ page }) => {
  const slider = player(page).getByRole('slider', { name: 'Volume' });
  await slider.fill('30');
  await expect.poll(async () => (await status(page)).volume).toBe(30);
  const box = (await slider.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(1360);
  await page.locator('body').click({ position: { x: 700, y: 400 } });
  await page.keyboard.press('ArrowUp');
  await expect.poll(async () => (await status(page)).volume).toBe(35);
});

test('crée, exporte et importe une playlist', async ({ page }) => {
  await nav(page, 'Toute la musique');
  await page.getByText('Ombres', { exact: true }).click();
  await page.keyboard.down('Control');
  await page.getByText('Rivière', { exact: true }).click();
  await page.keyboard.up('Control');
  await page.getByRole('toolbar').getByRole('button', { name: 'Ajouter à une playlist…' }).click();
  await page.getByLabel('Nom de la nouvelle playlist').fill('Essai');
  await page.getByRole('dialog').getByRole('button', { name: 'Créer' }).click();
  await expect(page.getByText('Playlist créée et morceaux ajoutés')).toBeVisible();

  await nav(page, 'Playlists');
  await page.getByRole('button', { name: /^Essai/ }).first().click();
  await expect(page.getByRole('grid').getByText('Rivière', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /Exporter/ }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('dialog').getByRole('link', { name: /Télécharger/ }).click();
  const content = await readFile(await (await download).path(), 'utf-8');
  expect(content).toContain('#EXTM3U');
  expect(content).toContain('Zoé');

  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /Importer/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.locator('input[type="file"]').setInputFiles({
    name: 'Revenue.m3u8', mimeType: 'audio/x-mpegurl', buffer: Buffer.from(`${content}/nulle/part.mp3\n; rm -rf /\n`),
  });
  await expect(dialog.getByText(/2 morceau\(x\) retrouvé\(s\) sur/)).toBeVisible();
  await dialog.getByLabel('Nom de la playlist').fill('Revenue');
  await dialog.getByRole('button', { name: 'Créer la playlist' }).click();
  await expect.poll(async () => {
    const { items } = await (await page.request.get('/api/playlists')).json();
    return items.find((p: { name: string }) => p.name === 'Revenue')?.track_count;
  }).toBe(2);
});

test('paroles synchronisées et ReplayGain', async ({ page }) => {
  await nav(page, 'Toute la musique');
  await page.getByRole('row', { name: /Étoile du matin/ }).dblclick();
  await player(page).getByRole('button', { name: 'Paroles' }).click();
  await expect(page.locator('[aria-current="true"]', { hasText: 'Deuxième ligne' })).toBeVisible();
  // The side panel narrows the table: its actions must stay within reach.
  const table = (await page.getByRole('grid').boundingBox())!;
  const panel = (await page.getByRole('complementary', { name: 'Paroles' }).boundingBox())!;
  expect(table.x + table.width).toBeLessThanOrEqual(panel.x);
  await page.getByRole('button', { name: 'Dernière ligne' }).click();
  await expect.poll(async () => (await status(page)).position_seconds).toBeGreaterThanOrEqual(30);
  await page.getByRole('button', { name: 'Actions : Étoile du matin' }).click();
  await page.getByRole('menuitem', { name: 'Détails du morceau…' }).click();
  await expect(page.getByRole('dialog').getByText(/6,50?\s*dB/).first()).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
});

test('les réglages audio sont enregistrés', async ({ page }) => {
  await nav(page, 'Paramètres');
  await page.getByRole('group', { name: /Normalisation/ }).getByRole('combobox').selectOption('track');
  await expect.poll(async () => (await (await page.request.get('/api/settings')).json()).settings.player.normalization).toBe('track');
  await page.reload();
  await nav(page, 'Paramètres');
  await expect(page.getByRole('group', { name: /Normalisation/ }).getByRole('combobox')).toHaveValue('track');
  await page.getByRole('button', { name: 'Reconstruire l’index de recherche' }).click();
  await expect(page.getByText('Index de recherche reconstruit')).toBeVisible();
});

test('navigation dans Culture et Discovery', async ({ page }) => {
  for (const [section, sub] of [['Culture', 'Sections Culture'], ['Discovery', 'Sections Discovery']]) {
    await nav(page, section);
    const tabs = page.getByRole('navigation', { name: sub }).getByRole('button');
    for (let i = 0; i < (await tabs.count()); i += 1) {
      await tabs.nth(i).click();
      await expect(page.locator('main')).not.toBeEmpty();
    }
  }
});

test('se reconnecte seule après une coupure et retrouve l’état réel', async ({ page }) => {
  const links: Array<{ close: () => Promise<void> }> = [];
  await page.routeWebSocket(/\/ws$/, (ws) => {
    ws.connectToServer();
    links.push(ws);
  });
  await page.goto('/');
  await nav(page, 'Toute la musique');
  await page.getByRole('row', { name: /Blue Road/ }).first().dblclick();
  await expect(player(page).getByRole('button', { name: 'Pause' })).toBeVisible();
  const before = (await status(page)).current_track.title;
  await expect(player(page).getByText(before, { exact: true })).toBeVisible();

  await links[0].close();
  await page.request.post('/api/player/next'); // unknown to the page: the link is down
  const after = (await status(page)).current_track.title;
  expect(after).not.toBe(before);
  await expect(player(page).getByText(after, { exact: true })).toBeVisible();
  expect(links.length).toBe(2);
});
