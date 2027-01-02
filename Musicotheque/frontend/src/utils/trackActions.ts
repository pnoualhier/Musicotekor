import { createContext, useContext } from 'react';

/** A row of the list (shuffle mode unchanged), the whole list in order, or the whole list shuffled. */
export type PlayStart = number | 'inOrder' | 'shuffle';

/** Actions on several tracks, known by their ids only (a list may hold more tracks than are loaded). */
export interface TrackActions {
  playIds: (ids: number[], start: PlayStart) => void;
  addIdsToQueue: (ids: number[]) => void;
  pickPlaylistForIds: (ids: number[]) => void;
  /** Rating, personal tags and note. */
  editPersonal: (ids: number[], title: string) => void;
  rate: (trackId: number, rating: number | null) => void;
}

export const TrackActionsContext = createContext<TrackActions | null>(null);
export const useTrackActions = (): TrackActions | null => useContext(TrackActionsContext);
