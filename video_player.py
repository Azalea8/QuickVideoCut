import os

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QWidget

import mpv
from logger import get as _log


class VideoPlayer(QObject):
    _log = _log("mpv")
    position_changed = pyqtSignal(float)  # seconds
    duration_changed = pyqtSignal(float)  # seconds
    loaded = pyqtSignal()                 # media ready to play
    tracks_loaded = pyqtSignal()          # audio tracks available
    error_occurred = pyqtSignal(str)      # error message

    def __init__(self, container: QWidget):
        super().__init__()
        self._container = container
        wid = str(int(container.winId()))  # forces native window creation for mpv
        self._player = mpv.MPV(
            wid=wid,
            keep_open='yes',
            osc='no',
            input_default_bindings='no',
            input_vo_keyboard='no',
            ytdl='no',
            hwdec='auto',
            hwdec_codecs='all',
            hr_seek='yes',
            log_handler=self._on_mpv_log,
        )

        # Poll position & duration (mpv Python bindings don't support
        # the C-level property-change observer in all versions).
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(33)  # ~30fps

        self._duration = 0.0
        self._last_position = -1.0

        @self._player.event_callback('file-loaded')
        def _on_file_loaded(event):
            self._log.debug("file loaded")
            self.loaded.emit()
            self.tracks_loaded.emit()

    def _on_mpv_log(self, loglevel, component, message):
        if loglevel in ("error", "fatal"):
            self._log.error("mpv [%s] %s", component or "core", message.strip())

    def _poll(self):
        try:
            pos = self._player.time_pos
            if pos is not None and pos != self._last_position:
                self._last_position = pos
                self.position_changed.emit(pos)

            dur = self._player.duration
            if dur is not None and dur != self._duration:
                self._duration = dur
                self.duration_changed.emit(dur)
        except mpv.ShutdownError:
            self._timer.stop()
        except Exception:
            pass

    # --- public API ---

    def load(self, path: str):
        self._log.debug("load: %s", path)
        self._player.play(os.path.normpath(path))

    def play(self):
        self._player.pause = False

    def pause(self):
        self._player.pause = True

    def seek(self, seconds: float):
        self._player.seek(seconds, reference='absolute')

    def set_speed(self, speed: float):
        self._player.speed = speed

    def speed(self) -> float:
        return self._player.speed

    def position(self) -> float:
        return self._player.time_pos or 0.0

    def duration(self) -> float:
        return self._player.duration or 0.0

    def close(self):
        self._timer.stop()
        self._player.terminate()

    def audio_tracks(self) -> list[dict]:
        """Return list of audio tracks with keys: id, title, lang, codec, channels, samplerate."""
        try:
            tracks = self._player.track_list
        except Exception:
            return []
        result = []
        for t in tracks:
            if t.get("type") == "audio":
                result.append({
                    "id": t.get("id"),
                    "title": t.get("title", ""),
                    "lang": t.get("lang", ""),
                    "codec": t.get("codec", ""),
                    "channels": t.get("audio-channels", ""),
                    "samplerate": t.get("audio-samplerate", ""),
                })
        return result

    def set_audio_track(self, aid: int):
        self._player.aid = aid
