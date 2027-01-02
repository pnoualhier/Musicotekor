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
  await filter(page).fill(''); // from an empty list to a full one
  await expect(page.getByRole('row', { name: /Étoile du matin/ })).toBeVisible();
  await nav(page, 'Genres');
  await expect(page.getByRole('row', { name: /Blue Road|Ombres/ }).first()).toBeVisible();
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

test('égaliseur : profil, réglage au clavier, profil personnel conservé', async ({ page }) => {
  const equalizer = async () => (await page.request.get('/api/player/equalizer')).json();
  await player(page).getByRole('button', { name: 'Égaliseur' }).click();
  const dialog = page.getByRole('dialog', { name: 'Égaliseur' });
  await dialog.getByLabel('Activer l’égaliseur').check();
  await dialog.getByLabel('Profil', { exact: true }).selectOption('Rock');
  await expect(dialog.getByRole('slider', { name: '31 Hz' })).toHaveValue('4');
  await expect(player(page).getByRole('button', { name: 'Égaliseur (actif)', includeHidden: true })).toBeVisible();
  await dialog.getByRole('slider', { name: '31 Hz' }).focus();
  await page.keyboard.press('ArrowUp');
  await expect.poll(async () => (await equalizer()).bands[0]).toBe(4.5);
  await dialog.getByLabel('Nom du profil personnel').fill('Mon salon');
  await dialog.getByRole('button', { name: 'Enregistrer comme profil' }).click();
  await expect.poll(async () => (await equalizer()).profile).toBe('user:Mon salon');
  await page.reload();
  await player(page).getByRole('button', { name: /Égaliseur/ }).click();
  await expect(dialog.getByRole('slider', { name: '31 Hz' })).toHaveValue('4.5');
  await dialog.getByRole('button', { name: 'Supprimer ce profil' }).click();
  await dialog.getByRole('button', { name: 'Réinitialiser' }).click();
  await dialog.getByLabel('Activer l’égaliseur').uncheck();
  await expect.poll(async () => (await equalizer()).enabled).toBe(false);
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(player(page).getByRole('button', { name: 'Égaliseur' })).toBeFocused();
});

test('playlist intelligente : créer, modifier, retrouver après rechargement, supprimer', async ({ page }) => {
  const open = async () => {
    await nav(page, 'Discovery');
    await page.getByRole('button', { name: 'Playlists intelligentes' }).first().click();
  };
  await open();
  await page.getByRole('button', { name: 'Nouvelle playlist' }).click();
  let dialog = page.getByRole('dialog');
  await dialog.getByLabel('Nom', { exact: true }).fill('Blues ou Zoé');
  await dialog.getByLabel('Valeur de la règle 1').fill('zoe');
  await expect(dialog.getByRole('status')).toHaveText('3 morceaux correspondent.');
  await dialog.getByLabel('Combinaison des règles').selectOption('any');
  await dialog.getByRole('button', { name: 'Ajouter une règle' }).click();
  await dialog.getByLabel('Critère de la règle 2').selectOption('title');
  await dialog.getByLabel('Valeur de la règle 2').fill('star');
  await expect(dialog.getByRole('status')).toHaveText('4 morceaux correspondent.');
  await dialog.getByRole('button', { name: 'Créer' }).click();
  await expect(page.getByRole('heading', { name: 'Blues ou Zoé' })).toBeVisible();
  await expect(page.getByText('Artiste contient zoe ou Titre contient star')).toBeVisible();

  await page.getByRole('button', { name: 'Modifier', exact: true }).click();
  dialog = page.getByRole('dialog');
  await dialog.getByLabel('Critère de la règle 2').selectOption('lyrics');
  await dialog.getByLabel('Combinaison des règles').selectOption('all');
  await dialog.getByRole('button', { name: 'Enregistrer' }).click();
  // Lyrics are read from the files in the background, then the list fills by itself.
  await expect(page.getByRole('button', { name: 'Lire Étoile du matin' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Lire Rivière' })).toBeHidden();

  await page.reload();
  await open();
  await page.getByRole('button', { name: /^Blues ou Zoé/ }).click();
  await page.getByRole('button', { name: 'Lire', exact: true }).click();
  await expect.poll(async () => (await status(page)).current_track?.title).toBe('Étoile du matin');
  await page.getByRole('button', { name: 'Supprimer', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Supprimer' }).click();
  await expect(page.getByRole('button', { name: /^Blues ou Zoé/ })).toBeHidden();
});

test('note, tags et annotation : un morceau, plusieurs, tri, filtres, rechargement', async ({ page }) => {
  await nav(page, 'Toute la musique');
  const stars = (title: string) => page.getByRole('slider', { name: `Note : ${title}` });
  await stars('Ombres').locator('[data-star="4"]').click();
  await expect(stars('Ombres')).toHaveAttribute('aria-valuetext', '4 étoiles sur 5');
  await page.getByRole('button', { name: 'Actions : Rivière' }).click();
  await page.getByRole('menuitem', { name: 'Note, tags et annotation…' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('slider', { name: 'Ma note' }).focus();
  await page.keyboard.press('5');
  await dialog.getByRole('button', { name: 'voyage' }).click();
  await dialog.getByLabel('Mon annotation').fill('Entendue à Brest');
  await dialog.getByRole('button', { name: 'Enregistrer' }).click();
  await expect(dialog).toBeHidden();
  await page.reload();
  await nav(page, 'Toute la musique');
  await page.getByRole('button', { name: 'Note', exact: true }).click();
  await expect(page.locator('tr[data-index="0"]')).toContainText('Rivière');
  await expect(page.locator('tr[data-index="1"]')).toContainText('Ombres');
  await page.getByRole('button', { name: 'Plus de filtres' }).click();
  await page.getByLabel('Mes tags').selectOption('voyage');
  await expect(page.getByText('1 morceau', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Réinitialiser' }).click();
  await expect(page.getByText('6 morceaux')).toBeVisible();
  await page.locator('tr[data-index="0"]').focus();
  await page.keyboard.press('Control+a');
  await page.getByRole('toolbar').getByRole('button', { name: 'Note et tags…' }).click();
  await dialog.getByRole('button', { name: 'Retirer la note' }).click();
  await dialog.getByRole('checkbox', { name: 'voyage' }).check();
  await dialog.getByRole('button', { name: 'Enregistrer' }).click();
  await expect(stars('Rivière')).toHaveAttribute('aria-valuetext', 'Pas de note');
  const tags = await (await page.request.get('/api/discovery/tags')).json();
  expect(tags.items).toEqual([]);
});

test('statistiques et historique : périodes, chiffres, recherche, tri, export', async ({ page }) => {
  const tracks = (await (await page.request.get('/api/library/tracks')).json()).items as Array<{ id: number; title: string }>;
  const id = (title: string) => tracks.find((t) => t.title === title)!.id;
  for (const [title, seconds] of [['Ombres', 35], ['Ombres', 38], ['Rivière', 32], ['Star Motel', 2]] as const) {
    const made = await page.request.post('/api/discovery/history', { data: { track_id: id(title), listened_seconds: seconds, source: 'radio' } });
    expect(made.status()).toBe(201);
  }
  await nav(page, 'Discovery');
  const tabs = page.getByRole('navigation', { name: 'Sections Discovery' });
  await tabs.getByRole('button', { name: 'Statistiques' }).click();
  const again = page.getByRole('region', { name: 'Morceaux les plus réécoutés' });
  await expect(again.getByRole('listitem').filter({ hasText: 'Ombres' })).toContainText('écoutes');
  const chart = page.getByRole('group', { name: /Graphique du temps/ });
  await chart.focus();
  await page.keyboard.press('End');
  await expect(chart).toContainText(/\d+ écoutes/);
  await page.getByRole('button', { name: 'Dates…' }).click();
  await page.getByLabel('Du', { exact: true }).fill('2020-01-01');
  await page.getByLabel('au', { exact: true }).fill('2020-01-31');
  await expect(page.getByText('Aucune écoute comptée sur cette période.')).toBeVisible();
  await page.getByLabel('au', { exact: true }).fill('2019-01-31');
  await expect(page.getByRole('alert')).toHaveText('La date de début est après la date de fin.');
  await page.getByRole('button', { name: '24 h' }).click();
  const [stats] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'Exporter les statistiques en JSON' }).click()]);
  expect(stats.suggestedFilename()).toMatch(/^musicotekor-statistiques-.*\.json$/);

  await tabs.getByRole('button', { name: 'Historique' }).click();
  const table = page.getByRole('table');
  await page.getByLabel('Rechercher dans l’historique').fill('OMBRES zoe');
  await expect(table.getByRole('row').filter({ hasText: 'Star Motel' })).toHaveCount(0);
  await expect(table.getByRole('button', { name: 'Ombres', exact: true }).first()).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: /historique affiché en CSV/ }).click()]);
  const { readFile } = await import('node:fs/promises');
  const csv = await readFile((await file.path())!, 'utf8');
  expect(csv).toContain('Ombres');
  expect(csv).not.toContain('Star Motel');
  await page.getByLabel('Rechercher dans l’historique').fill('');
  await page.getByLabel('Statut').selectOption('skipped');
  await expect(table.getByRole('button', { name: 'Star Motel', exact: true }).first()).toBeVisible();
  await page.getByLabel('Statut').selectOption('');
  await table.getByRole('button', { name: 'Écouté' }).click();
  await expect(table.getByRole('columnheader', { name: 'Écouté' })).toHaveAttribute('aria-sort', 'descending');
  await table.getByRole('button', { name: 'Ombres', exact: true }).first().click();
  await expect(page.getByRole('dialog')).toContainText('Ombres');
});

test('apparence : thème, couleur, taille, lignes et colonnes, gardés par l’application', async ({ page, browser }) => {
  const look = (p: Page) => p.evaluate(() => {
    const root = document.documentElement;
    return [root.classList.contains('dark'), root.dataset.accent, getComputedStyle(root).fontSize];
  });
  const box = page.getByRole('region', { name: 'Apparence' });
  await nav(page, 'Paramètres');
  await box.getByRole('radio', { name: 'Clair' }).check();
  await box.getByRole('radio', { name: 'Violet' }).check();
  await box.getByRole('radio', { name: 'Grande', exact: true }).check();
  await box.getByRole('radio', { name: 'Serrées' }).check();
  await box.getByRole('checkbox', { name: 'Genre' }).uncheck();
  await box.getByRole('checkbox', { name: 'Année' }).check();
  await box.getByRole('checkbox', { name: /pochette devant/ }).check();
  await expect.poll(async () => (await (await page.request.get('/api/settings')).json()).settings.appearance.covers_in_lists).toBe(true);

  // Another window without any storage, as the desktop one after a restart.
  const fresh = await browser.newContext({ baseURL: test.info().project.use.baseURL, colorScheme: 'light', viewport: { width: 1700, height: 950 } });
  const other = await fresh.newPage();
  await other.goto('/');
  await nav(other, 'Toute la musique');
  expect(await look(other)).toEqual([false, 'violet', '18px']);
  await expect(other.getByRole('columnheader', { name: 'Année' })).toBeVisible();
  await expect(other.getByRole('columnheader', { name: 'Genre' })).toHaveCount(0);
  await expect(other.locator('tr[data-index="0"]')).toHaveJSProperty('offsetHeight', (await other.locator('tr[data-index="1"]').evaluate((r) => (r as HTMLElement).offsetHeight)));
  if (process.env.E2E_SHOTS) await other.screenshot({ path: `${process.env.E2E_SHOTS}/appearance-list.png` });

  await nav(other, 'Paramètres');
  await other.getByRole('radio', { name: 'Comme le système' }).check();
  expect((await look(other))[0]).toBe(false);
  await other.emulateMedia({ colorScheme: 'dark' });
  await expect.poll(async () => (await look(other))[0]).toBe(true);
  if (process.env.E2E_SHOTS) await other.getByRole('region', { name: 'Apparence' }).screenshot({ path: `${process.env.E2E_SHOTS}/appearance.png` });
  await other.getByRole('button', { name: 'Rétablir l’affichage d’origine' }).click();
  await expect.poll(() => look(other)).toEqual([true, 'teal', '16px']);
  await expect.poll(async () => (await (await page.request.get('/api/settings')).json()).settings.appearance.columns).toContain('genre');
  await page.request.put('/api/settings', { data: { appearance: { theme: null } } });
  await fresh.close();
});

test('une longue liste garde des titres lisibles avec toutes les colonnes', async ({ page }) => {
  const real = (await (await page.request.get('/api/library/tracks')).json()).items as Array<{ id: number }>;
  const many = Array.from({ length: 400 }, (_, i) => real[i % real.length]);
  await page.route(/\/api\/library\/track-ids/, (r) => r.fulfill({ json: { ids: many.map((t) => t.id), total: many.length } }));
  await page.route(/\/api\/library\/tracks\?/, (r) => r.fulfill({ json: { items: many.slice(0, 200), total: many.length, offset: 0, limit: 200 } }));
  const all = ['artist', 'album', 'genre', 'year', 'rating', 'play_count', 'duration_seconds', 'file_format'];
  for (const columns of [all.filter((c) => c !== 'year' && c !== 'play_count'), all]) {
    await page.request.put('/api/settings', { data: { appearance: { columns } } });
    for (const width of [1360, 1100, 800]) {
      await page.setViewportSize({ width, height: 850 });
      await page.goto('/');
      await nav(page, 'Toute la musique');
      await expect(page.locator('table.table-fixed')).toBeVisible();
      const title = await page.getByRole('columnheader', { name: 'Titre' }).evaluate((h) => h.getBoundingClientRect().width);
      expect(title, `${columns.length} colonnes, ${width} px`).toBeGreaterThan(140);
    }
  }
  await page.request.put('/api/settings', { data: { appearance: { theme: null, columns: all.filter((c) => c !== 'year' && c !== 'play_count') } } });
});

test('langue : tout passe en anglais, le choix reste, retour au français', async ({ page, browser }) => {
  test.setTimeout(60_000);
  page.setDefaultTimeout(8000);
  // Something to show everywhere: a track being played, a history, a playlist, a favourite.
  const tracks = (await (await page.request.get('/api/library/tracks')).json()).items as Array<{ id: number }>;
  const ids = tracks.map((t) => t.id);
  await page.request.post('/api/discovery/history', { data: { track_id: ids[0], listened_seconds: 39, source: 'library' } });
  const list = await (await page.request.post('/api/playlists', { data: { name: 'Zoé' } })).json();
  await nav(page, 'Toute la musique');
  await page.getByRole('row', { name: /Blue Road/ }).first().dblclick();
  await expect.poll(async () => (await status(page)).state).toBe('playing');
  await nav(page, 'Paramètres');
  await page.getByRole('region', { name: 'Apparence' }).getByRole('combobox', { name: 'Langue' }).selectOption('en');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');

  // Another window without any storage, as the desktop one after a restart. Its system speaks French: the choice wins.
  const fresh = await browser.newContext({ baseURL: test.info().project.use.baseURL, locale: 'fr-FR' });
  const other = await fresh.newPage();
  other.setDefaultTimeout(8000);
  await other.goto('/');
  const menu = other.getByRole('navigation', { name: 'Main navigation' });
  // French words of the interface; names of artists, albums and tracks and the Chansonor articles are data.
  const french = /\b(aucune?|morceaux?|titres?|lecture|écoutes?|pochettes?|ajouter|rechercher|enregistrer|supprimer|chargement|erreur|dossiers?|fichiers?|bibliothèque|votre|vos)\b/i;
  const check = async (where: string) => {
    // The page itself, not its loading state.
    await expect(other.locator('main .animate-pulse')).toHaveCount(0);
    await expect(other.locator('main').getByText(/^(Loading|Applying|Computing|Preparing|Analysing)[^.]*…$/)).toHaveCount(0);
    await other.waitForLoadState('networkidle');
    const seen = await other.evaluate(() => {
      const texts = (document.body.innerText + '\n' + [...document.querySelectorAll('[aria-label],[title],[placeholder]')]
        .flatMap((e) => ['aria-label', 'title', 'placeholder'].map((a) => e.getAttribute(a) ?? '')).join('\n')).split('\n');
      return { texts, overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
    });
    expect(seen.texts.filter((t) => french.test(t)), where).toEqual([]);
    expect(seen.overflow, where).toBeLessThanOrEqual(0);
    await other.setViewportSize({ width: 1000, height: 800 }); // the smallest desktop window is 960 px wide
    expect(await other.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${where}, 1000 px`).toBeLessThanOrEqual(0);
    await other.setViewportSize({ width: 1360, height: 850 });
    if (process.env.E2E_SHOTS) await other.screenshot({ path: `${process.env.E2E_SHOTS}/en-${where}.png` });
  };
  for (const section of ['Home', 'All music', 'Artists', 'Albums', 'Genres', 'Playlists', 'Favourites', 'Settings', 'System']) {
    await menu.getByRole('button', { name: section }).click();
    await check(section);
  }
  await menu.getByRole('button', { name: 'Discovery' }).click();
  for (const name of ['Radios', 'Smart playlists', 'Recommendations', 'Statistics', 'History', 'Music games']) {
    await other.getByRole('navigation', { name: 'Discovery sections' }).or(other.getByRole('tablist', { name: 'Discovery sections' })).getByText(name, { exact: true }).click();
    await check(`Discovery-${name}`);
  }
  await menu.getByRole('button', { name: 'Culture' }).click();
  await check('Culture');
  // An error of the server, and the exported file.
  const csv = await (await other.request.get('/api/discovery/history/export?format=csv&lang=en')).text();
  expect(csv).toContain('Date,Title,Artist');

  await menu.getByRole('button', { name: 'Settings' }).click();
  await other.getByRole('combobox', { name: 'Language' }).selectOption('system');
  await expect(other.locator('html')).toHaveAttribute('lang', 'fr'); // this window's system
  await nav(other, 'Paramètres');
  await other.getByRole('combobox', { name: 'Langue' }).selectOption('fr');
  await expect.poll(async () => (await (await page.request.get('/api/settings')).json()).settings.general.language).toBe('fr');
  await page.request.delete(`/api/playlists/${list.id}`);
  await page.request.post('/api/player/stop');
  await fresh.close();
});
