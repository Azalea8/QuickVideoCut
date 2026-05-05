from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSlider,
    QSplitter,
    QStatusBar,
    QStyle,
    QStyleOptionSlider,
    QVBoxLayout,
    QWidget,
)

from PyQt6.QtWidgets import QSplitterHandle  # noqa: E402

from cutter import cut_video
from video_player import VideoPlayer


class GripHandle(QSplitterHandle):
    """Handle that paints grip dots so the splitter is discoverable."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        w = self.width()
        h = self.height()

        if self.orientation() == Qt.Orientation.Vertical:
            cx = w // 2
            gap = 5
            y1 = h // 2 - gap
            y2 = h // 2
            y3 = h // 2 + gap
            painter.setPen(QColor(234, 146, 90))
            for y in (y1, y2, y3):
                painter.drawLine(cx - 3, y, cx + 3, y)
                painter.drawLine(cx - 3, y + 1, cx + 3, y + 1)
        else:
            cy = h // 2
            gap = 5
            x1 = w // 2 - gap
            x2 = w // 2
            x3 = w // 2 + gap
            painter.setPen(QColor(234, 146, 90))
            for x in (x1, x2, x3):
                painter.drawLine(x, cy - 3, x, cy + 3)
                painter.drawLine(x + 1, cy - 3, x + 1, cy + 3)

        painter.end()


class GripSplitter(QSplitter):
    """QSplitter that uses GripHandle."""

    def createHandle(self):
        return GripHandle(self.orientation(), self)


class SeekSlider(QSlider):
    """Slider with click-to-seek + segment region overlay."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._segments: list[tuple[float, float]] = []  # (start, end) in seconds
        self._selected_index = -1

    def set_segments(self, segments: list[tuple[float, float]], selected: int = -1):
        self._segments = segments
        self._selected_index = selected
        self.update()

    def set_selected(self, index: int):
        self._selected_index = index
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            val = QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), int(event.position().x()), self.width()
            )
            self.setValue(val)
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._segments or self.maximum() <= 0:
            return

        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider, opt,
            QStyle.SubControl.SC_SliderGroove, self,
        )
        total = self.maximum()
        groove_x = groove.x()
        groove_w = groove.width()
        groove_y = groove.y()
        groove_h = groove.height()

        painter = QPainter(self)
        region_y = groove_y - 5
        region_h = groove_h + 10

        for i, (start, end) in enumerate(self._segments):
            x1 = groove_x + int(start / total * groove_w)
            x2 = groove_x + int(end / total * groove_w)
            if x2 <= x1:
                x2 = x1 + 2

            if i == self._selected_index:
                fill = QColor(194, 65, 12, 180)    # #c2410c
                border = QColor(234, 146, 90, 220) # #ea925a
            else:
                fill = QColor(194, 65, 12, 70)
                border = QColor(194, 65, 12, 100)

            painter.fillRect(x1, region_y, x2 - x1, region_h, fill)
            painter.setPen(border)
            painter.drawRect(x1, region_y, x2 - x1, region_h)

        painter.end()


def _fmt_time(seconds: float) -> str:
    """Format seconds to HH:MM:SS or MM:SS."""
    if seconds < 0:
        seconds = 0
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #1a1b26;
    color: #c0caf5;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}

/* ---- slider ---- */
QSlider::groove:horizontal {
    background: #2f3140;
    height: 6px;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #7c3aed;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover {
    background: #8b5cf6;
}
QSlider::sub-page:horizontal {
    background: #7c3aed;
    border-radius: 3px;
}

/* ---- buttons ---- */
QPushButton {
    background-color: #2f3140;
    color: #c0caf5;
    border: 1px solid #3b3d54;
    border-radius: 6px;
    padding: 4px 10px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #3b3d54;
    border-color: #7c3aed;
}
QPushButton:pressed {
    background-color: #7c3aed;
    color: #ffffff;
}
QPushButton:disabled {
    background-color: #24253a;
    color: #565f89;
    border-color: #2f3140;
}

/* ---- accent button (export) ---- */
QPushButton#btn_export {
    background-color: #7c3aed;
    color: #ffffff;
    border: none;
    font-weight: 600;
    padding: 6px 16px;
}
QPushButton#btn_export:hover {
    background-color: #8b5cf6;
}
QPushButton#btn_export:disabled {
    background-color: #3b3d54;
    color: #565f89;
}

/* ---- list widget ---- */
QListWidget {
    background-color: #24253a;
    border: 1px solid #3b3d54;
    border-radius: 6px;
    padding: 4px;
    outline: none;
}
QListWidget::item {
    background-color: #2f3140;
    color: #c0caf5;
    border-radius: 4px;
    padding: 6px 10px;
    margin: 2px 0;
}
QListWidget::item:selected {
    background-color: #7c3aed;
    color: #ffffff;
}
QListWidget::item:hover:!selected {
    background-color: #3b3d54;
}

/* ---- splitter handle ---- */
QSplitter::handle {
    background-color: #c2410c;
}

/* ---- status bar ---- */
QStatusBar {
    background-color: #161723;
    color: #9aa5ce;
    border-top: 1px solid #2f3140;
    padding: 2px 8px;
    font-size: 12px;
}

/* ---- labels ---- */
QLabel {
    color: #a9b1d6;
    background: transparent;
}

/* ---- scrollbar ---- */
QScrollBar:vertical {
    background: #1a1b26;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #3b3d54;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #565f89;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("QuickVideoCut")
        self.resize(900, 650)
        self.setStyleSheet(_STYLESHEET)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = GripSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(8)
        layout.addWidget(splitter)

        # ========================================
        # Panel A — playback
        # ========================================
        panel_a = QWidget()
        panel_a_layout = QVBoxLayout(panel_a)
        panel_a_layout.setContentsMargins(6, 6, 6, 6)
        panel_a_layout.setSpacing(4)

        self._video_widget = QWidget()
        self._video_widget.setStyleSheet("background-color: black")
        self._video_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._video_widget.customContextMenuRequested.connect(self._on_video_context_menu)
        self._video_widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._video_widget.installEventFilter(self)
        panel_a_layout.addWidget(self._video_widget, stretch=1)

        self._player = VideoPlayer(self._video_widget)

        self._time_label = QLabel("00:00 / 00:00")
        self._time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel_a_layout.addWidget(self._time_label)

        self._slider = SeekSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, 0)
        panel_a_layout.addWidget(self._slider)

        # --- single controls row ---
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)

        self._btn_open = QPushButton("Open")
        ctrl_row.addWidget(self._btn_open)

        self._btn_play_pause = QPushButton("Play")
        self._btn_play_pause.setCheckable(True)
        ctrl_row.addWidget(self._btn_play_pause)

        ctrl_row.addSpacing(12)

        self._btn_mark_in = QPushButton("Mark In")
        ctrl_row.addWidget(self._btn_mark_in)

        self._btn_mark_out = QPushButton("Mark Out")
        ctrl_row.addWidget(self._btn_mark_out)

        self._btn_add_seg = QPushButton("Add Segment")
        self._btn_add_seg.setEnabled(False)
        ctrl_row.addWidget(self._btn_add_seg)

        ctrl_row.addSpacing(24)

        self._mark_label = QLabel("In: --:--    Out: --:--")
        ctrl_row.addWidget(self._mark_label)

        panel_a_layout.addLayout(ctrl_row)
        splitter.addWidget(panel_a)

        # ========================================
        # Panel B — cutting
        # ========================================
        panel_b = QWidget()
        panel_b_layout = QVBoxLayout(panel_b)
        panel_b_layout.setContentsMargins(6, 6, 6, 6)
        panel_b_layout.setSpacing(4)

        self._seg_list = QListWidget()
        panel_b_layout.addWidget(self._seg_list, stretch=1)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(4)
        self._btn_remove_seg = QPushButton("Remove")
        bottom_row.addWidget(self._btn_remove_seg)
        bottom_row.addStretch()
        self._btn_export = QPushButton("Export All (0)")
        self._btn_export.setObjectName("btn_export")
        self._btn_export.setEnabled(False)
        bottom_row.addWidget(self._btn_export)
        panel_b_layout.addLayout(bottom_row)

        splitter.addWidget(panel_b)

        # Give panel A most of the space initially, panel B just enough
        splitter.setSizes([420, 180])

        # --- status ---
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready")

        # --- state ---
        self._current_file = ""
        self._mark_in_time = None   # float or None
        self._mark_out_time = None  # float or None
        self._segments: list[tuple[float, float]] = []  # (start, end) in seconds

        # --- connections ---
        self._player.position_changed.connect(self._on_position_changed)
        self._player.duration_changed.connect(self._on_duration_changed)
        self._player.loaded.connect(self._on_loaded)
        self._player.error_occurred.connect(self._on_player_error)
        self._slider.valueChanged.connect(self._on_slider_value_changed)
        self._slider.sliderPressed.connect(self._on_slider_pressed)
        self._slider.sliderReleased.connect(self._on_slider_released)
        self._btn_play_pause.clicked.connect(self._on_play_pause)
        self._btn_open.clicked.connect(self._on_open)
        self._btn_mark_in.clicked.connect(self._on_mark_in)
        self._btn_mark_out.clicked.connect(self._on_mark_out)
        self._btn_add_seg.clicked.connect(self._on_add_segment)
        self._btn_remove_seg.clicked.connect(self._on_remove_segment)
        self._btn_export.clicked.connect(self._on_export)
        self._seg_list.currentRowChanged.connect(self._on_segment_selected)

        self._dragging = False

    def _on_play_pause(self):
        if self._btn_play_pause.isChecked():
            self._btn_play_pause.setText("Pause")
            self._player.play()
        else:
            self._btn_play_pause.setText("Play")
            self._player.pause()

    def _on_loaded(self):
        self._btn_play_pause.setChecked(True)
        self._btn_play_pause.setText("Pause")

    def _on_video_context_menu(self, pos):
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        current = self._player.speed()
        speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
        for s in speeds:
            label = f"{s}x" if s != 1.0 else "1x (normal)"
            action = menu.addAction(label)
            action.setData(s)
            action.setCheckable(True)
            if abs(s - current) < 0.01:
                action.setChecked(True)
        action = menu.exec(self._video_widget.mapToGlobal(pos))
        if action and action.data() is not None:
            self._player.set_speed(action.data())

    def eventFilter(self, obj, event):
        from PyQt6.QtCore import QEvent
        if obj is self._video_widget and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Left:
                pos = self._player.position()
                self._player.seek(max(0, pos - 10))
                return True
            elif event.key() == Qt.Key.Key_Right:
                pos = self._player.position()
                self._player.seek(pos + 10)
                return True
            elif event.key() == Qt.Key.Key_Space:
                self._btn_play_pause.click()
                return True
        return super().eventFilter(obj, event)

    def _on_open(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Video",
            "",
            "Videos (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm);;All Files (*.*)",
        )
        if path:
            self._current_file = path
            self._segments.clear()
            self._mark_in_time = None
            self._mark_out_time = None
            self._update_mark_label()
            self._update_segment_list()
            self._player.load(path)
            self._status.showMessage(f"Loaded: {path}")

    def _on_position_changed(self, seconds: float):
        if not self._dragging:
            total = self._player.duration()
            self._slider.blockSignals(True)
            self._slider.setValue(int(seconds))
            self._slider.blockSignals(False)
            self._time_label.setText(
                f"{_fmt_time(seconds)} / {_fmt_time(total)}"
            )

    def _on_duration_changed(self, seconds: float):
        self._slider.setRange(0, int(seconds))

    def _on_slider_value_changed(self, value: int):
        self._player.seek(value)
        if self._dragging:
            total = self._player.duration()
            self._time_label.setText(
                f"{_fmt_time(value)} / {_fmt_time(total)}"
            )

    def _on_slider_pressed(self):
        self._dragging = True

    def _on_slider_released(self):
        self._dragging = False
        self._player.seek(self._slider.value())

    def _on_player_error(self, message: str):
        self._status.showMessage(f"Error: {message}")

    # --- mark & cut ---

    def _on_mark_in(self):
        pos = self._player.position()
        if pos is not None:
            self._mark_in_time = pos
            self._update_mark_label()

    def _on_mark_out(self):
        pos = self._player.position()
        if pos is not None:
            self._mark_out_time = pos
            self._update_mark_label()
            self._btn_add_seg.setEnabled(
                self._mark_in_time is not None
                and self._mark_out_time is not None
                and self._mark_out_time > self._mark_in_time
            )

    def _update_mark_label(self):
        inp = _fmt_time(self._mark_in_time) if self._mark_in_time is not None else "--:--"
        out = _fmt_time(self._mark_out_time) if self._mark_out_time is not None else "--:--"
        self._mark_label.setText(f"In: {inp}    Out: {out}")

    def _on_add_segment(self):
        if self._mark_in_time is None or self._mark_out_time is None:
            return
        if self._mark_out_time <= self._mark_in_time:
            return
        self._segments.append((self._mark_in_time, self._mark_out_time))
        self._mark_in_time = None
        self._mark_out_time = None
        self._update_mark_label()
        self._btn_add_seg.setEnabled(False)
        self._update_segment_list()

    def _on_remove_segment(self):
        row = self._seg_list.currentRow()
        if 0 <= row < len(self._segments):
            del self._segments[row]
            self._update_segment_list()

    def _on_segment_selected(self, row: int):
        self._slider.set_selected(row)
        if 0 <= row < len(self._segments):
            self._player.seek(self._segments[row][0])
            self._player.play()

    def _update_segment_list(self):
        self._seg_list.clear()
        for i, (start, end) in enumerate(self._segments, 1):
            self._seg_list.addItem(
                f"#{i}  {_fmt_time(start)} → {_fmt_time(end)}  ({_fmt_time(end - start)})"
            )
        count = len(self._segments)
        self._btn_export.setText(f"Export All ({count} segments)")
        self._btn_export.setEnabled(count > 0)
        self._slider.set_segments(self._segments, self._seg_list.currentRow())

    def _on_export(self):
        if not self._current_file or not self._segments:
            return

        import os
        # Default output dir = same folder as the source video
        src_dir = os.path.dirname(self._current_file)
        out_dir = QFileDialog.getExistingDirectory(
            self, "Choose Output Folder", src_dir,
        )
        if not out_dir:
            return  # user cancelled

        base = os.path.splitext(os.path.basename(self._current_file))[0]
        self._btn_export.setEnabled(False)
        self._status.showMessage("Exporting...")

        for i, (start, end) in enumerate(self._segments, 1):
            out_path = os.path.join(out_dir, f"{base}_seg{i}.mp4")
            duration = end - start
            success, msg = cut_video(self._current_file, start, duration, out_path)
            if not success:
                self._status.showMessage(msg)
                self._btn_export.setEnabled(True)
                return
            self._status.showMessage(f"[{i}/{len(self._segments)}] {msg}")

        self._status.showMessage(
            f"Done: {len(self._segments)} segment(s) exported"
        )
        self._btn_export.setEnabled(True)
