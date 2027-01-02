/** French text → English text, one file per part of the interface; server.json holds what the local server writes. */
import common from './common.json';
import culture from './culture.json';
import discovery from './discovery.json';
import library from './library.json';
import player from './player.json';
import playlists from './playlists.json';
import server from './server.json';
import settings from './settings.json';

export const interfaceTexts: Record<string, string> = { ...common, ...player, ...library, ...playlists, ...settings, ...culture, ...discovery };
export const serverTexts: Record<string, string> = server;
