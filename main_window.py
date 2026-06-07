from dataclasses import dataclass, field
import os
from time import time

from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStatusBar,
    QStyle,
    QStyleOptionComboBox,
    QStyleOptionSlider,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from PyQt6.QtWidgets import QSplitterHandle  # noqa: E402

from cutter import cut_video
from video_player import VideoPlayer
from logger import get as _log


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class VideoData:
    """Per-video editing state.  All times in milliseconds."""
    file_path: str
    segments: list[tuple[int, int]] = field(default_factory=list)
    mark_in_time: int | None = None
    mark_out_time: int | None = None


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

        # --- text column ---
        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        basename = os.path.basename(file_path)
        self._full_name = basename
        self._name_label = QLabel(basename)
        self._name_label.setStyleSheet("color: #c0caf5; font-weight: 600; background: transparent;")
        self._name_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        fm = self._name_label.fontMetrics()
        self._name_label.setText(fm.elidedText(basename, Qt.TextElideMode.ElideMiddle, 180))
        text_col.addWidget(self._name_label)

        self._status_label = QLabel("No cuts")
        self._status_label.setStyleSheet("color: #565f89; font-size: 11px; background: transparent;")
        text_col.addWidget(self._status_label)

        layout.addLayout(text_col, stretch=1)

    def file_path(self) -> str:
        return self._file_path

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


class _ShortTextDelegate(QStyledItemDelegate):
    """Delegate that shows short text (UserRole+1) in the combo display,
    while the full detail text appears in the dropdown."""

    def paint(self, painter, option, index):
        short = index.data(Qt.ItemDataRole.UserRole + 1)
        if short and isinstance(option, QStyleOptionComboBox):
            option.currentText = short
        super().paint(painter, option, index)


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
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
                margin: 0;
            }
            QScrollBar::handle:vertical {
                background: #6b7294;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #8b92b5;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setSpacing(0)
        layout.addWidget(self._list, stretch=1)

        # --- signals ---
        self._btn_remove.clicked.connect(self._on_remove)

        self._items: list[VideoListItem] = []
        self._selected_index = -1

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
        # available text width ≈ item width − cut_bar(4) − margins(8)
        item_w = self._items[0].width()
        avail = max(item_w - 27, 30)
        for item in self._items:
            item.set_name_elided(avail)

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

        # Auto-select first video
        if len(self._items) == 1:
            self._select_row(0)

    def remove_video(self, index: int):
        """Remove video at index."""
        if not (0 <= index < len(self._items)):
            return

        self._list.takeItem(index)
        self._items.pop(index)

        # Re-bind click signals with updated indices
        for i, item in enumerate(self._items):
            item.clicked.disconnect()
            item.clicked.connect(lambda idx=i: self._on_item_clicked(idx))

        if not self._items:
            self._selected_index = -1
            self._btn_remove.setEnabled(False)
            return

        # Adjust selection
        new_idx = min(index, len(self._items) - 1)
        self._select_row(new_idx)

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
    """Slider with click-to-seek + segment region overlay + mark-in line."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._segments: list[tuple[int, int]] = []
        self._selected_index = -1
        self._mark_in_pos: int | None = None
        self._mark_out_pos: int | None = None

    def set_segments(self, segments: list[tuple[int, int]], selected: int = -1):
        self._segments = segments
        self._selected_index = selected
        self.update()

    def set_selected(self, index: int):
        self._selected_index = index
        self.update()

    def set_mark_in_line(self, pos: int | None):
        self._mark_in_pos = pos
        self.update()

    def set_mark_out_line(self, pos: int | None):
        self._mark_out_pos = pos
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
        if self.maximum() <= 0:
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

        # Draw segment rectangles
        for i, (start, end) in enumerate(self._segments):
            x1 = groove_x + int(start / total * groove_w)
            x2 = groove_x + int(end / total * groove_w)
            if x2 <= x1:
                x2 = x1 + 2

            if i == self._selected_index:
                fill = QColor(194, 65, 12, 180)
                border = QColor(234, 146, 90, 220)
            else:
                fill = QColor(194, 65, 12, 70)
                border = QColor(194, 65, 12, 100)

            painter.fillRect(x1, region_y, x2 - x1, region_h, fill)
            painter.setPen(border)
            painter.drawRect(x1, region_y, x2 - x1, region_h)

        # Draw mark-in line (orange, before segment is formed)
        if self._mark_in_pos is not None and self._mark_in_pos >= 0:
            x = groove_x + int(self._mark_in_pos / total * groove_w)
            painter.setPen(QColor(234, 146, 90, 220))
            painter.drawLine(x, region_y, x, region_y + region_h)
            painter.drawLine(x + 1, region_y, x + 1, region_y + region_h)

        # Draw mark-out line (purple, only when no mark-in to pair with)
        if self._mark_out_pos is not None and self._mark_out_pos >= 0:
            x = groove_x + int(self._mark_out_pos / total * groove_w)
            painter.setPen(QColor(124, 58, 237, 220))
            painter.drawLine(x, region_y, x, region_y + region_h)
            painter.drawLine(x + 1, region_y, x + 1, region_y + region_h)

        painter.end()


def _fmt_time(ms: int) -> str:
    """Format milliseconds to MM:SS.mmm or HH:MM:SS.mmm."""
    if ms < 0:
        ms = 0
    total_s = ms // 1000
    millis = ms % 1000
    h = total_s // 3600
    m = (total_s % 3600) // 60
    s = total_s % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}.{millis:03d}"
    return f"{m:02d}:{s:02d}.{millis:03d}"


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

/* ---- mark buttons ---- */
QPushButton#btn_mark_in {
    background-color: #c2410c;
    color: #ffffff;
    border: none;
    font-weight: 600;
}
QPushButton#btn_mark_in:hover {
    background-color: #ea925a;
}
QPushButton#btn_mark_out {
    background-color: #7c3aed;
    color: #ffffff;
    border: none;
    font-weight: 600;
}
QPushButton#btn_mark_out:hover {
    background-color: #9461f7;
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
    background: transparent;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #6b7294;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #8b92b5;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


class ExportWorker(QThread):
    """Run FFmpeg export in background; emit progress so UI stays live."""
    progress = pyqtSignal(int, int, str)   # done, total, current file basename
    finished = pyqtSignal(int, list)       # segments exported, list of output paths
    error = pyqtSignal(str)               # error message
    cancelled = pyqtSignal()              # user cancelled

    def __init__(self, to_export: list[VideoData], out_root: str):
        super().__init__()
        self._to_export = to_export
        self._out_root = out_root
        self._cancelled = False
        self._exported: list[str] = []

    def cancel(self):
        self._cancelled = True

    def run(self):
        total_segs = sum(len(v.segments) for v in self._to_export)
        done = 0
        for vd in self._to_export:
            base = os.path.splitext(os.path.basename(vd.file_path))[0]
            vid_out = os.path.join(self._out_root, base)
            os.makedirs(vid_out, exist_ok=True)

            for seg_idx, (start, end) in enumerate(vd.segments, 1):
                if self._cancelled:
                    self._cleanup()
                    self.cancelled.emit()
                    return
                out_path = os.path.join(vid_out, f"{base}_seg{seg_idx}.mp4")
                self.progress.emit(done, total_segs, os.path.basename(vd.file_path))
                success, msg = cut_video(vd.file_path, start / 1000.0,
                                         (end - start) / 1000.0, out_path)
                if not success:
                    self.error.emit(msg)
                    return
                self._exported.append(out_path)
                done += 1
                self.progress.emit(done, total_segs, os.path.basename(vd.file_path))

        self.finished.emit(done, self._exported)

    def _cleanup(self):
        for p in self._exported:
            try:
                os.remove(p)
            except OSError:
                pass
        # Remove empty subdirs
        for vd in self._to_export:
            base = os.path.splitext(os.path.basename(vd.file_path))[0]
            d = os.path.join(self._out_root, base)
            try:
                os.rmdir(d)
            except OSError:
                pass


class ExportDialog(QDialog):
    """Modal progress dialog shown during export."""

    def __init__(self, total_segments: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Exporting…")
        self.setFixedSize(420, 160)
        self.setWindowFlags(
            self.windowFlags()
            & ~Qt.WindowType.WindowContextHelpButtonHint
            & ~Qt.WindowType.WindowCloseButtonHint
        )
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        self._label = QLabel(f"Exporting 0 / {total_segments} segments…")
        layout.addWidget(self._label)

        self._bar = QProgressBar()
        self._bar.setRange(0, total_segments)
        layout.addWidget(self._bar)

        self._time_label = QLabel("Elapsed: --:--")
        layout.addWidget(self._time_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._btn_cancel = QPushButton("Cancel")
        self._btn_cancel.clicked.connect(self._on_cancel)
        btn_row.addWidget(self._btn_cancel)
        layout.addLayout(btn_row)

        self._start = time()
        self._worker: ExportWorker | None = None
        self._confirmed_cancel = False

    def set_worker(self, worker: ExportWorker):
        self._worker = worker

    def update_progress(self, done: int, total: int, filename: str):
        self._label.setText(f"[{done}/{total}]  {filename}")
        self._bar.setValue(done)
        elapsed = time() - self._start
        self._time_label.setText(f"Elapsed: {_fmt_time(round(elapsed * 1000))}")

    def _on_cancel(self):
        if self._confirmed_cancel:
            return
        reply = QMessageBox.question(
            self, "Cancel Export",
            "Cancel and delete already-exported files?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._confirmed_cancel = True
            self._btn_cancel.setEnabled(False)
            self._label.setText("Cancelling…")
            if self._worker:
                self._worker.cancel()

    @staticmethod
    def run_export(to_export: list[VideoData], out_root: str,
                   parent=None) -> tuple[int, str]:
        """Blocking convenience: show dialog, run worker, return (count, status)."""
        total_segs = sum(len(v.segments) for v in to_export)
        dlg = ExportDialog(total_segs, parent)
        worker = ExportWorker(to_export, out_root)
        dlg.set_worker(worker)
        worker.progress.connect(dlg.update_progress)
        worker.finished.connect(lambda done, _paths: dlg.accept())
        worker.error.connect(lambda msg: dlg.reject())
        worker.cancelled.connect(dlg.reject)
        worker.start()
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return worker._exported.__len__(), "OK"
        return 0, "Cancelled"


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
    def _segments(self) -> list:
        v = self._current_video
        return v.segments if v else []

    @property
    def _mark_in_time(self) -> int | None:
        v = self._current_video
        return v.mark_in_time if v else None

    @_mark_in_time.setter
    def _mark_in_time(self, value: int | None):
        v = self._current_video
        if v:
            v.mark_in_time = value

    @property
    def _mark_out_time(self) -> int | None:
        v = self._current_video
        return v.mark_out_time if v else None

    @_mark_out_time.setter
    def _mark_out_time(self, value: int | None):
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
        self.setAcceptDrops(True)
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

        self._time_label = QLabel("00:00.000 / 00:00.000")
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
        self._btn_mark_in.setObjectName("btn_mark_in")
        ctrl_row.addWidget(self._btn_mark_in)

        self._btn_mark_out = QPushButton("Mark Out")
        self._btn_mark_out.setObjectName("btn_mark_out")
        ctrl_row.addWidget(self._btn_mark_out)

        ctrl_row.addSpacing(24)

        self._mark_label = QLabel("In: --:--.---    Out: --:--.---")
        ctrl_row.addWidget(self._mark_label)

        ctrl_row.addStretch()

        self._audio_combo = QComboBox()
        self._audio_combo.setVisible(False)
        self._audio_combo.setToolTip("Audio track")
        self._audio_combo.setMinimumWidth(160)
        self._audio_combo.setItemDelegate(_ShortTextDelegate(self._audio_combo))
        ctrl_row.addWidget(self._audio_combo)

        self._btn_settings = QPushButton("Settings")
        self._btn_settings.setToolTip("Settings")
        self._btn_settings.clicked.connect(self._on_settings)
        ctrl_row.addWidget(self._btn_settings)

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
        self._seg_preview: tuple[int, int] | None = None  # active segment preview range (ms)

        # --- player signals ---
        self._player.position_changed.connect(self._on_position_changed)
        self._player.duration_changed.connect(self._on_duration_changed)
        self._player.loaded.connect(self._on_loaded)
        self._player.tracks_loaded.connect(self._on_tracks_loaded)
        self._player.error_occurred.connect(self._on_player_error)

        # --- slider signals ---
        self._slider.valueChanged.connect(self._on_slider_value_changed)
        self._slider.sliderPressed.connect(self._on_slider_pressed)
        self._slider.sliderReleased.connect(self._on_slider_released)

        # --- control signals ---
        self._btn_add_video.clicked.connect(self._on_add_videos)
        self._btn_play_pause.clicked.connect(self._on_play_pause)
        self._audio_combo.currentIndexChanged.connect(self._on_audio_track_changed)
        self._btn_mark_in.clicked.connect(self._on_mark_in)
        self._btn_mark_out.clicked.connect(self._on_mark_out)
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

    _VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
                   ".m3u8", ".m3u", ".ts", ".m2ts", ".mts"}

    def _on_add_videos(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add Videos",
            "",
            "Videos (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm *.m3u8 *.m3u *.ts *.m2ts *.mts);;All Files (*.*)",
        )
        if paths:
            self._add_video_paths(paths)

    def _add_video_paths(self, paths: list[str]):
        for i, path in enumerate(paths):
            vd = VideoData(file_path=path)
            self._videos.append(vd)
            self._video_panel.add_video(path)
            if i % 5 == 4:
                QApplication.processEvents()

        if self._current_video_index == -1 and self._videos:
            self._switch_to_video(0)

        n = len(paths)
        _log("ui").info("added %d video(s), %d total", n, self._video_panel.count())
        self._status.showMessage(
            f"Added {n} video{'s' if n > 1 else ''}, {self._video_panel.count()} total"
        )
        self._update_export_button()

    # --- drag & drop ---

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = []
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if os.path.isdir(p):
                for root, _, files in os.walk(p):
                    for f in files:
                        if os.path.splitext(f)[1].lower() in self._VIDEO_EXTS:
                            paths.append(os.path.join(root, f))
            elif os.path.splitext(p)[1].lower() in self._VIDEO_EXTS:
                paths.append(p)
        if paths:
            self._add_video_paths(paths)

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

        _log("ui").info("removed video: %s", os.path.basename(removed_path))
        self._status.showMessage(f"Removed: {os.path.basename(removed_path)}")
        self._update_export_button()

    def _switch_to_video(self, index: int):
        """Save current video state, then load and display the target video."""
        if index == self._current_video_index and self._current_video_index != -1:
            return
        if not (0 <= index < len(self._videos)):
            return

        self._current_video_index = index
        self._seg_preview = None
        self._audio_combo.clear()
        self._audio_combo.setVisible(False)
        vd = self._videos[index]

        # Button synced before load (load auto-plays)
        self._btn_play_pause.setChecked(True)
        self._btn_play_pause.setText("Pause")

        # Restore UI for this video
        self._slider.set_mark_in_line(vd.mark_in_time)
        self._slider.set_mark_out_line(vd.mark_out_time)
        self._update_mark_label()
        self._update_segment_list()
        _log("ui").debug("switch to video %d/%d: %s", index + 1, len(self._videos), vd.file_path)
        self._player.load(vd.file_path)  # auto-plays; _on_loaded sets button
        self._status.showMessage(f"[{index + 1}/{len(self._videos)}]  {vd.file_path}")

    def _clear_ui(self):
        """Reset UI elements when no video is loaded."""
        self._seg_preview = None
        self._seg_list.clear()
        self._mark_label.setText("In: --:--.---    Out: --:--.---")
        self._time_label.setText("00:00.000 / 00:00.000")
        self._slider.setRange(0, 0)
        self._slider.set_segments([])
        self._slider.set_mark_in_line(None)
        self._slider.set_mark_out_line(None)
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
            self._seg_preview = None  # manual pause exits preview

    def _on_loaded(self):
        self._btn_play_pause.setChecked(True)
        self._btn_play_pause.setText("Pause")

    def _on_tracks_loaded(self):
        tracks = self._player.audio_tracks()
        self._audio_combo.blockSignals(True)
        self._audio_combo.clear()
        for t in tracks:
            short = f"Track {t['id']}"
            label = t["lang"] or t["title"]
            if label:
                short += f" · {label}"
            detail = short
            if t["codec"]:
                detail += f" · {t['codec'].upper()}"
            if t["samplerate"]:
                sr = t["samplerate"]
                detail += f" · {sr // 1000}kHz" if isinstance(sr, int) and sr >= 1000 else f" · {sr}Hz"
            self._audio_combo.addItem(detail, t["id"])
            self._audio_combo.setItemData(self._audio_combo.count() - 1, short, Qt.ItemDataRole.UserRole + 1)
        self._audio_combo.setVisible(len(tracks) > 1)
        if tracks:
            self._audio_combo.setCurrentIndex(0)
        self._audio_combo.blockSignals(False)

    def _on_audio_track_changed(self, index: int):
        if index < 0:
            return
        aid = self._audio_combo.itemData(index)
        if aid is not None:
            self._player.set_audio_track(aid)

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
                self._player.seek(max(0.0, pos - 10.0))
                return True
            elif event.key() == Qt.Key.Key_Right:
                pos = self._player.position()
                self._player.seek(pos + 10.0)
                return True
            elif event.key() == Qt.Key.Key_Space:
                self._btn_play_pause.click()
                return True
        return super().eventFilter(obj, event)

    def _on_position_changed(self, seconds: float):
        ms = round(seconds * 1000)
        total_ms = round(self._player.duration() * 1000)

        if self._seg_preview and ms >= self._seg_preview[1]:
            self._player.pause()
            self._seg_preview = None
            self._btn_play_pause.setChecked(False)
            self._btn_play_pause.setText("Play")

        if not self._dragging:
            self._slider.blockSignals(True)
            self._slider.setValue(ms)
            self._slider.blockSignals(False)
            self._time_label.setText(
                f"{_fmt_time(ms)} / {_fmt_time(total_ms)}"
            )

    def _on_duration_changed(self, seconds: float):
        self._slider.setRange(0, round(seconds * 1000))

    def _on_slider_value_changed(self, value: int):
        self._player.seek(value / 1000.0)
        self._player.play()
        self._btn_play_pause.setChecked(True)
        self._btn_play_pause.setText("Pause")
        if self._dragging:
            total_ms = round(self._player.duration() * 1000)
            self._time_label.setText(
                f"{_fmt_time(value)} / {_fmt_time(total_ms)}"
            )

    def _on_slider_pressed(self):
        self._dragging = True
        self._seg_preview = None  # manual seek exits preview

    def _on_slider_released(self):
        self._dragging = False
        self._player.seek(self._slider.value() / 1000.0)
        self._player.play()
        self._btn_play_pause.setChecked(True)
        self._btn_play_pause.setText("Pause")

    def _on_player_error(self, message: str):
        self._status.showMessage(f"Error: {message}")

    def _on_settings(self):
        from PyQt6.QtWidgets import QMenu

        import logger
        menu = QMenu(self)

        # --- Log Level ---
        log_menu = menu.addMenu("Log Level")
        current = logger.current_level()
        for lv in logger.levels():
            action = log_menu.addAction(lv)
            action.setCheckable(True)
            if lv == current:
                action.setChecked(True)
            action.triggered.connect(lambda checked, l=lv: self._set_log_level(l))

        menu.exec(self._btn_settings.mapToGlobal(
            self._btn_settings.rect().bottomLeft()))

    def _set_log_level(self, level: str):
        import logger
        logger.set_level(level)

    # ------------------------------------------------------------------
    # Mark & cut
    # ------------------------------------------------------------------

    def _on_mark_in(self):
        if self._current_video is None:
            return
        self._seg_preview = None
        pos = self._player.position()
        if pos is not None:
            pos_ms = round(pos * 1000)
            self._mark_in_time = pos_ms
            self._mark_out_time = None
            self._slider.set_mark_in_line(pos_ms)
            self._slider.set_mark_out_line(None)
            self._update_mark_label()

    def _on_mark_out(self):
        if self._current_video is None:
            return
        pos = self._player.position()
        if pos is None:
            return

        pos_ms = round(pos * 1000)
        self._mark_out_time = pos_ms
        self._update_mark_label()

        _log("ui").debug("mark out at %sms", pos_ms)
        if self._mark_in_time is not None and pos_ms > self._mark_in_time:
            # Pair exists → auto-form segment
            _log("ui").info("segment formed: %dms → %dms", self._mark_in_time, pos_ms)
            self._segments.append((self._mark_in_time, pos_ms))
            self._mark_in_time = None
            self._mark_out_time = None
            self._slider.set_mark_in_line(None)
            self._update_mark_label()
            self._update_segment_list()
        else:
            self._slider.set_mark_out_line(pos_ms)

    def _update_mark_label(self):
        inp = _fmt_time(self._mark_in_time) if self._mark_in_time is not None else "--:--.---"
        out = _fmt_time(self._mark_out_time) if self._mark_out_time is not None else "--:--.---"
        self._mark_label.setText(f"In: {inp}    Out: {out}")

    def _on_remove_segment(self):
        if self._current_video is None:
            return
        row = self._seg_list.currentRow()
        if 0 <= row < len(self._segments):
            seg = self._segments[row]
            _log("ui").info("removed segment: %dms → %dms", seg[0], seg[1])
            del self._segments[row]
            self._update_segment_list()

    def _on_segment_selected(self, row: int):
        self._slider.set_selected(row)
        if 0 <= row < len(self._segments):
            seg = self._segments[row]
            self._seg_preview = seg
            self._player.seek(seg[0] / 1000.0)
            self._player.play()
            self._btn_play_pause.setChecked(True)
            self._btn_play_pause.setText("Pause")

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
        to_export = [v for v in self._videos if v.segments]
        if not to_export:
            self._status.showMessage("No segments to export")
            return

        first_dir = os.path.dirname(to_export[0].file_path)
        out_root = QFileDialog.getExistingDirectory(
            self, "Choose Output Folder", first_dir,
        )
        if not out_root:
            return

        _log("ui").info("export started: %d video(s)", len(to_export))
        self._btn_export.setEnabled(False)

        count, status = ExportDialog.run_export(to_export, out_root, self)

        self._btn_export.setEnabled(True)
        if status == "Cancelled":
            self._status.showMessage("Export cancelled — exported files deleted")
        else:
            _log("ui").info("export done: %d segment(s)", count)
            self._status.showMessage(f"Done: {count} segment(s) exported")
