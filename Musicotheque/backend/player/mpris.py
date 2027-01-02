"""MPRIS 2 (D-Bus) bridge for the Core player: desktop media keys, GNOME/KDE media applets.

Design:
- Runs inside the backend, on uvicorn's asyncio loop. It drives the **existing**
  ``AudioPlayer`` (same methods as the HTTP API): no second audio engine, no parallel
  queue, and listening sessions keep being recorded only by the Core player.
- Optional: needs the Debian package ``python3-dbus-fast`` and a D-Bus session bus.
  If either is missing, the backend starts normally without MPRIS. ``MUSICOTEKOR_MPRIS=0``
  disables it.

No ``from __future__ import annotations`` here: dbus-fast reads the D-Bus signatures
('s', 'x', 'a{sv}', ...) from the real annotation strings.
"""

import asyncio
import os
import socket
import time
from pathlib import Path
from typing import Any, Callable

from ..utils.logger import get_logger
from ..utils.paths import desktop_socket_path

logger = get_logger("player.mpris")

BUS_NAME = "org.mpris.MediaPlayer2.musicotekor"
OBJECT_PATH = "/org/mpris/MediaPlayer2"
# Received positions may be a little late; a smaller difference is not a seek.
SEEK_TOLERANCE_SECONDS = 1.0
NO_TRACK = "/org/mpris/MediaPlayer2/TrackList/NoTrack"

# The specification wants a short list around the current track, not the whole queue.
TRACKS_BEFORE, TRACKS_AFTER = 10, 40

_STATUS_MAP = {"playing": "Playing", "paused": "Paused"}


def playback_status(state: str | None) -> str:
    """Map Core player states to MPRIS PlaybackStatus (error/stopped -> Stopped)."""
    return _STATUS_MAP.get(str(state or "").lower(), "Stopped")


def loop_status(repeat_mode: str | None) -> str:
    return {"one": "Track", "all": "Playlist"}.get(str(repeat_mode or "").lower(), "None")


def repeat_mode_from_loop(value: str) -> str | None:
    return {"None": "off", "Track": "one", "Playlist": "all"}.get(value)


def track_object_path(track_id: Any) -> str:
    try:
        return f"/org/musicotekor/track/{int(track_id)}"
    except (TypeError, ValueError):
        return NO_TRACK


def entry_path(track_id: int, rank: int) -> str:
    """Object path of a queue entry; a track present several times gets one path per entry."""
    return track_object_path(track_id) + (f"/{rank}" if rank else "")


def window_is_listening() -> bool:
    """Is the desktop window there to be raised? Connecting would disturb it: its instance lock is enough.

    The lock is only looked up, never tried: taking it, even briefly, could make a window that is just
    starting believe that another one is open.
    """
    channel = desktop_socket_path()
    try:
        inode = os.stat(channel + ".lock").st_ino
        with open("/proc/locks", encoding="ascii", errors="replace") as locks:
            held = any("FLOCK" in line and f":{inode} " in line for line in locks)
    except OSError:
        return False
    return held and os.path.exists(channel)


def raise_window() -> None:
    """Same message as a second launch of the application (see desktop/integration.py)."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(2.0)
        channel.connect(desktop_socket_path())
        channel.sendall(b"activate\n")


def build_metadata_values(status: dict[str, Any], base_url: str) -> dict[str, tuple[str, Any]]:
    """Plain (signature, value) pairs for MPRIS Metadata; pure function, unit-tested."""
    track = status.get("current_track") or None
    if not track:
        return {"mpris:trackid": ("o", NO_TRACK)}
    meta: dict[str, tuple[str, Any]] = {"mpris:trackid": ("o", track_object_path(track.get("id")))}
    if track.get("file_path"):
        meta["xesam:url"] = ("s", Path(track["file_path"]).as_uri())
    if track.get("disc_number"):
        meta["xesam:discNumber"] = ("i", int(track["disc_number"]))
    duration = float(status.get("duration_seconds") or track.get("duration_seconds") or 0)
    if duration > 0:
        meta["mpris:length"] = ("x", int(duration * 1_000_000))
    title = track.get("title") or track.get("filename")
    if title:
        meta["xesam:title"] = ("s", str(title))
    if track.get("artist"):
        meta["xesam:artist"] = ("as", [str(track["artist"])])
    if track.get("album"):
        meta["xesam:album"] = ("s", str(track["album"]))
    if track.get("album_artist"):
        meta["xesam:albumArtist"] = ("as", [str(track["album_artist"])])
    if track.get("genre"):
        meta["xesam:genre"] = ("as", [str(track["genre"])])
    if track.get("track_number"):
        try:
            meta["xesam:trackNumber"] = ("i", int(track["track_number"]))
        except (TypeError, ValueError):
            pass
    if track.get("album_id") and track.get("has_cover") is not False:
        meta["mpris:artUrl"] = ("s", f"{base_url.rstrip('/')}/api/library/albums/{int(track['album_id'])}/cover")
    return meta


def as_variants(values: dict[str, tuple[str, Any]]) -> dict[str, Any]:
    from dbus_fast import Variant

    return {key: Variant(signature, value) for key, (signature, value) in values.items()}


def mpris_enabled_by_env() -> bool:
    return os.environ.get("MUSICOTEKOR_MPRIS", "1").strip().lower() not in {"0", "false", "no", "off"}


class MprisBridge:
    """Owns the D-Bus connection; `notify_status` may be called from any thread."""

    def __init__(
        self,
        player: Any,
        base_url: str,
        persist: Callable[[dict[str, Any]], Any] | None = None,
        tracks: Callable[[list[int]], list[dict[str, Any]]] | None = None,
    ) -> None:
        self._player = player
        self._base_url = base_url
        self._bus: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._player_iface: Any = None
        self._last: dict[str, Any] = {}
        self._last_at = time.monotonic()
        self._persist = persist
        self._tracks = tracks
        self._root_iface: Any = None
        self._list_iface: Any = None
        self._shown_metadata: dict[str, tuple[str, Any]] = {}
        self._shown_tracks: list[str] = []
        self._can_raise = False
        self.active = False

    async def start(self) -> bool:
        if not mpris_enabled_by_env():
            logger.info("MPRIS désactivé (MUSICOTEKOR_MPRIS=0).")
            return False
        try:
            from dbus_fast import BusType, NameFlag, RequestNameReply
            from dbus_fast.aio import MessageBus
        except ImportError:
            logger.info("MPRIS indisponible : paquet python3-dbus-fast absent (fonction facultative).")
            return False
        try:
            self._loop = asyncio.get_running_loop()
            bus = await MessageBus(bus_type=BusType.SESSION).connect()
        except Exception as exc:  # no session bus (server, container, ssh...)
            logger.info("MPRIS indisponible : pas de bus D-Bus de session (%s).", exc)
            return False
        interfaces = _make_interfaces(self)
        for interface in interfaces:
            bus.export(OBJECT_PATH, interface)
        reply = await bus.request_name(BUS_NAME, NameFlag.DO_NOT_QUEUE)
        if reply not in (RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER):
            logger.warning("MPRIS : le nom %s est déjà utilisé par un autre processus ; intégration ignorée.", BUS_NAME)
            bus.disconnect()
            return False
        self._bus = bus
        self._root_iface, self._player_iface, self._list_iface = interfaces
        self._last = self._player.get_status()
        self._last_at = time.monotonic()
        self._shown_metadata = self._metadata_values()
        self._shown_tracks = self.track_paths()[0]
        self._can_raise = window_is_listening()
        self.active = True
        logger.info("MPRIS actif sur le bus de session (%s).", BUS_NAME)
        return True

    async def stop(self) -> None:
        if self._bus is not None:
            try:
                self._bus.disconnect()
            except Exception:
                pass
        self._bus = None
        self.active = False

    # ---- state propagation -------------------------------------------------
    def notify_status(self, status: dict[str, Any]) -> None:
        if not self.active or self._loop is None or self._loop.is_closed():
            return
        try:
            self._loop.call_soon_threadsafe(self._apply_status, status)
        except RuntimeError:
            pass

    def _apply_status(self, status: dict[str, Any]) -> None:
        if self._player_iface is None:
            return
        old, self._last = self._last, status
        previous_at, self._last_at = self._last_at, time.monotonic()
        changed: dict[str, Any] = {}
        if playback_status(old.get("state")) != playback_status(status.get("state")):
            changed["PlaybackStatus"] = playback_status(status.get("state"))
        old_id = (old.get("current_track") or {}).get("id")
        new_id = (status.get("current_track") or {}).get("id")
        capabilities = self._capabilities(status)
        if capabilities != self._capabilities(old):
            changed.update(capabilities)
        before, self._shown_metadata = self._shown_metadata, self._metadata_values()
        if before != self._shown_metadata:
            changed["Metadata"] = self.metadata()
        if old_id == new_id and new_id is not None:
            # Same track, but not where normal playback would have led: the user moved in it.
            expected = float(old.get("position_seconds") or 0)
            if old.get("state") == "playing":
                expected += self._last_at - previous_at
            position = float(status.get("position_seconds") or 0)
            if abs(position - expected) > SEEK_TOLERANCE_SECONDS and status.get("state") in ("playing", "paused"):
                self.emit_seeked(int(position * 1_000_000))
        if old.get("volume") != status.get("volume") or old.get("muted") != status.get("muted"):
            changed["Volume"] = self.volume()
        if old.get("shuffle") != status.get("shuffle"):
            changed["Shuffle"] = bool(status.get("shuffle"))
        if old.get("repeat_mode") != status.get("repeat_mode"):
            changed["LoopStatus"] = loop_status(status.get("repeat_mode"))
        if changed:
            try:
                self._player_iface.emit_properties_changed(changed)
            except Exception as exc:
                logger.debug("MPRIS : PropertiesChanged non émis : %s", exc)
        self._apply_tracks()
        self._apply_window()

    def _apply_tracks(self) -> None:
        paths, current = self.track_paths()
        if paths == self._shown_tracks:
            return
        self._shown_tracks = paths
        self._list_iface.TrackListReplaced(paths, current)
        self._list_iface.emit_properties_changed({}, ["Tracks"])

    def _apply_window(self) -> None:
        listening = window_is_listening()
        if self._root_iface is not None and listening != self._can_raise:
            self._can_raise = listening
            self._root_iface.emit_properties_changed({"CanRaise": listening})

    def page_changed(self) -> None:
        """An interface page connected or left (event loop only): the desktop window may be one of them."""
        if self.active and self._loop is not None:
            self._loop.call_later(0.5, self._apply_window)

    # ---- the queue, always read from the Core player -------------------------
    def _entries(self) -> tuple[dict[str, tuple[int, int]], str]:
        """Path -> (index in the queue, track id), in playing order, and the path of the current entry."""
        entries, place = self._player.queue.around_current(TRACKS_BEFORE, TRACKS_AFTER)
        paths = [entry_path(track_id, rank) for _, track_id, rank in entries]
        return {p: (e[0], e[1]) for p, e in zip(paths, entries)}, paths[place] if entries else NO_TRACK

    def track_paths(self) -> tuple[list[str], str]:
        entries, current = self._entries()
        return list(entries), current

    def current_path(self) -> str:
        """Path of the track being played: the one of its queue entry when it is still there."""
        playing = (self.status().get("current_track") or {}).get("id")
        entries, current = self._entries()
        return current if current in entries and entries[current][1] == playing else track_object_path(playing)

    def go_to(self, path: str) -> None:
        entry = self._entries()[0].get(path)
        if entry is not None:  # unknown entries are ignored, as required by the specification
            self._player.play_queue_index(entry[0])

    def tracks_metadata(self, paths: list[str]) -> list[dict[str, tuple[str, Any]]]:
        entries = self._entries()[0]
        wanted = [(path, entries[path][1]) for path in paths if path in entries]
        known = {t["id"]: t for t in (self._tracks([i for _, i in wanted]) if self._tracks and wanted else [])}
        return [
            build_metadata_values({"current_track": known[i]}, self._base_url) | {"mpris:trackid": ("o", path)}
            for path, i in wanted
            if i in known
        ]

    # ---- values exposed to D-Bus ------------------------------------------
    def status(self) -> dict[str, Any]:
        return self._last or self._player.get_status()

    def _metadata_values(self) -> dict[str, tuple[str, Any]]:
        values = build_metadata_values(self.status(), self._base_url)
        return values | {"mpris:trackid": ("o", self.current_path())}

    def metadata(self) -> dict[str, Any]:
        return as_variants(self._metadata_values())

    def volume(self) -> float:
        st = self.status()
        return 0.0 if st.get("muted") else max(0.0, min(1.0, float(st.get("volume") or 0) / 100.0))

    def _capabilities(self, status: dict[str, Any]) -> dict[str, bool]:
        has_track = bool(status.get("current_track"))
        has_queue = int(status.get("queue_length") or 0) > 0
        return {
            "CanPlay": has_track or has_queue,
            "CanPause": has_track,
            "CanGoNext": has_queue,
            "CanGoPrevious": has_queue,
            "CanSeek": has_track and bool((status.get("engine") or {}).get("supports_seek", True)),
        }

    def capabilities(self) -> dict[str, bool]:
        return self._capabilities(self.status())

    async def call(self, fn: Callable[..., Any], *args: Any) -> None:
        """Run a Core player command off the event loop; errors are logged, never raised to D-Bus clients."""
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, lambda: fn(*args))
        except Exception as exc:
            logger.info("MPRIS : commande refusée par le lecteur : %s", exc)

    def command(self, fn: Callable[..., Any], *args: Any, persist: dict[str, Any] | None = None) -> None:
        """Run a property change off the event loop, then remember it like the HTTP API does."""

        def run() -> None:
            try:
                fn(*args)
                if persist and self._persist is not None:
                    self._persist(persist)
            except Exception as exc:
                logger.info("MPRIS : réglage refusé : %s", exc)

        asyncio.get_running_loop().run_in_executor(None, run)

    def emit_seeked(self, position_us: int) -> None:
        if self._player_iface is not None:
            try:
                self._player_iface.Seeked(position_us)
            except Exception:
                pass


def _make_interfaces(bridge: MprisBridge) -> tuple[Any, Any, Any]:
    from dbus_fast.constants import PropertyAccess
    from dbus_fast.service import ServiceInterface, dbus_property, method, signal

    player = bridge._player

    class Root(ServiceInterface):
        def __init__(self) -> None:
            super().__init__("org.mpris.MediaPlayer2")

        @method()
        async def Raise(self) -> None:
            await bridge.call(raise_window)

        @method()
        def Quit(self) -> None:
            return None

        @dbus_property(access=PropertyAccess.READ)
        def CanQuit(self) -> "b":
            return False

        @dbus_property(access=PropertyAccess.READ)
        def CanRaise(self) -> "b":
            return window_is_listening()

        @dbus_property(access=PropertyAccess.READ)
        def HasTrackList(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def Identity(self) -> "s":
            return "Musicotekor"

        @dbus_property(access=PropertyAccess.READ)
        def DesktopEntry(self) -> "s":
            return "musicotekor"

        @dbus_property(access=PropertyAccess.READ)
        def SupportedUriSchemes(self) -> "as":
            return []

        @dbus_property(access=PropertyAccess.READ)
        def SupportedMimeTypes(self) -> "as":
            return []

    class Player(ServiceInterface):
        def __init__(self) -> None:
            super().__init__("org.mpris.MediaPlayer2.Player")

        @method()
        async def Next(self) -> None:
            await bridge.call(player.next)

        @method()
        async def Previous(self) -> None:
            await bridge.call(player.previous)

        @method()
        async def Pause(self) -> None:
            if bridge.status().get("state") == "playing":
                await bridge.call(player.pause)  # Core pause() toggles; only call it while playing

        @method()
        async def PlayPause(self) -> None:
            if bridge.status().get("state") in ("playing", "paused"):
                await bridge.call(player.pause)
            else:
                await bridge.call(player.play_track_id)

        @method()
        async def Stop(self) -> None:
            await bridge.call(player.stop)

        @method()
        async def Play(self) -> None:
            if bridge.status().get("state") != "playing":
                await bridge.call(player.play_track_id)

        @method()
        async def Seek(self, offset: "x") -> None:
            st = player.get_status()
            target = max(0.0, float(st.get("position_seconds") or 0) + offset / 1_000_000)
            duration = float(st.get("duration_seconds") or 0)
            if duration and target >= duration:
                await bridge.call(player.next)
                return
            await bridge.call(player.seek, target)

        @method()
        async def SetPosition(self, track_id: "o", position: "x") -> None:
            if track_id != bridge.current_path():
                return  # stale request, as required by the specification
            duration = float(bridge.status().get("duration_seconds") or 0)
            if position < 0 or (duration and position > duration * 1_000_000):
                return  # out of the track: ignored, as required by the specification
            await bridge.call(player.seek, position / 1_000_000)

        @method()
        def OpenUri(self, uri: "s") -> None:
            return None  # only tracks of the indexed library can be played

        @signal()
        def Seeked(self, position: "x") -> "x":
            return position

        @dbus_property(access=PropertyAccess.READ)
        def PlaybackStatus(self) -> "s":
            return playback_status(bridge.status().get("state"))

        @dbus_property()
        def LoopStatus(self) -> "s":
            return loop_status(bridge.status().get("repeat_mode"))

        @LoopStatus.setter
        def LoopStatus(self, value: "s") -> None:
            mode = repeat_mode_from_loop(value)
            if mode is not None:
                bridge.command(player.set_repeat_mode, mode, persist={"repeat_mode": mode})

        @dbus_property(access=PropertyAccess.READ)
        def Rate(self) -> "d":
            return 1.0

        @dbus_property(access=PropertyAccess.READ)
        def MinimumRate(self) -> "d":
            return 1.0

        @dbus_property(access=PropertyAccess.READ)
        def MaximumRate(self) -> "d":
            return 1.0

        @dbus_property()
        def Shuffle(self) -> "b":
            return bool(bridge.status().get("shuffle"))

        @Shuffle.setter
        def Shuffle(self, value: "b") -> None:
            bridge.command(player.set_shuffle, bool(value), persist={"shuffle": bool(value)})

        @dbus_property(access=PropertyAccess.READ)
        def Metadata(self) -> "a{sv}":
            return bridge.metadata()

        @dbus_property()
        def Volume(self) -> "d":
            return bridge.volume()

        @Volume.setter
        def Volume(self, value: "d") -> None:
            volume = int(round(max(0.0, min(1.0, value)) * 100))
            bridge.command(player.set_volume, volume, persist={"volume": volume} if volume else None)

        @dbus_property(access=PropertyAccess.READ)
        def Position(self) -> "x":
            return int(float(player.get_status().get("position_seconds") or 0) * 1_000_000)

        @dbus_property(access=PropertyAccess.READ)
        def CanGoNext(self) -> "b":
            return bridge.capabilities()["CanGoNext"]

        @dbus_property(access=PropertyAccess.READ)
        def CanGoPrevious(self) -> "b":
            return bridge.capabilities()["CanGoPrevious"]

        @dbus_property(access=PropertyAccess.READ)
        def CanPlay(self) -> "b":
            return bridge.capabilities()["CanPlay"]

        @dbus_property(access=PropertyAccess.READ)
        def CanPause(self) -> "b":
            return bridge.capabilities()["CanPause"]

        @dbus_property(access=PropertyAccess.READ)
        def CanSeek(self) -> "b":
            return bridge.capabilities()["CanSeek"]

        @dbus_property(access=PropertyAccess.READ)
        def CanControl(self) -> "b":
            return True

    class TrackList(ServiceInterface):
        def __init__(self) -> None:
            super().__init__("org.mpris.MediaPlayer2.TrackList")

        @method()
        async def GetTracksMetadata(self, track_ids: "ao") -> "aa{sv}":
            found = await asyncio.get_running_loop().run_in_executor(None, bridge.tracks_metadata, track_ids)
            return [as_variants(values) for values in found]

        @method()
        def AddTrack(self, uri: "s", after_track: "o", set_as_current: "b") -> None:
            return None  # CanEditTracks is false: the queue is edited in the application

        @method()
        def RemoveTrack(self, track_id: "o") -> None:
            return None

        @method()
        async def GoTo(self, track_id: "o") -> None:
            await bridge.call(bridge.go_to, track_id)

        @signal()
        def TrackListReplaced(self, tracks: Any, current: Any) -> "aoo":
            return [tracks, current]

        @dbus_property(access=PropertyAccess.READ)
        def Tracks(self) -> "ao":
            return bridge.track_paths()[0]

        @dbus_property(access=PropertyAccess.READ)
        def CanEditTracks(self) -> "b":
            return False

    return Root(), Player(), TrackList()
