import os

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QWidget

import mpv


class VideoPlayer(QObject):
    position_changed = pyqtSignal(float)  # seconds
    duration_changed = pyqtSignal(float)  # seconds
    loaded = pyqtSignal()                 # media ready to play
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
            self.loaded.emit()

        # mpv event callback needs a thread, python-mpv handles this
        # internally via a separate event thread.

    def _on_mpv_log(self, loglevel, component, message):
        # Silence "Unknown cover type" etc.
        pass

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

    # --- public API ---

    def load(self, path: str):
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
