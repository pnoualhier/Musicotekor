# ✅ Phase 2E — Tests et accessibilité

## 1. Ce qui existait
71 tests `pytest`, 8 tests Vitest sur des fonctions. Aucun test de composant, de navigateur ni d'accessibilité.

## 2. Les tests, par nature

| Nature | Où | Nombre |
|---|---|---|
| Serveur : unitaires, simulés, intégration | `tests/` (moteur virtuel, bases temporaires) | 157 |
| dont D-Bus réel, sur un bus privé | `test_phase2c_mpris_dbus.py` | 2 |
| **Audio réellement joué**, enregistré et mesuré | `test_audio_real_output.py` | VLC 15, mpv 7, FFplay 7 |
| Composants (jsdom) | `frontend/src/**/__tests__` | 48 |
| Parcours complets, navigateur et serveur réels | `frontend/e2e/app.spec.ts` | 10 |
| Accessibilité (axe, WCAG 2.1 AA) | `frontend/e2e/accessibility.spec.ts` | 24 |

Les tests audio réels demandent une sortie virtuelle : ils s'ignorent ailleurs et ne touchent jamais le son de l'utilisateur.

## 3. Lancer les tests
```bash
cd Musicotheque && ./scripts/run_tests.sh
```
```bash
cd Musicotheque/frontend && npm run build && npx playwright install chromium && npm run test:e2e
```
```bash
cd Musicotheque && ./scripts/run_audio_tests.sh -k mpv
```

Le serveur des tests Playwright (`scripts/e2e_server.py`) crée sa musique et sa base dans un dossier temporaire. Un test échoue si la page contacte une autre adresse ou reçoit une erreur 500.

## 4. WebSocket
Ordre des évènements, accord avec l'état réel du serveur, une seule annonce et une seule écoute par morceau enchaîné, client perdu sans effet sur les autres, état courant reçu au retour. Côté navigateur : reconnexion **sans rechargement** après une vraie coupure.

## 5. Migrations
`tests/data/library_1_0_2.sql` est une base produite par le **vrai code de la version 1.0.2**, avec au moins une ligne dans chaque table : playlists, historique d'écoute, statistiques, Culture et Discovery compris.

- Mise à jour : toutes les lignes de toutes les tables sont identiques après coup.
- Échec provoqué : base intacte, puis mise à jour réussie à la tentative suivante.
- Base neuve et base mise à jour : même schéma.
- Sauvegarde 1.0.2 restaurée dans l'application en marche : mise à jour aussitôt, données identiques.

## 6. Accessibilité
**Corrigé**
- Tableau : grille annoncée, lignes et sélection annoncées, flèches, Origine, Fin, Page, Entrée, un seul arrêt de tabulation.
- Menu contextuel : clavier complet, focus rendu à la ligne.
- Dialogues : focus placé, retenu et rendu ; Échap.
- Notifications : zone toujours présente, donc annoncée.
- Champs sans nom dans Paramètres, pochettes sans rôle, boutons « Actions » et « Favori » nommés avec le titre.
- **Contrastes** : gris et bleu-vert légèrement renforcés, en un seul endroit (`index.css`).
- Curseur de volume qui débordait de la fenêtre.

**Résultat** : aucune violation axe dans 11 écrans, ni avec la sélection, le menu, les détails, la file ou les paroles ouverts, en thème clair et sombre.

## 7. Défauts trouvés par ces tests
- Accueil de Discovery en erreur 500 (voir 2D).
- Interface servie sur un autre port que 8765 : elle contactait quand même 8765, donc une autre instance.
- Connexion gardée ouverte pour chaque artiste sans image.

## 8. Dépendances
De développement seulement : Testing Library, jsdom, `@playwright/test`, `@axe-core/playwright`. Rien n'est ajouté au paquet Debian.

## 9. Limites
- axe ne détecte qu'une partie des problèmes : aucun essai avec un lecteur d'écran (Orca).
- Playwright utilise Chromium ; la fenêtre Qt WebEngine est vérifiée par le test graphique du paquet.
