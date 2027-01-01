# ⚛️ Musicothèque — Frontend (React + TypeScript)

Interface web hors ligne de **Musicothèque**, compilée dans `dist/` et servie localement par le backend FastAPI (`../backend`).

## 🧰 Stack

- **React 19** + **TypeScript 5**
- **Vite 6** (proxy `/api` et `/ws` vers `http://127.0.0.1:8765` en mode dev)
- **Tailwind CSS 4** (thèmes sombre et clair, aucune police ni ressource externe)
- **lucide-react** (icônes vectorielles locales)

## 📁 Organisation (`src/`)

- `App.tsx` — shell applicatif, navigation, thème persistant (`localStorage`), synchronisation WebSocket temps réel
- `services/api.ts` — client REST centralisé
- `services/websocket.ts` — client WebSocket avec reconnexion automatique et keepalive `ping`
- `types/musicotheque.ts` — types TypeScript alignés sur les routes FastAPI
- `utils/format.ts` — formatage des durées, tailles et dates
- `components/` — `Sidebar`, `PlayerBar`, `QueueDrawer`, `TrackTable`, `AlbumArtwork`, `GlobalSearchBar`, `PlaylistPickerModal`, `ToastContainer`, `TagEditorModal` (éditeur de tags : n'envoie que les champs modifiés, affiche « avant → après », confirmation obligatoire)
- `components/__tests__/` — tests Vitest
- `views/` — `HomeView`, `AllMusicView`, `ArtistsView`, `AlbumsView`, `GenresView`, `PlaylistsView`, `FavoritesView`, `SettingsView`

## 🚀 Commandes

```bash
npm install
npm run dev      # Dev server sur http://127.0.0.1:5173 (backend requis sur :8765)
npm run build    # Vérification TypeScript (tsc --noEmit) + build Vite dans dist/
npm run lint     # Vérification TypeScript seule
npm test         # Tests Vitest (vitest run)
npm run test:e2e # Parcours et accessibilité dans Chromium (après npm run build)
npm run preview  # Prévisualisation locale sur http://127.0.0.1:4173
```

## ⌨️ Raccourcis clavier actuellement gérés

- `Ctrl+K` : ouvrir / cibler la recherche globale
- `Échap` : fermer la recherche globale ou un menu contextuel ouvert
