from dataclasses import dataclass, field
import os
import subprocess
import sys as _sys

from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSizePolicy,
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


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class VideoData:
    """Per-video editing state."""
    file_path: str
    segments: list[tuple[float, float]] = field(default_factory=list)
    mark_in_time: float | None = None
    mark_out_time: float | None = None


# ---------------------------------------------------------------------------
# Thumbnail extraction (FFmpeg)
# ---------------------------------------------------------------------------


def _ffmpeg_exe() -> str:
    """Return path to bundled ffmpeg or system fallback."""
    if getattr(_sys, "frozen", False):
        bundled = os.path.join(os.path.dirname(_sys.executable), "ffmpeg.exe")
        if os.path.exists(bundled):
            return bundled
    return "ffmpeg"


def _extract_thumbnail(file_path: str, width: int = 128, height: int = 72) -> QPixmap | None:
    """Extract one frame at ~2s into *file_path*, returned as a QPixmap."""
    try:
        result = subprocess.run(
            [
                _ffmpeg_exe(),
                "-ss", "2",
                "-i", file_path,
                "-vframes", "1",
                "-f", "image2pipe",
                "-vcodec", "png",
                "-loglevel", "error",
                "-",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        if result.returncode == 0 and result.stdout:
            pixmap = QPixmap()
            pixmap.loadFromData(result.stdout)
            if not pixmap.isNull():
                return pixmap.scaled(
                    width, height,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Video list sidebar
# ---------------------------------------------------------------------------


class VideoListItem(QWidget):
    """Single video entry in the sidebar list."""

    clicked = pyqtSignal()

    def __init__(self, file_path: str, parent=None):
        super().__init__(parent)
        self.setObjectName("VideoItem")
        self._file_path = file_path
        self._has_cuts = False
        self._selected = False
        self._segment_count = 0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(56)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)

        # --- cut indicator bar (left edge) ---
        self._cut_bar = QWidget()
        self._cut_bar.setFixedWidth(4)
        self._cut_bar.setStyleSheet("background: transparent; border-radius: 2px;")
        layout.addWidget(self._cut_bar)

        # --- thumbnail placeholder ---
        ext = os.path.splitext(file_path)[1].lstrip(".").upper()[:4]
        self._thumb = QLabel()
        self._thumb.setFixedSize(64, 36)
        self._thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb.setStyleSheet(
            "background: #1a1b26; border-radius: 3px; color: #7c3aed; "
            "font-size: 10px; font-weight: 700;"
        )
        self._thumb.setText(ext)
        layout.addWidget(self._thumb)

        # --- text column ---
        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        basename = os.path.basename(file_path)
        self._full_name = basename
        self._name_label = QLabel(basename)
        self._name_label.setStyleSheet("color: #c0caf5; font-weight: 600; background: transparent;")
        self._name_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        # Elide long filenames — available width ≈ sidebar (220) − left/right
        # margins (8) − cut bar (3) − spacing (8) − thumb (64) − spacing (8) ≈ 125 px
        fm = self._name_label.fontMetrics()
        self._name_label.setText(fm.elidedText(basename, Qt.TextElideMode.ElideMiddle, 125))
        text_col.addWidget(self._name_label)

        self._status_label = QLabel("No cuts")
        self._status_label.setStyleSheet("color: #565f89; font-size: 11px; background: transparent;")
        text_col.addWidget(self._status_label)

        layout.addLayout(text_col, stretch=1)

    def file_path(self) -> str:
        return self._file_path

    def set_thumbnail(self, pixmap: QPixmap):
        self._thumb.setPixmap(pixmap)

    def set_name_elided(self, avail_width: int):
        fm = self._name_label.fontMetrics()
        self._name_label.setText(
            fm.elidedText(self._full_name, Qt.TextElideMode.ElideMiddle, max(avail_width, 30))
        )

    def set_has_cuts(self, count: int):
        self._has_cuts = count > 0
        self._segment_count = count
        self._apply_style()

    def set_selected(self, selected: bool):
        self._selected = selected
        self._apply_style()

    def _apply_style(self):
        """Single point of truth for all per-item widget styling."""
        sel = self._selected
        has = self._has_cuts

        # QSS properties (background tint via stylesheet)
        self.setProperty("selected", str(sel).lower())
        self.setProperty("hasCuts", str(has).lower())
        self.style().unpolish(self)
        self.style().polish(self)

        # Status text
        if has:
            n = self._segment_count
            self._status_label.setText(f"{n} segment{'s' if n > 1 else ''}")
        else:
            self._status_label.setText("No cuts")

        if sel:
            self._name_label.setStyleSheet(
                "color: #ffffff; font-weight: 700; background: transparent;"
            )
            self._cut_bar.setStyleSheet(
                "background: #ffffff; border-radius: 2px;" if has
                else "background: transparent; border-radius: 1px;"
            )
            self._status_label.setStyleSheet(
                f"color: {'#fed7aa' if has else '#fdba74'}; font-size: 11px; background: transparent;"
            )
        else:
            self._name_label.setStyleSheet(
                "color: #c0caf5; font-weight: 600; background: transparent;"
            )
            self._cut_bar.setStyleSheet(
                "background: #a78bfa; border-radius: 2px;" if has
                else "background: transparent; border-radius: 1px;"
            )
            self._status_label.setStyleSheet(
                f"color: {'#a78bfa' if has else '#565f89'}; font-size: 11px; background: transparent;"
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class VideoListPanel(QWidget):
    """Sidebar panel: Add/Remove buttons + scrollable video list."""

    video_selected = pyqtSignal(int)   # index
    video_removed = pyqtSignal(int)    # index

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(0)       # collapsible to left edge via splitter

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 6, 4, 6)
        layout.setSpacing(4)

        # --- button row ---
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        self._btn_add = QPushButton("+ Add")
        self._btn_add.setToolTip("Add one or more videos (Ctrl+O)")
        btn_row.addWidget(self._btn_add)
        self._btn_remove = QPushButton("− Remove")
        self._btn_remove.setToolTip("Remove selected video from the list")
        self._btn_remove.setEnabled(False)
        btn_row.addWidget(self._btn_remove)
        layout.addLayout(btn_row)

        # --- list ---
        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget {
                background: #1a1b26;
                border: none;
                outline: none;
            }
            QListWidget::item {
                background: transparent;
                border: none;
                padding: 0;
                margin: 0;
            }
        """)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setSpacing(0)
        layout.addWidget(self._list, stretch=1)

        # --- signals ---
        self._btn_add.clicked.connect(self._on_add)
        self._btn_remove.clicked.connect(self._on_remove)

        self._items: list[VideoListItem] = []
        self._selected_index = -1

    def _on_add(self):
        # Handled externally — just a signal passthrough for now;
        # MainWindow connects directly.
        pass

    def _on_remove(self):
        if 0 <= self._selected_index < len(self._items):
            self.video_removed.emit(self._selected_index)

    # --- layout helpers ---

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_labels()

    def _refresh_labels(self):
        """Re-elide every item's filename to fit current sidebar width."""
        if not self._items:
            return
        # available text width ≈ item width − thumb(64) − cut_bar(3)
        # − spacing(8+8) − container margins(4+4)
        item_w = self._items[0].width()
        avail = max(item_w - 91, 30)
        for item in self._items:
            item.set_name_elided(avail)

    def _load_thumbnail(self, index: int, file_path: str):
        """Extract thumbnail in background and set it on the item widget."""
        if index < 0 or index >= len(self._items):
            return
        pixmap = _extract_thumbnail(file_path, 128, 72)
        if pixmap and index < len(self._items):
            self._items[index].set_thumbnail(pixmap)

    def add_button(self) -> QPushButton:
        return self._btn_add

    def remove_button(self) -> QPushButton:
        return self._btn_remove

    def add_video(self, file_path: str):
        item_widget = VideoListItem(file_path)
        idx = len(self._items)          # capture *before* append
        item_widget.clicked.connect(lambda: self._on_item_clicked(idx))

        list_item = QListWidgetItem()
        list_item.setSizeHint(item_widget.sizeHint())
        self._list.addItem(list_item)
        self._list.setItemWidget(list_item, item_widget)

        self._items.append(item_widget)

        # Schedule thumbnail extraction (non-blocking)
        QTimer.singleShot(80, lambda: self._load_thumbnail(idx, file_path))

        # Auto-select first video
        if len(self._items) == 1:
            self._select_row(0)

    def remove_video(self, index: int):
        """Remove video at index. Returns True if selection changed."""
        if not (0 <= index < len(self._items)):
            return False

        was_selected = (index == self._selected_index)
        self._list.takeItem(index)
        self._items.pop(index)

        # Re-bind click signals with updated indices
        for i, item in enumerate(self._items):
            item.clicked.disconnect()
            item.clicked.connect(lambda idx=i: self._on_item_clicked(idx))

        if not self._items:
            self._selected_index = -1
            self._btn_remove.setEnabled(False)
            return was_selected

        # Adjust selection
        new_idx = min(index, len(self._items) - 1)
        self._select_row(new_idx)
        return was_selected

    def update_item_state(self, index: int, has_cuts_count: int):
        if 0 <= index < len(self._items):
            self._items[index].set_has_cuts(has_cuts_count)

    def _on_item_clicked(self, index: int):
        self._select_row(index)
        self.video_selected.emit(index)

    def _select_row(self, index: int):
        # Deselect previous
        if 0 <= self._selected_index < len(self._items):
            self._items[self._selected_index].set_selected(False)
        # Select new
        self._items[index].set_selected(True)
        self._list.setCurrentRow(index)
        self._selected_index = index
        self._btn_remove.setEnabled(True)

    def selected_index(self) -> int:
        return self._selected_index

    def count(self) -> int:
        return len(self._items)


class GripHandle(QSplitterHandle):
    """Handle that paints grip dots so the splitter is discoverable."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        w = self.width()
        h = self.height()

        if self.orientation() == Qt.Orientation.Vertical:
            cx = w // 2
            gap = 4
            y1 = h // 2 - gap
            y2 = h // 2
            y3 = h // 2 + gap
            painter.setPen(QColor(234, 146, 90))
            for y in (y1, y2, y3):
                painter.drawPoint(cx, y)
                painter.drawPoint(cx, y + 1)
        else:
            cy = h // 2
            gap = 4
            x1 = w // 2 - gap
            x2 = w // 2
            x3 = w // 2 + gap
            painter.setPen(QColor(234, 146, 90))
            for x in (x1, x2, x3):
                painter.drawPoint(x, cy)
                painter.drawPoint(x + 1, cy)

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
    width: 10px;
    height: 10px;
    margin: -2px 0;
    border-radius: 5px;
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
QSplitter::handle:horizontal {
    width: 4px;
}
QSplitter::handle:vertical {
    height: 4px;
}

/* ---- video list sidebar ---- */
QWidget#VideoItem {
    background-color: #2f3140;
    border-radius: 6px;
    padding: 4px;
    margin: 2px 4px;
}
QWidget#VideoItem[hasCuts="true"] {
    background-color: #272838;
}
QWidget#VideoItem[selected="true"] {
    background-color: #c2410c;
}
QWidget#VideoItem:hover[selected="false"] {
    background-color: #3b3d54;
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
    # ------------------------------------------------------------------
    # Per-video state properties — delegate to current VideoData
    # ------------------------------------------------------------------

    @property
    def _current_video(self) -> VideoData | None:
        if 0 <= self._current_video_index < len(self._videos):
            return self._videos[self._current_video_index]
        return None

    @property
    def _current_file(self) -> str:
        v = self._current_video
        return v.file_path if v else ""

    @property
    def _segments(self) -> list:
        v = self._current_video
        return v.segments if v else []

    @property
    def _mark_in_time(self) -> float | None:
        v = self._current_video
        return v.mark_in_time if v else None

    @_mark_in_time.setter
    def _mark_in_time(self, value: float | None):
        v = self._current_video
        if v:
            v.mark_in_time = value

    @property
    def _mark_out_time(self) -> float | None:
        v = self._current_video
        return v.mark_out_time if v else None

    @_mark_out_time.setter
    def _mark_out_time(self, value: float | None):
        v = self._current_video
        if v:
            v.mark_out_time = value

    # ------------------------------------------------------------------
    # Init
    # ------------------------------------------------------------------

    def __init__(self):
        super().__init__()
        self.setWindowTitle("QuickVideoCut")
        self.resize(1120, 650)
        self.setStyleSheet(_STYLESHEET)

        # -- horizontal splitter (sidebar | main) --
        h_splitter = GripSplitter(Qt.Orientation.Horizontal)
        h_splitter.setHandleWidth(4)
        h_splitter.setChildrenCollapsible(False)
        self.setCentralWidget(h_splitter)

        # -- left sidebar --
        self._video_panel = VideoListPanel()
        h_splitter.addWidget(self._video_panel)
        h_splitter.setCollapsible(0, True)   # sidebar can collapse to left

        # -- right area: vertical splitter (preview + segments) --
        right_splitter = GripSplitter(Qt.Orientation.Vertical)
        right_splitter.setHandleWidth(4)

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

        self._btn_add_video = QPushButton("Add Video")
        self._btn_add_video.setToolTip("Add one or more videos")
        ctrl_row.addWidget(self._btn_add_video)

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
        right_splitter.addWidget(panel_a)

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

        right_splitter.addWidget(panel_b)
        right_splitter.setSizes([420, 180])
        h_splitter.addWidget(right_splitter)
        h_splitter.setSizes([220, 900])
        h_splitter.setStretchFactor(0, 0)    # sidebar: fixed
        h_splitter.setStretchFactor(1, 1)    # main: stretches

        # --- status ---
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready — Add a video to begin")

        # --- multi-video state ---
        self._videos: list[VideoData] = []
        self._current_video_index: int = -1
        self._dragging = False

        # --- player signals ---
        self._player.position_changed.connect(self._on_position_changed)
        self._player.duration_changed.connect(self._on_duration_changed)
        self._player.loaded.connect(self._on_loaded)
        self._player.error_occurred.connect(self._on_player_error)

        # --- slider signals ---
        self._slider.valueChanged.connect(self._on_slider_value_changed)
        self._slider.sliderPressed.connect(self._on_slider_pressed)
        self._slider.sliderReleased.connect(self._on_slider_released)

        # --- control signals ---
        self._btn_add_video.clicked.connect(self._on_add_videos)
        self._btn_play_pause.clicked.connect(self._on_play_pause)
        self._btn_mark_in.clicked.connect(self._on_mark_in)
        self._btn_mark_out.clicked.connect(self._on_mark_out)
        self._btn_add_seg.clicked.connect(self._on_add_segment)
        self._btn_remove_seg.clicked.connect(self._on_remove_segment)
        self._btn_export.clicked.connect(self._on_export)
        self._seg_list.currentRowChanged.connect(self._on_segment_selected)

        # --- sidebar signals ---
        self._video_panel.add_button().clicked.connect(self._on_add_videos)
        self._video_panel.video_selected.connect(self._on_video_selected)
        self._video_panel.video_removed.connect(self._on_video_removed)

    # ------------------------------------------------------------------
    # Video list management
    # ------------------------------------------------------------------

    def _on_add_videos(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add Videos",
            "",
            "Videos (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm);;All Files (*.*)",
        )
        if not paths:
            return

        for path in paths:
            vd = VideoData(file_path=path)
            self._videos.append(vd)
            self._video_panel.add_video(path)

        # Auto-select first video added in this batch
        if self._current_video_index == -1 and self._videos:
            self._switch_to_video(0)

        n = len(paths)
        self._status.showMessage(
            f"Added {n} video{'s' if n > 1 else ''}, {self._video_panel.count()} total"
        )
        self._update_export_button()

    def _on_video_selected(self, index: int):
        if index == self._current_video_index:
            return
        self._switch_to_video(index)

    def _on_video_removed(self, index: int):
        if not (0 <= index < len(self._videos)):
            return

        removed_path = self._videos[index].file_path
        del self._videos[index]

        # Reset so _on_video_selected always triggers a proper switch
        self._current_video_index = -1
        self._video_panel.remove_video(index)

        if not self._videos:
            self._clear_ui()
            self._status.showMessage("All videos removed")
            return

        # If the panel's _select_row didn't trigger a switch (shouldn't happen
        # normally, but guard), do it manually
        if self._current_video_index == -1:
            new_idx = min(index, len(self._videos) - 1)
            self._switch_to_video(new_idx)

        self._status.showMessage(f"Removed: {os.path.basename(removed_path)}")
        self._update_export_button()

    def _switch_to_video(self, index: int):
        """Save current video state, then load and display the target video."""
        if index == self._current_video_index and self._current_video_index != -1:
            return
        if not (0 <= index < len(self._videos)):
            return

        self._current_video_index = index
        vd = self._videos[index]

        # Restore UI for this video
        self._update_mark_label()
        self._update_segment_list()
        self._player.load(vd.file_path)  # auto-plays; _on_loaded sets button
        self._status.showMessage(f"[{index + 1}/{len(self._videos)}]  {vd.file_path}")

    def _clear_ui(self):
        """Reset UI elements when no video is loaded."""
        self._seg_list.clear()
        self._mark_label.setText("In: --:--    Out: --:--")
        self._btn_add_seg.setEnabled(False)
        self._time_label.setText("00:00 / 00:00")
        self._slider.setRange(0, 0)
        self._slider.set_segments([])
        self._update_export_button()

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------

    def _on_play_pause(self):
        if self._current_video is None:
            return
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

    # ------------------------------------------------------------------
    # Mark & cut
    # ------------------------------------------------------------------

    def _on_mark_in(self):
        if self._current_video is None:
            return
        pos = self._player.position()
        if pos is not None:
            self._mark_in_time = pos
            self._update_mark_label()

    def _on_mark_out(self):
        if self._current_video is None:
            return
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
        if self._current_video is None:
            return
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
        if self._current_video is None:
            return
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
        self._slider.set_segments(self._segments, self._seg_list.currentRow())

        # Update video list item highlight
        seg_count = len(self._segments)
        if 0 <= self._current_video_index < self._video_panel.count():
            self._video_panel.update_item_state(self._current_video_index, seg_count)

        self._update_export_button()

    def _update_export_button(self):
        total_videos = sum(1 for v in self._videos if v.segments)
        total_segments = sum(len(v.segments) for v in self._videos)
        if total_videos == 0:
            self._btn_export.setText("Export All (0)")
            self._btn_export.setEnabled(False)
        else:
            self._btn_export.setText(
                f"Export All ({total_videos} videos, {total_segments} segments)"
            )
            self._btn_export.setEnabled(True)

    # ------------------------------------------------------------------
    # Export (multi-video)
    # ------------------------------------------------------------------

    def _on_export(self):
        # Collect all videos that have segments
        to_export = [(v, i) for i, v in enumerate(self._videos) if v.segments]
        if not to_export:
            self._status.showMessage("No segments to export")
            return

        # Choose output root directory
        first_dir = os.path.dirname(to_export[0][0].file_path)
        out_root = QFileDialog.getExistingDirectory(
            self, "Choose Output Folder", first_dir,
        )
        if not out_root:
            return

        self._btn_export.setEnabled(False)
        total_vids = len(to_export)
        total_segs = sum(len(v.segments) for v, _ in to_export)
        done_segs = 0

        for vid_idx, (vd, _) in enumerate(to_export, 1):
            base = os.path.splitext(os.path.basename(vd.file_path))[0]
            vid_out_dir = os.path.join(out_root, base)
            os.makedirs(vid_out_dir, exist_ok=True)

            for seg_idx, (start, end) in enumerate(vd.segments, 1):
                out_path = os.path.join(vid_out_dir, f"{base}_seg{seg_idx}.mp4")
                duration = end - start
                self._status.showMessage(
                    f"[Video {vid_idx}/{total_vids}] "
                    f"[Segment {seg_idx}/{len(vd.segments)}] "
                    f"Exporting..."
                )
                success, msg = cut_video(vd.file_path, start, duration, out_path)
                if not success:
                    self._status.showMessage(msg)
                    self._btn_export.setEnabled(True)
                    return
                done_segs += 1

        self._status.showMessage(
            f"Done: {done_segs} segment(s) from {total_vids} video(s) exported"
        )
        self._btn_export.setEnabled(True)
