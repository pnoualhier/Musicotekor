"""English texts of the desktop window. The French text is the key, as in the interface (frontend/src/i18n)."""

from __future__ import annotations

import json
from typing import Any, Callable, Sequence

ENGLISH = {
    "&Fichier": "&File",
    "Ajouter un dossier musical…": "Add a music folder…",
    "&Quitter": "&Quit",
    "&Affichage": "&View",
    "&Actualiser": "&Refresh",
    "&Plein écran": "&Full screen",
    "Zoom &avant": "Zoom &in",
    "Zoom a&rrière": "Zoom &out",
    "&Taille réelle": "&Actual size",
    "&Options": "&Options",
    "Réduire dans la zone de notification à la fermeture": "Keep running in the notification area when closed",
    "Réduire dans la zone de notification à la fermeture (non prise en charge par ce bureau)":
        "Keep running in the notification area when closed (not supported by this desktop)",
    "Notifications de changement de piste": "Notify when the track changes",
    "Aucune lecture en cours": "Nothing is playing",
    "Lecture / Pause": "Play / Pause",
    "Lecture": "Play",
    "Pause": "Pause",
    "Piste précédente": "Previous track",
    "Piste suivante": "Next track",
    "Afficher Musicotekor": "Show Musicotekor",
    "Quitter": "Quit",
    "&Aide": "&Help",
    "À propos de Musicothèque": "About Musicothèque",
    "Musicothèque — Bibliothèque et lecteur musical local hors ligne.\n\n"
    "Vos fichiers audio originaux sont consultés strictement en lecture seule : "
    "aucun fichier n'est déplacé, copié, renommé ou modifié.":
        "Musicothèque — Local, offline music library and player.\n\n"
        "Your original audio files are only ever read: no file is moved, copied, renamed or changed.",
    "Exporter": "Export",
    "Tableaux CSV (*.csv)": "CSV tables (*.csv)",
    "Données JSON (*.json)": "JSON data (*.json)",
    "Playlists (*.m3u8 *.m3u)": "Playlists (*.m3u8 *.m3u)",
    "Sélectionner un dossier musical": "Select a music folder",
    "Emplacement ajouté": "Location added",
    "Emplacement ajouté : {folder}\n\nVous pouvez lancer un scan depuis les Paramètres.":
        "Location added: {folder}\n\nYou can start a scan from the Settings.",
    "Ajout impossible": "Could not add the folder",
}


def system_language(spoken: Sequence[str]) -> str:
    """The first language of the system that Musicotekor speaks; English for everybody else."""
    known = [name[:2].lower() for name in spoken if name[:2].lower() in ("fr", "en")]
    return known[0] if known else "en"


def language_of(settings_json: bytes | str, spoken: Sequence[str]) -> str:
    """Language chosen in the settings of the local server; French when the answer cannot be read."""
    try:
        choice = json.loads(settings_json)["settings"]["general"]["language"]
    except (ValueError, KeyError, TypeError):
        return "fr"
    return system_language(spoken) if choice == "system" else "en" if choice == "en" else "fr"


class Texts:
    """Gives texts in the current language, and writes again those already shown when it changes."""

    def __init__(self) -> None:
        self.language = "fr"
        self._shown: dict[int, tuple[Callable[[str], Any], str]] = {}

    def __call__(self, french: str) -> str:
        return ENGLISH[french] if self.language == "en" else french

    def show(self, write: Callable[[str], Any], french: str, slot: Any = None) -> None:
        """``slot``: what is being written on; a later text on the same one replaces this one."""
        self._shown[id(slot if slot is not None else write)] = (write, french)
        write(self(french))

    def forget(self, slot: Any) -> None:
        self._shown.pop(id(slot), None)

    def switch(self, language: str) -> None:
        if language == self.language:
            return
        self.language = language
        for write, french in self._shown.values():
            write(self(french))
