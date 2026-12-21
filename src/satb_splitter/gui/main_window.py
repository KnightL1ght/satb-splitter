"""Main application window — Studio Edition (Light & Dark themes)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from threading import Event

from PySide6.QtCore import QSettings, QSize, Qt, QThread, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from satb_splitter.export.mp3 import discover_voice_musicxml_files
from satb_splitter.export.mscz import find_musescore
from satb_splitter.gui.divisi_dialog import DivisiResolverDialog
from satb_splitter.gui.icon import create_app_icon, render_icon_pixmap
from satb_splitter.gui.styles import apply_app_theme, apply_card_shadow, get_theme_colors
from satb_splitter.gui.workers import Mp3ExportWorker, PipelineWorker
from satb_splitter.omr.audiveris import find_audiveris
from satb_splitter.omr.image_prep import IMAGE_EXTS, is_image_path


APP_NAME = "SATB Splitter"
ORG = "SATBSplitter"
SUPPORTED_EXTS = {".pdf", ".musicxml", ".xml", ".mxl"} | set(IMAGE_EXTS)

VOICE_COLORS = {
    "SATB": "#d46b84",
    "Soprano": "#a78bfa",
    "Alto": "#f472b6",
    "Tenor": "#2dd4bf",
    "Bass": "#818cf8",
    "Review": "#f59e0b",
}


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return f"rgba(59, 130, 246, {alpha})"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _set_drag_active(widget, active: bool) -> None:
    widget.setProperty("dragging", active)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


class DropList(QListWidget):
    """Drag-and-drop enabled score queue list."""

    def __init__(self, on_paths, parent=None):
        super().__init__(parent)
        self._on_paths = on_paths
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSpacing(4)
        self.setUniformItemSizes(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            _set_drag_active(self, True)
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event) -> None:
        _set_drag_active(self, False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        _set_drag_active(self, False)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.toLocalFile()]
        if paths:
            self._on_paths(paths)
        event.acceptProposedAction()


class DropZoneFrame(QFrame):
    """Illustrated empty drop-zone frame that also accepts file/folder drops."""

    def __init__(self, on_paths, on_browse_files, on_browse_folder, parent=None):
        super().__init__(parent)
        self.setObjectName("dropZone")
        self._on_paths = on_paths
        self.setAcceptDrops(True)
        self.setMinimumHeight(156)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(render_icon_pixmap(42))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(icon_lbl)

        title = QLabel("Drop scores to begin")
        title.setObjectName("dropTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)

        sub = QLabel(
            "PDFs and sheet photos run per-page OMR. MusicXML splits straight into Soprano, Alto, Tenor, and Bass."
        )
        sub.setObjectName("dropSub")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        lay.addWidget(sub)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()
        btn_files = QPushButton("Add Files…")
        btn_files.setObjectName("subtle")
        btn_files.clicked.connect(on_browse_files)
        btn_folder = QPushButton("Browse Folder…")
        btn_folder.setObjectName("subtle")
        btn_folder.clicked.connect(on_browse_folder)
        btn_row.addWidget(btn_files)
        btn_row.addWidget(btn_folder)
        btn_row.addStretch()
        lay.addLayout(btn_row)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            _set_drag_active(self, True)
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event) -> None:
        _set_drag_active(self, False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        _set_drag_active(self, False)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.toLocalFile()]
        if paths:
            self._on_paths(paths)
        event.acceptProposedAction()


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    return f


def _empty_state(title: str, body: str) -> QWidget:
    """Centered empty-state panel used by the voice and MP3 stacks."""
    wrap = QWidget()
    lay = QVBoxLayout(wrap)
    lay.setContentsMargins(28, 20, 28, 20)
    lay.setSpacing(8)
    lay.addStretch(1)
    heading = QLabel(title)
    heading.setObjectName("emptyTitle")
    heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
    heading.setWordWrap(True)
    copy = QLabel(body)
    copy.setObjectName("muted")
    copy.setAlignment(Qt.AlignmentFlag.AlignCenter)
    copy.setWordWrap(True)
    copy.setMaximumWidth(460)
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(copy)
    row.addStretch(1)
    lay.addWidget(heading)
    lay.addLayout(row)
    lay.addStretch(1)
    return wrap


def _kpi_card(title: str, initial_value: str, subtitle: str, accent: str) -> tuple[QFrame, QLabel, QLabel]:
    card = QFrame()
    card.setObjectName("kpiCard")
    col = QVBoxLayout(card)
    col.setContentsMargins(16, 12, 16, 12)
    col.setSpacing(2)

    bar = QFrame()
    bar.setFixedSize(28, 3)
    bar.setStyleSheet(f"background: {accent}; border: none; border-radius: 2px;")
    t_lbl = QLabel(title.upper())
    t_lbl.setObjectName("kpiTitle")
    v_lbl = QLabel(initial_value)
    v_lbl.setObjectName("kpiValue")
    s_lbl = QLabel(subtitle)
    s_lbl.setObjectName("kpiSub")
    col.addWidget(bar)
    col.addSpacing(6)
    col.addWidget(t_lbl)
    col.addWidget(v_lbl)
    col.addWidget(s_lbl)
    return card, v_lbl, s_lbl


def _v_divider() -> QFrame:
    div = QFrame()
    div.setObjectName("vDivider")
    return div


def _h_divider() -> QFrame:
    div = QFrame()
    div.setObjectName("hDivider")
    return div


def _row_widget(
    title: str,
    subtitle: str,
    accent: str,
    *,
    badge: str = "",
    status: str = "",
    row_width: int = 0,
) -> QWidget:
    """Two-line queue row. Long names ellipsize so the status stays fully visible."""
    w = QWidget()
    w.setStyleSheet("background: transparent;")
    outer = QHBoxLayout(w)
    outer.setContentsMargins(10, 8, 12, 8)
    outer.setSpacing(10)

    bar = QFrame()
    bar.setFixedWidth(4)
    bar.setStyleSheet(f"background: {accent}; border: none; border-radius: 2px;")
    outer.addWidget(bar)

    body = QVBoxLayout()
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(2)

    top_row = QHBoxLayout()
    top_row.setContentsMargins(0, 0, 0, 0)
    top_row.setSpacing(7)

    b_lbl = None
    if badge:
        b_lbl = QLabel(badge)
        b_lbl.setStyleSheet(
            f"background: {_hex_to_rgba(accent, 0.14)}; color: {accent}; "
            f"border: 1px solid {_hex_to_rgba(accent, 0.28)}; "
            "font-weight: 700; font-size: 10px; padding: 2px 7px; border-radius: 999px;"
        )
        b_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        top_row.addWidget(b_lbl)

    t = QLabel(title)
    t.setStyleSheet("font-weight: 600; font-size: 13px; background: transparent;")
    t.setWordWrap(False)
    t.setMinimumWidth(0)
    t.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    top_row.addWidget(t, stretch=1)

    st_lbl = None
    if status:
        st_lbl = QLabel(status)
        st_lbl.setObjectName("muted")
        st_lbl.setStyleSheet("font-size: 11px; font-weight: 600; background: transparent;")
        st_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        top_row.addWidget(st_lbl)

    body.addLayout(top_row)

    s = QLabel(subtitle)
    s.setObjectName("muted")
    s.setStyleSheet("font-size: 11px; background: transparent;")
    s.setWordWrap(False)
    s.setMinimumWidth(0)
    s.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    body.addWidget(s)

    if row_width > 0:
        status_w = (st_lbl.sizeHint().width() + 12) if st_lbl is not None else 0
        badge_w = (b_lbl.sizeHint().width() + 12) if b_lbl is not None else 0
        title_w = max(row_width - (46 + badge_w + status_w), 72)
        shown = t.fontMetrics().elidedText(title, Qt.TextElideMode.ElideMiddle, title_w)
        t.setText(shown)
        if shown != title:
            t.setToolTip(title)
        sub_w = max(row_width - 46, 72)
        shown_sub = s.fontMetrics().elidedText(subtitle, Qt.TextElideMode.ElideMiddle, sub_w)
        s.setText(shown_sub)
        if shown_sub != subtitle:
            s.setToolTip(subtitle)

    outer.addLayout(body, stretch=1)
    w.setMinimumWidth(0)
    w.setMinimumHeight(52)
    if row_width > 0:
        w.setMaximumWidth(row_width)
    w.adjustSize()
    return w


def _add_row(
    listw: QListWidget,
    title: str,
    subtitle: str,
    data: str,
    accent: str = "#3b82f6",
    *,
    badge: str = "",
    status: str = "",
    insert_at: int | None = None,
) -> QListWidgetItem:
    item = QListWidgetItem()
    item.setData(Qt.ItemDataRole.UserRole, data)
    item.setToolTip(data)
    width = max(listw.viewport().width() - 28, 220)
    w = _row_widget(title, subtitle, accent, badge=badge, status=status, row_width=width)
    item.setSizeHint(QSize(width, max(w.sizeHint().height(), 54)))
    if insert_at is None:
        listw.addItem(item)
    else:
        listw.insertItem(insert_at, item)
    listw.setItemWidget(item, w)
    return item


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(create_app_icon())
        self.resize(1280, 860)
        self.setMinimumSize(1100, 680)
        self.settings = QSettings(ORG, APP_NAME)
        self._thread: QThread | None = None
        self._worker: PipelineWorker | None = None
        self._cancel = Event()
        self._mp3_thread: QThread | None = None
        self._mp3_worker: Mp3ExportWorker | None = None
        self._mp3_cancel = Event()
        self._mp3_sources: dict[str, Path] = {}
        self._mp3_outputs: dict[str, Path] = {}
        self._mp3_out_dir: Path | None = None
        self._last_result: dict | None = None
        self._queue: list[Path | list[Path]] = []
        self._queue_results: list[dict] = []
        self._reexporting_divisi = False
        self._last_failed = False
        self._all_flags_text: str = ""
        self._cards: list[QWidget] = []

        saved_theme = str(self.settings.value("theme", "light") or "light").lower().strip()
        self._theme: str = "dark" if saved_theme == "dark" else "light"

        app = QApplication.instance()
        if app is not None:
            apply_app_theme(app, self._theme)

        self._build_menu()
        self._build_ui()
        self._load_settings()
        self._apply_theme_to_widgets()
        self._refresh_audiveris_status()
        self._refresh_mp3_tab()
        self._update_file_count()
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Add a PDF, sheet photo, or MusicXML file to begin.")

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        act_add = QAction("Add files…", self)
        act_add.setShortcut("Ctrl+O")
        act_add.triggered.connect(self.browse_files)
        file_menu.addAction(act_add)

        act_folder = QAction("Add folder…", self)
        act_folder.setShortcut("Ctrl+Shift+O")
        act_folder.triggered.connect(self.browse_input_folder)
        file_menu.addAction(act_folder)

        act_out = QAction("Choose output folder…", self)
        act_out.triggered.connect(self.browse_output)
        file_menu.addAction(act_out)
        file_menu.addSeparator()
        act_quit = QAction("Exit", self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        view_menu = self.menuBar().addMenu("&View")
        act_theme = QAction("Toggle Light / Dark Theme", self)
        act_theme.setShortcut("Ctrl+T")
        act_theme.triggered.connect(self.toggle_theme)
        view_menu.addAction(act_theme)

        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction("About", self.show_about)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(14)

        # ---- Top Command Bar ----
        hero = QFrame()
        hero.setObjectName("hero")
        hero_l = QHBoxLayout(hero)
        hero_l.setContentsMargins(16, 12, 14, 12)
        hero_l.setSpacing(12)

        emblem = QLabel()
        emblem.setPixmap(render_icon_pixmap(40))
        emblem.setFixedSize(44, 44)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_l.addWidget(emblem)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(1)
        t = QLabel(APP_NAME)
        t.setObjectName("heroTitleOnDark")
        s = QLabel("Choral PDF, Photos & MusicXML Studio")
        s.setObjectName("heroSubOnDark")
        hero_text.addWidget(t)
        hero_text.addWidget(s)
        hero_l.addLayout(hero_text)

        hero_l.addStretch(1)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(6)
        self.hero_av_pill = QLabel("Audiveris")
        self.hero_av_pill.setObjectName("heroPillOk")
        self.hero_ms_pill = QLabel("MuseScore")
        self.hero_ms_pill.setObjectName("heroPillInfo")
        self.hero_queue_pill = QLabel("Queue · 0")
        self.hero_queue_pill.setObjectName("heroPillInfo")
        for pill in (self.hero_av_pill, self.hero_ms_pill, self.hero_queue_pill):
            pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        pills_row.addWidget(self.hero_av_pill)
        pills_row.addWidget(self.hero_ms_pill)
        pills_row.addWidget(self.hero_queue_pill)
        hero_l.addLayout(pills_row)

        self.btn_theme = QPushButton("Dark Mode")
        self.btn_theme.setObjectName("heroGhost")
        self.btn_theme.setMinimumHeight(34)
        self.btn_theme.setToolTip("Switch between Studio Light and Studio Dark themes (Ctrl+T)")
        self.btn_theme.clicked.connect(self.toggle_theme)
        hero_l.addWidget(self.btn_theme)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setObjectName("heroDanger")
        self.btn_cancel.setMinimumHeight(34)
        self.btn_cancel.clicked.connect(self.cancel_pipeline)
        self.btn_cancel.setVisible(False)
        hero_l.addWidget(self.btn_cancel)

        self.btn_run = QPushButton("Convert && Split")
        self.btn_run.setObjectName("heroPrimary")
        self.btn_run.setMinimumHeight(36)
        self.btn_run.setMinimumWidth(148)
        self.btn_run.setToolTip("Run OMR (for PDFs) and split queued scores into SATB + 4 voice parts")
        self.btn_run.clicked.connect(self.start_pipeline)
        hero_l.addWidget(self.btn_run)
        outer.addWidget(hero)

        # ---- Main Horizontal Splitter ----
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        splitter.setChildrenCollapsible(False)

        # ==== LEFT COLUMN ====
        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(14)

        files_card = _card()
        self._cards.append(files_card)
        fl = QVBoxLayout(files_card)
        fl.setContentsMargins(14, 14, 14, 14)
        fl.setSpacing(10)
        files_head = QHBoxLayout()
        files_head.addWidget(self._section("Input Scores"))
        self.file_count_label = QLabel("0 files")
        self.file_count_label.setObjectName("countPill")
        files_head.addStretch()
        files_head.addWidget(self.file_count_label)
        fl.addLayout(files_head)

        self.file_stack = QStackedWidget()
        self.drop_zone = DropZoneFrame(
            self.add_paths,
            self.browse_files,
            self.browse_input_folder,
        )
        self.file_list = DropList(self.add_paths)
        self.file_list.setMinimumHeight(125)
        self.file_stack.addWidget(self.drop_zone)  # 0
        self.file_stack.addWidget(self.file_list)  # 1
        fl.addWidget(self.file_stack, stretch=1)

        file_btns = QHBoxLayout()
        file_btns.setSpacing(5)
        self.btn_add = QPushButton("Add Files…")
        self.btn_add.setToolTip("Add PDF, sheet photo, or MusicXML files to the queue (Ctrl+O)")
        self.btn_add.clicked.connect(self.browse_files)
        self.btn_add_folder = QPushButton("Add Folder…")
        self.btn_add_folder.setToolTip("Add all PDF, image, and MusicXML scores from a folder (Ctrl+Shift+O)")
        self.btn_add_folder.clicked.connect(self.browse_input_folder)
        self.btn_move_up = QPushButton("↑")
        self.btn_move_up.setObjectName("nudge")
        self.btn_move_up.setFixedWidth(34)
        self.btn_move_up.setToolTip("Move selected item up (reorder multi-page photo sheets)")
        self.btn_move_up.clicked.connect(self.move_selected_up)
        self.btn_move_down = QPushButton("↓")
        self.btn_move_down.setObjectName("nudge")
        self.btn_move_down.setFixedWidth(34)
        self.btn_move_down.setToolTip("Move selected item down (reorder multi-page photo sheets)")
        self.btn_move_down.clicked.connect(self.move_selected_down)
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.setToolTip("Remove selected items from the queue")
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setToolTip("Clear the entire input queue")
        self.btn_clear.clicked.connect(self.clear_files)
        file_btns.addWidget(self.btn_add)
        file_btns.addWidget(self.btn_add_folder)
        file_btns.addWidget(self.btn_move_up)
        file_btns.addWidget(self.btn_move_down)
        file_btns.addWidget(self.btn_remove)
        file_btns.addWidget(self.btn_clear)
        file_btns.addStretch()
        fl.addLayout(file_btns)
        left_l.addWidget(files_card, stretch=1)

        opts = _card()
        self._cards.append(opts)
        ol = QVBoxLayout(opts)
        ol.setContentsMargins(14, 14, 14, 14)
        ol.setSpacing(8)
        ol.addWidget(self._section("Pipeline Options"))

        form = QFormLayout()
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        form.addRow(self._subsection("DESTINATION"))
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("Folder for SATB files")
        self.out_edit.setToolTip("Root directory where per-score folders and voice parts will be written")
        out_row = QHBoxLayout()
        out_row.setSpacing(6)
        out_row.addWidget(self.out_edit, stretch=1)
        self.btn_out = QPushButton("Browse…")
        self.btn_out.setToolTip("Select destination folder")
        self.btn_out.clicked.connect(self.browse_output)
        self.btn_open_out_quick = QPushButton("Open")
        self.btn_open_out_quick.setObjectName("subtle")
        self.btn_open_out_quick.setToolTip("Open destination folder in Explorer")
        self.btn_open_out_quick.clicked.connect(self.open_output_folder)
        out_row.addWidget(self.btn_out)
        out_row.addWidget(self.btn_open_out_quick)
        form.addRow("Output", out_row)

        form.addRow(_h_divider())
        form.addRow(self._subsection("VOICE SPLITTING"))
        self.template_combo = QComboBox()
        self.template_combo.setToolTip("Score staff layout (Auto-detect handles 2-staff, 3-staff, and 4-staff SATB)")
        for label, data in [
            ("Auto-detect layout", "auto"),
            ("2-staff  ·  SA / TB", "two_staff_satb"),
            ("3-staff  ·  SA / T / B", "three_staff_satb"),
            ("4-staff  ·  open score", "four_staff_open"),
            ("1-staff  ·  S + A only", "single_staff_sa"),
        ]:
            self.template_combo.addItem(label, data)
        form.addRow("Layout", self.template_combo)

        self.unison_combo = QComboBox()
        self.unison_combo.setToolTip("How to assign a single shared unison note on a two-voice staff")
        for label, data in [
            ("Shared note → both voices", "duplicate_both"),
            ("Shared note → upper only", "upper_only"),
            ("Shared note → lower only", "lower_only"),
            ("Shared note → flag review", "flag_review"),
        ]:
            self.unison_combo.addItem(label, data)
        form.addRow("Unisons", self.unison_combo)

        self.divisi_combo = QComboBox()
        self.divisi_combo.setToolTip("How to route 3+ simultaneous notes on a 2-voice staff")
        for label, data in [
            ("1 note/voice · Auto (recommended)", "monophonic_auto"),
            ("1 note/voice · Ask for ambiguous chords", "ask"),
            ("Keep divisi chords (no collapse)", "keep_divisi"),
            ("1 note/voice · Bias to upper voice", "upper_only"),
            ("1 note/voice · Bias to lower voice", "lower_only"),
        ]:
            self.divisi_combo.addItem(label, data)
        form.addRow("3-note chords", self.divisi_combo)

        form.addRow(_h_divider())
        form.addRow(self._subsection("PDF & IMAGE OMR (AUDIVERIS)"))
        self.whiteout_spin = QDoubleSpinBox()
        self.whiteout_spin.setRange(0.0, 40.0)
        self.whiteout_spin.setSingleStep(1.0)
        self.whiteout_spin.setValue(12.0)
        self.whiteout_spin.setSuffix(" % of page")
        self.whiteout_spin.setDecimals(0)
        self.whiteout_spin.setToolTip("Top header margin masked before OMR to strip title/composer graphics")

        self.whiteout_mode = QComboBox()
        self.whiteout_mode.setToolTip("Which PDF/image pages receive top header white-out before OMR")
        self.whiteout_mode.addItem("All pages", "all")
        self.whiteout_mode.addItem("First page only", "first")
        self.whiteout_mode.addItem("None", "none")

        wo_row = QHBoxLayout()
        wo_row.setSpacing(8)
        wo_row.addWidget(self.whiteout_spin, stretch=1)
        wo_row.addWidget(self.whiteout_mode, stretch=1)
        form.addRow("PDF white-out", wo_row)

        self.photo_enhance_combo = QComboBox()
        self.photo_enhance_combo.setToolTip(
            "Automatically flatten uneven lighting/shadows and deskew camera photos before OMR"
        )
        self.photo_enhance_combo.addItem("Auto (detect camera photos)", "auto")
        self.photo_enhance_combo.addItem("On (always enhance photos)", "on")
        self.photo_enhance_combo.addItem("Off (raw image)", "off")
        form.addRow("Photo enhance", self.photo_enhance_combo)

        self.chk_merge_images = QCheckBox("Combine queued images into 1 multi-page score")
        self.chk_merge_images.setChecked(False)
        self.chk_merge_images.setToolTip(
            "Merge all queued sheet images (in list order) into one multi-page score before OMR & splitting"
        )
        form.addRow("", self.chk_merge_images)

        self.audiveris_edit = QLineEdit()
        self.audiveris_edit.setPlaceholderText("Auto-detect Audiveris.exe (dev3l prioritized)")
        self.audiveris_edit.setToolTip("Optional explicit path to Audiveris.exe (leave empty for auto-discovery)")
        self.audiveris_edit.editingFinished.connect(self._refresh_audiveris_status)
        av_row = QHBoxLayout()
        av_row.setSpacing(6)
        av_row.addWidget(self.audiveris_edit, stretch=1)
        self.btn_av = QPushButton("…")
        self.btn_av.setFixedWidth(36)
        self.btn_av.setToolTip("Browse for Audiveris.exe")
        self.btn_av.clicked.connect(self.browse_audiveris)
        av_row.addWidget(self.btn_av)
        form.addRow("Audiveris", av_row)
        ol.addLayout(form)

        self.audiveris_status = QLabel()
        self.audiveris_status.setWordWrap(True)
        ol.addWidget(self.audiveris_status)
        left_l.addWidget(opts, stretch=0)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress.setVisible(False)
        left_l.addWidget(self.progress)

        # ==== RIGHT COLUMN ====
        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(14)

        # Unified Metrics Strip
        metrics_bar = QFrame()
        metrics_bar.setObjectName("metricsBar")
        self._cards.append(metrics_bar)
        kpi_row = QHBoxLayout(metrics_bar)
        kpi_row.setContentsMargins(0, 0, 0, 0)
        kpi_row.setSpacing(0)
        self.kpi_scores, self.kpi_scores_val, self.kpi_scores_sub = _kpi_card(
            "Scores", "0", "0 in queue", VOICE_COLORS["SATB"]
        )
        self.kpi_voices, self.kpi_voices_val, self.kpi_voices_sub = _kpi_card(
            "Voice Files", "0", "SATB + S/A/T/B", VOICE_COLORS["Soprano"]
        )
        self.kpi_divisi, self.kpi_divisi_val, self.kpi_divisi_sub = _kpi_card(
            "3+ Note Chords", "0", "0 ambiguous", VOICE_COLORS["Tenor"]
        )
        self.kpi_flags, self.kpi_flags_val, self.kpi_flags_sub = _kpi_card(
            "Review Flags", "0", "Clean", VOICE_COLORS["Review"]
        )
        kpi_cards = (self.kpi_scores, self.kpi_voices, self.kpi_divisi, self.kpi_flags)
        for idx, kc in enumerate(kpi_cards):
            self._cards.append(kc)
            kpi_row.addWidget(kc, stretch=1)
            if idx < len(kpi_cards) - 1:
                kpi_row.addWidget(_v_divider())
        right_l.addWidget(metrics_bar)

        # Workspace Tab Card
        right_card = _card()
        self._cards.append(right_card)
        rc = QVBoxLayout(right_card)
        rc.setContentsMargins(14, 8, 14, 14)
        self.tabs = QTabWidget()

        # ---- Tab 0: Pipeline Log ----
        log_tab = QWidget()
        log_l = QVBoxLayout(log_tab)
        log_l.setContentsMargins(4, 10, 4, 4)
        log_l.setSpacing(8)

        log_bar = QHBoxLayout()
        self.step_label = QLabel("Ready — add PDF, sheet photos, or MusicXML files to start.")
        self.step_label.setObjectName("stepLabel")
        self.btn_copy_log = QPushButton("Copy Log")
        self.btn_copy_log.setObjectName("subtle")
        self.btn_copy_log.clicked.connect(self._copy_log)
        self.btn_clear_log = QPushButton("Clear Log")
        self.btn_clear_log.setObjectName("subtle")
        self.btn_clear_log.clicked.connect(self.log_view_clear)
        log_bar.addWidget(self.step_label, stretch=1)
        log_bar.addWidget(self.btn_copy_log)
        log_bar.addWidget(self.btn_clear_log)
        log_l.addLayout(log_bar)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logConsole")
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText(
            "Progress, page status, and warnings will appear here."
        )
        log_l.addWidget(self.log_view, stretch=1)
        self.tabs.addTab(log_tab, "Log")

        # ---- Tab 1: Voice Files ----
        results_w = QWidget()
        results_l = QVBoxLayout(results_w)
        results_l.setContentsMargins(4, 10, 4, 4)
        results_l.setSpacing(8)

        hint = QLabel("Double-click any voice part or proof score to open in MuseScore 4")
        hint.setObjectName("muted")
        results_l.addWidget(hint)

        self.result_stack = QStackedWidget()
        empty_res = _empty_state(
            "No voice files yet",
            "After a successful split you will see the combined SATB score, "
            "the MuseScore file, and separate Soprano, Alto, Tenor, and Bass parts.",
        )
        self.results_list = QListWidget()
        self.results_list.setSpacing(4)
        self.results_list.setUniformItemSizes(False)
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_list.itemDoubleClicked.connect(self._open_result_item)
        self.result_stack.addWidget(empty_res)
        self.result_stack.addWidget(self.results_list)
        results_l.addWidget(self.result_stack, stretch=1)

        res_btns = QHBoxLayout()
        res_btns.setSpacing(6)
        self.btn_open_satb = QPushButton("Open SATB in MuseScore")
        self.btn_open_satb.setObjectName("success")
        self.btn_open_satb.clicked.connect(self.open_satb_musescore)
        self.btn_open_satb.setEnabled(False)
        self.btn_open_voice = QPushButton("Open Selected")
        self.btn_open_voice.clicked.connect(self.open_selected_result)
        self.btn_open_out = QPushButton("Open Output Folder")
        self.btn_open_out.clicked.connect(self.open_output_folder)
        self.btn_open_out.setEnabled(False)
        self.btn_resolve_divisi = QPushButton("Resolve 3-Note Chords…")
        self.btn_resolve_divisi.clicked.connect(self.open_divisi_resolver)
        self.btn_resolve_divisi.setEnabled(False)
        res_btns.addWidget(self.btn_open_satb)
        res_btns.addWidget(self.btn_open_voice)
        res_btns.addWidget(self.btn_open_out)
        res_btns.addWidget(self.btn_resolve_divisi)
        res_btns.addStretch()
        results_l.addLayout(res_btns)
        self.tabs.addTab(results_w, "Voice Files")

        # ---- Tab 2: Review Flags ----
        flags_tab = QWidget()
        flags_l = QVBoxLayout(flags_tab)
        flags_l.setContentsMargins(4, 10, 4, 4)
        flags_l.setSpacing(8)

        flags_bar = QHBoxLayout()
        flags_bar.setSpacing(8)
        self.flags_filter_edit = QLineEdit()
        self.flags_filter_edit.setPlaceholderText(
            "Filter review flags by measure (e.g. m14), reason, or keyword…"
        )
        self.flags_filter_edit.setClearButtonEnabled(True)
        self.flags_filter_edit.textChanged.connect(self._apply_flags_filter)
        self.flags_count_badge = QLabel("0 flags")
        self.flags_count_badge.setObjectName("countPill")
        flags_bar.addWidget(self.flags_filter_edit, stretch=1)
        flags_bar.addWidget(self.flags_count_badge)
        flags_l.addLayout(flags_bar)

        self.flags_view = QPlainTextEdit()
        self.flags_view.setObjectName("monoPane")
        self.flags_view.setReadOnly(True)
        self.flags_view.setPlaceholderText(
            "Review flags appear here after a split. Filter by measure, reason, or keyword."
        )
        flags_l.addWidget(self.flags_view, stretch=1)
        self.tabs.addTab(flags_tab, "Review Flags")

        # ---- Tab 3: MP3 Audio (Grand Piano) ----
        mp3_tab = QWidget()
        mp3_l = QVBoxLayout(mp3_tab)
        mp3_l.setContentsMargins(4, 10, 4, 4)
        mp3_l.setSpacing(10)

        mp3_top = QHBoxLayout()
        mp3_top.setSpacing(8)
        mp3_intro = QLabel("Render choral voice parts as Acoustic Grand Piano MP3 practice tracks")
        mp3_intro.setObjectName("muted")
        self.mp3_ms_badge = QLabel("○ MuseScore 4 Required")
        self.mp3_ms_badge.setObjectName("statusPillWarn")
        mp3_top.addWidget(mp3_intro, stretch=1)
        mp3_top.addWidget(self.mp3_ms_badge)
        mp3_l.addLayout(mp3_top)

        voices_row = QHBoxLayout()
        voices_row.setSpacing(14)
        voices_lbl = QLabel("Voices:")
        voices_lbl.setObjectName("muted")
        voices_row.addWidget(voices_lbl)
        self.mp3_voice_checks: dict[str, QCheckBox] = {}
        voice_ids = {
            "Soprano": "voiceSoprano",
            "Alto": "voiceAlto",
            "Tenor": "voiceTenor",
            "Bass": "voiceBass",
            "SATB": "voiceSatb",
        }
        for role, label, default_checked in [
            ("Soprano", "Soprano", True),
            ("Alto", "Alto", True),
            ("Tenor", "Tenor", True),
            ("Bass", "Bass", True),
            ("SATB", "SATB (Full)", False),
        ]:
            chk = QCheckBox(label)
            chk.setObjectName(voice_ids[role])
            chk.setChecked(default_checked)
            self.mp3_voice_checks[role] = chk
            voices_row.addWidget(chk)
        voices_row.addStretch()
        mp3_l.addLayout(voices_row)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(8)
        br_lbl = QLabel("Bitrate:")
        br_lbl.setObjectName("muted")
        self.mp3_bitrate_combo = QComboBox()
        self.mp3_bitrate_combo.addItem("192 kbps (Recommended)", 192)
        self.mp3_bitrate_combo.addItem("128 kbps", 128)
        self.mp3_bitrate_combo.addItem("320 kbps", 320)
        self.mp3_bitrate_combo.setMinimumContentsLength(18)
        self.mp3_bitrate_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mp3_bitrate_combo.setToolTip("MP3 audio bitrate passed to MuseScore 4")

        tempo_lbl = QLabel("Tempo:")
        tempo_lbl.setObjectName("muted")
        self.mp3_tempo_spin = QSpinBox()
        self.mp3_tempo_spin.setRange(0, 200)
        self.mp3_tempo_spin.setSpecialValueText("Score tempo")
        self.mp3_tempo_spin.setSuffix(" BPM")
        self.mp3_tempo_spin.setValue(0)
        self.mp3_tempo_spin.setToolTip("0 = keep score tempo; 1–200 BPM = override rehearsal playback tempo")

        self.btn_mp3_load = QPushButton("Load Voices…")
        self.btn_mp3_load.setObjectName("subtle")
        self.btn_mp3_load.setToolTip("Load existing split MusicXML (.musicxml / .xml / .mxl) files for MP3 export")
        self.btn_mp3_load.clicked.connect(self.load_mp3_sources)

        self.btn_export_mp3 = QPushButton("Export Grand Piano MP3")
        self.btn_export_mp3.setObjectName("primary")
        self.btn_export_mp3.setToolTip("Export checked voice parts as Grand Piano MP3 audio via MuseScore 4")
        self.btn_export_mp3.clicked.connect(self.start_mp3_export)
        self.btn_export_mp3.setEnabled(False)

        self.btn_mp3_cancel = QPushButton("Stop")
        self.btn_mp3_cancel.setObjectName("danger")
        self.btn_mp3_cancel.clicked.connect(self.cancel_mp3_export)
        self.btn_mp3_cancel.setVisible(False)

        opts_row.addWidget(br_lbl)
        opts_row.addWidget(self.mp3_bitrate_combo)
        opts_row.addSpacing(8)
        opts_row.addWidget(tempo_lbl)
        opts_row.addWidget(self.mp3_tempo_spin)
        opts_row.addStretch()
        mp3_l.addLayout(opts_row)

        mp3_actions = QHBoxLayout()
        mp3_actions.setSpacing(8)
        mp3_actions.addStretch()
        mp3_actions.addWidget(self.btn_mp3_load)
        mp3_actions.addWidget(self.btn_export_mp3)
        mp3_actions.addWidget(self.btn_mp3_cancel)
        mp3_l.addLayout(mp3_actions)

        self.mp3_step_label = QLabel("Run Convert & Split or click Load Voices… to select MusicXML files.")
        self.mp3_step_label.setObjectName("stepLabel")
        mp3_l.addWidget(self.mp3_step_label)

        self.mp3_progress = QProgressBar()
        self.mp3_progress.setRange(0, 0)
        self.mp3_progress.setTextVisible(False)
        self.mp3_progress.setFixedHeight(8)
        self.mp3_progress.setVisible(False)
        mp3_l.addWidget(self.mp3_progress)

        self.mp3_stack = QStackedWidget()
        empty_mp3 = _empty_state(
            "No practice tracks yet",
            "Grand Piano MP3s appear here after export. Each part is rewritten to "
            "Acoustic Grand Piano (MIDI program 1) without changing your MusicXML files.",
        )

        self.mp3_list = QListWidget()
        self.mp3_list.setSpacing(4)
        self.mp3_list.setUniformItemSizes(False)
        self.mp3_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mp3_list.itemDoubleClicked.connect(self._open_mp3_item)

        self.mp3_stack.addWidget(empty_mp3)
        self.mp3_stack.addWidget(self.mp3_list)
        mp3_l.addWidget(self.mp3_stack, stretch=1)

        mp3_btns = QHBoxLayout()
        mp3_btns.setSpacing(6)
        self.btn_play_mp3 = QPushButton("Play Selected")
        self.btn_play_mp3.setObjectName("success")
        self.btn_play_mp3.clicked.connect(self.play_selected_mp3)
        self.btn_play_mp3.setEnabled(False)
        self.btn_open_mp3_folder = QPushButton("Open MP3 Folder")
        self.btn_open_mp3_folder.clicked.connect(self.open_mp3_folder)
        self.btn_open_mp3_folder.setEnabled(False)
        mp3_btns.addWidget(self.btn_play_mp3)
        mp3_btns.addWidget(self.btn_open_mp3_folder)
        mp3_btns.addStretch()
        mp3_l.addLayout(mp3_btns)
        self.tabs.addTab(mp3_tab, "MP3 Audio")

        rc.addWidget(self.tabs)
        right_l.addWidget(right_card, stretch=1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 7)
        outer.addWidget(splitter, stretch=1)

    def _section(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("sectionTitle")
        return lab

    def _subsection(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("subSectionTitle")
        return lab

    def _apply_theme_to_widgets(self) -> None:
        is_dark = self._theme == "dark"
        self.btn_theme.setText("Light Mode" if is_dark else "Dark Mode")
        for card in self._cards:
            apply_card_shadow(card, self._theme)

    def set_theme(self, theme: str) -> None:
        norm = "dark" if str(theme).lower().strip() == "dark" else "light"
        self._theme = norm
        self.settings.setValue("theme", norm)
        app = QApplication.instance()
        if app is not None:
            apply_app_theme(app, norm)
        self._apply_theme_to_widgets()
        self._refresh_audiveris_status()

    def toggle_theme(self) -> None:
        self.set_theme("dark" if self._theme == "light" else "light")

    def _copy_log(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.log_view.toPlainText())
            self.statusBar().showMessage("Copied pipeline log to clipboard.")

    def log_view_clear(self) -> None:
        self.log_view.clear()
        self.step_label.setText("Log cleared.")

    def _apply_flags_filter(self) -> None:
        raw = self._all_flags_text or self.flags_view.toPlainText()
        q = self.flags_filter_edit.text().strip().lower()
        if not q:
            if self.flags_view.toPlainText() != raw:
                self.flags_view.setPlainText(raw)
            return
        filtered: list[str] = []
        for line in raw.splitlines():
            if line.startswith("## ") or q in line.lower():
                filtered.append(line)
        self.flags_view.setPlainText("\n".join(filtered) if filtered else f"No flags matching '{q}'.")

    def _load_settings(self) -> None:
        default_out = str(Path.home() / "Documents" / "SATB_Splitter")
        self.out_edit.setText(str(self.settings.value("output_dir", default_out)))
        self.audiveris_edit.setText(str(self.settings.value("audiveris", "")))
        wo = float(self.settings.value("whiteout_pct", 12.0))
        if wo <= 1.0:
            wo *= 100.0
        self.whiteout_spin.setValue(wo)
        t = self.settings.value("template", "auto")
        idx = self.template_combo.findData(t)
        if idx >= 0:
            self.template_combo.setCurrentIndex(idx)
        dm = self.settings.value("divisi_mode", "monophonic_auto")
        dm_idx = self.divisi_combo.findData(dm)
        if dm_idx >= 0:
            self.divisi_combo.setCurrentIndex(dm_idx)
        pe = self.settings.value("photo_enhance", "auto")
        pe_idx = self.photo_enhance_combo.findData(pe)
        if pe_idx >= 0:
            self.photo_enhance_combo.setCurrentIndex(pe_idx)
        merge_val = self.settings.value("merge_images", False)
        is_merge = (
            merge_val.strip().lower() in ("true", "1", "yes")
            if isinstance(merge_val, str)
            else bool(merge_val)
        )
        self.chk_merge_images.setChecked(is_merge)
        try:
            mp3_br = int(self.settings.value("mp3_bitrate", 192) or 192)
        except (TypeError, ValueError):
            mp3_br = 192
        br_idx = self.mp3_bitrate_combo.findData(mp3_br)
        if br_idx >= 0:
            self.mp3_bitrate_combo.setCurrentIndex(br_idx)
        try:
            mp3_tempo = int(self.settings.value("mp3_tempo_bpm", 0) or 0)
        except (TypeError, ValueError):
            mp3_tempo = 0
        self.mp3_tempo_spin.setValue(max(0, min(200, mp3_tempo)))

    def _save_settings(self) -> None:
        self.settings.setValue("output_dir", self.out_edit.text())
        self.settings.setValue("audiveris", self.audiveris_edit.text())
        self.settings.setValue("whiteout_pct", self.whiteout_spin.value())
        self.settings.setValue("template", self.template_combo.currentData())
        self.settings.setValue("divisi_mode", self.divisi_combo.currentData())
        self.settings.setValue("photo_enhance", self.photo_enhance_combo.currentData())
        self.settings.setValue("merge_images", self.chk_merge_images.isChecked())
        self.settings.setValue("mp3_bitrate", int(self.mp3_bitrate_combo.currentData() or 192))
        self.settings.setValue("mp3_tempo_bpm", int(self.mp3_tempo_spin.value()))
        self.settings.setValue("theme", self._theme)

    def _overrides_path(self, work_dir: Path, stem: str) -> Path:
        return Path(work_dir) / f"{stem}.divisi_overrides.json"

    def _load_overrides(self, work_dir: Path, stem: str) -> dict[str, str]:
        p = self._overrides_path(work_dir, stem)
        if not p.is_file():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(k): str(v) for k, v in data.items() if v and v != "auto"}

    def _save_overrides(self, work_dir: Path, stem: str, overrides: dict[str, str]) -> None:
        p = self._overrides_path(work_dir, stem)
        p.parent.mkdir(parents=True, exist_ok=True)
        clean = {str(k): str(v) for k, v in overrides.items() if v and v != "auto"}
        p.write_text(json.dumps(clean, indent=2, sort_keys=True), encoding="utf-8")

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)

    def _refresh_audiveris_status(self) -> None:
        found = find_audiveris(self.audiveris_edit.text().strip() or None)
        c = get_theme_colors(self._theme)
        if found:
            parent_tag = found.parent.name
            self.audiveris_status.setText(f"● Audiveris ready · {found.name} ({parent_tag})")
            self.audiveris_status.setToolTip(str(found))
            self.audiveris_status.setStyleSheet(
                f"background: {c['success_soft']}; color: {c['success']}; "
                f"border: 1px solid {c['success_border']}; border-radius: 8px; "
                "padding: 6px 10px; font-weight: 600; font-size: 11.5px;"
            )
            self.hero_av_pill.setText("Audiveris ready")
            self.hero_av_pill.setToolTip(f"{found.name}  ·  {found}")
            self.hero_av_pill.setObjectName("heroPillOk")
        else:
            self.audiveris_status.setText(
                "○ Audiveris not found — MusicXML splitting still available"
            )
            self.audiveris_status.setToolTip("")
            self.audiveris_status.setStyleSheet(
                f"background: {c['danger_soft']}; color: {c['danger']}; "
                f"border: 1px solid {c['danger_border']}; border-radius: 8px; "
                "padding: 6px 10px; font-weight: 600; font-size: 11.5px;"
            )
            self.hero_av_pill.setText("Audiveris missing")
            self.hero_av_pill.setToolTip(
                "Audiveris was not found. MusicXML splitting still works."
            )
            self.hero_av_pill.setObjectName("heroPillWarn")
        self._repolish(self.hero_av_pill)

        ms = self._find_musescore()
        if ms:
            self.hero_ms_pill.setText("MuseScore ready")
            self.hero_ms_pill.setToolTip(str(ms))
            self.hero_ms_pill.setObjectName("heroPillOk")
            self.mp3_ms_badge.setText("● MuseScore 4 Ready")
            self.mp3_ms_badge.setObjectName("statusPillOk")
            self.mp3_ms_badge.setStyleSheet(
                f"background: {c['success_soft']}; color: {c['success']}; "
                f"border: 1px solid {c['success_border']}; border-radius: 999px; "
                "padding: 4px 10px; font-weight: 600; font-size: 11px;"
            )
        else:
            self.hero_ms_pill.setText("MuseScore missing")
            self.hero_ms_pill.setToolTip(
                "MuseScore 4 was not found. MSCZ and MP3 export need it; MusicXML parts still export."
            )
            self.hero_ms_pill.setObjectName("heroPillInfo")
            self.mp3_ms_badge.setText("○ MuseScore 4 Required")
            self.mp3_ms_badge.setObjectName("statusPillWarn")
            self.mp3_ms_badge.setStyleSheet(
                f"background: {c['warning_soft']}; color: {c['warning']}; "
                f"border: 1px solid {c['warning_border']}; border-radius: 999px; "
                "padding: 4px 10px; font-weight: 600; font-size: 11px;"
            )
        self._repolish(self.hero_ms_pill)

    def add_paths(self, paths: list[Path]) -> None:
        for p in paths:
            p_obj = Path(p)
            if p_obj.is_dir():
                for child in sorted(p_obj.iterdir()):
                    if child.is_file() and child.suffix.lower() in SUPPORTED_EXTS:
                        self.add_file(child)
            else:
                self.add_file(p_obj)

    def _add_file_row(
        self,
        path: Path,
        resolved: str,
        *,
        insert_at: int | None = None,
    ) -> QListWidgetItem:
        ext = path.suffix.lower()
        is_pdf = ext == ".pdf"
        is_img = is_image_path(path)
        if is_pdf:
            badge = "PDF · OMR"
            accent = "#c45c74"
            kind = "Per-page OMR + split"
        elif is_img:
            badge = "IMAGE · OMR"
            accent = "#0284c7"
            kind = "Photo enhance + OMR + split"
        else:
            badge = "MusicXML"
            accent = "#0d9488"
            kind = "Direct voice split"
        return _add_row(
            self.file_list,
            path.name,
            f"{kind}  ·  {path.parent}",
            resolved,
            accent,
            badge=badge,
            status="Queued",
            insert_at=insert_at,
        )

    def add_file(self, path: Path) -> None:
        path = Path(path)
        if not path.is_file():
            return
        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTS:
            QMessageBox.warning(
                self,
                APP_NAME,
                f"Unsupported type: {ext}\n\nUse PDF, sheet image (.png/.jpg/.webp/.tif/.bmp), or MusicXML (.musicxml / .mxl / .xml).",
            )
            return
        resolved = str(path.resolve())
        for i in range(self.file_list.count()):
            if self.file_list.item(i).data(Qt.ItemDataRole.UserRole) == resolved:
                return
        self._add_file_row(path, resolved)
        self._update_file_count()
        self.statusBar().showMessage(
            f"Added {path.name}  ({self.file_list.count()} in queue)"
        )

    def _update_file_count(self) -> None:
        n = self.file_list.count()
        label = f"{n} file" + ("" if n == 1 else "s")
        self.file_count_label.setText(label)
        self.hero_queue_pill.setText(f"Queue · {label}")
        self.file_stack.setCurrentIndex(1 if n else 0)
        done_n = len(self._queue_results)
        self.kpi_scores_val.setText(str(done_n if done_n else n))
        self.kpi_scores_sub.setText(
            f"{done_n} processed · {n} in queue" if done_n else f"{n} in queue"
        )

    def clear_files(self) -> None:
        self.file_list.clear()
        self._update_file_count()

    def browse_files(self) -> None:
        img_globs = " ".join(f"*{ext}" for ext in sorted(IMAGE_EXTS))
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add score files",
            str(self.settings.value("last_dir", str(Path.home()))),
            f"Scores (*.pdf {img_globs} *.musicxml *.xml *.mxl);;"
            f"PDF (*.pdf);;"
            f"Sheet Images ({img_globs});;"
            f"MusicXML (*.musicxml *.xml *.mxl);;"
            f"All (*.*)",
        )
        if paths:
            self.settings.setValue("last_dir", str(Path(paths[0]).parent))
            self.add_paths([Path(p) for p in paths])

    def browse_input_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self,
            "Add folder of scores",
            str(self.settings.value("last_dir", str(Path.home()))),
        )
        if d:
            self.settings.setValue("last_dir", d)
            self.add_paths([Path(d)])

    def _move_queue_rows(self, delta: int) -> None:
        count = self.file_list.count()
        if count < 2:
            return
        rows = sorted({self.file_list.row(it) for it in self.file_list.selectedItems()})
        if not rows:
            cur = self.file_list.currentRow()
            if cur < 0:
                return
            rows = [cur]
        if delta < 0 and rows[0] + delta < 0:
            return
        if delta > 0 and rows[-1] + delta >= count:
            return

        order = rows if delta < 0 else list(reversed(rows))
        new_rows: list[int] = []
        for r in order:
            item = self.file_list.item(r)
            if item is None:
                continue
            resolved = str(item.data(Qt.ItemDataRole.UserRole) or "")
            self.file_list.takeItem(r)
            target_r = r + delta
            self._add_file_row(Path(resolved), resolved, insert_at=target_r)
            new_rows.append(target_r)

        self.file_list.clearSelection()
        for r in new_rows:
            it = self.file_list.item(r)
            if it is not None:
                it.setSelected(True)
        if new_rows:
            self.file_list.setCurrentRow(new_rows[0])

    def move_selected_up(self) -> None:
        self._move_queue_rows(-1)

    def move_selected_down(self) -> None:
        self._move_queue_rows(1)

    def remove_selected(self) -> None:
        for item in self.file_list.selectedItems():
            self.file_list.takeItem(self.file_list.row(item))
        self._update_file_count()

    def browse_output(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "Output folder", self.out_edit.text() or str(Path.home())
        )
        if d:
            self.out_edit.setText(d)

    def browse_audiveris(self) -> None:
        found = find_audiveris(self.audiveris_edit.text().strip() or None)
        start_dir = str(found.parent) if found else r"C:\Program Files\Audiveris"
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Locate Audiveris.exe",
            start_dir,
            "Executable (*.exe);;All (*.*)",
        )
        if path:
            self.audiveris_edit.setText(path)
            self._refresh_audiveris_status()

    def start_pipeline(self) -> None:
        if self._thread is not None:
            return
        if self.file_list.count() == 0:
            QMessageBox.information(self, APP_NAME, "Add at least one PDF, sheet image, or MusicXML file first.")
            return
        out = self.out_edit.text().strip()
        if not out:
            QMessageBox.warning(self, APP_NAME, "Choose an output folder.")
            return
        self._save_settings()
        self._refresh_audiveris_status()

        items = self.file_list.selectedItems()
        if not items:
            items = [self.file_list.item(i) for i in range(self.file_list.count())]
        raw_paths: list[Path] = []
        for it in items:
            data = it.data(Qt.ItemDataRole.UserRole)
            if data:
                raw_paths.append(Path(str(data)))
        if not raw_paths:
            QMessageBox.warning(self, APP_NAME, "Could not read file paths from the list.")
            return

        self._queue = []
        if self.chk_merge_images.isChecked():
            img_group = [p for p in raw_paths if is_image_path(p)]
            inserted_group = False
            for p in raw_paths:
                if is_image_path(p):
                    if not inserted_group:
                        self._queue.append(img_group)
                        inserted_group = True
                else:
                    self._queue.append(p)
        else:
            self._queue = list(raw_paths)

        self._cancel.clear()
        self._queue_results = []
        self._reexporting_divisi = False
        self._last_failed = False
        self._all_flags_text = ""
        self.log_view.clear()
        self.results_list.clear()
        self.flags_view.clear()
        self.flags_filter_edit.clear()
        self.flags_count_badge.setText("0 flags")
        self.result_stack.setCurrentIndex(0)
        self._last_result = None
        if self._mp3_thread is None:
            self._mp3_sources.clear()
            self._mp3_outputs.clear()
            self._mp3_out_dir = None
            self._refresh_mp3_tab()
        self.btn_run.setEnabled(False)
        self.btn_run.setText("Working…")
        self.btn_cancel.setVisible(True)
        self.btn_open_out.setEnabled(False)
        self.btn_open_satb.setEnabled(False)
        self.btn_resolve_divisi.setEnabled(False)
        self.progress.setVisible(True)
        self._refresh_kpis()
        self.log(f"Queued {len(self._queue)} file(s)")
        self.log(f"Layout: {self.template_combo.currentText()}")
        self.tabs.setCurrentIndex(0)
        self._start_next_in_queue()

    def cancel_pipeline(self) -> None:
        self._cancel.set()
        self._queue.clear()
        if self._worker:
            self._worker.request_cancel()
        self.log("Cancel requested — waiting for current page to finish…")
        self.step_label.setText("Cancelling…")
        self.statusBar().showMessage("Cancelling…")

    def _start_worker(
        self,
        path: Path,
        work: Path,
        *,
        is_pdf: bool,
        divisi_overrides: dict[str, str],
        mxl_paths: list[Path] | None = None,
        is_image: bool = False,
        image_paths: list[Path] | None = None,
    ) -> None:
        whiteout_frac = self.whiteout_spin.value() / 100.0
        divisi_mode = str(self.divisi_combo.currentData() or "monophonic_auto")
        photo_enhance = str(self.photo_enhance_combo.currentData() or "auto")
        self._thread = QThread()
        self._worker = PipelineWorker(
            path,
            work,
            is_pdf=is_pdf,
            whiteout=whiteout_frac if self.whiteout_mode.currentData() != "none" else 0.0,
            whiteout_mode=str(self.whiteout_mode.currentData()),
            template=str(self.template_combo.currentData()),
            unison=str(self.unison_combo.currentData()),
            audiveris=self.audiveris_edit.text().strip() or None,
            divisi_mode=divisi_mode,
            divisi_overrides=divisi_overrides,
            mxl_paths=mxl_paths,
            is_image=is_image,
            image_paths=image_paths,
            photo_enhance=photo_enhance,
            deskew=True,
            cancel_event=self._cancel,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.log)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    def _start_next_in_queue(self) -> None:
        if self._cancel.is_set() or not self._queue:
            self._finish_queue()
            return

        entry = self._queue.pop(0)
        out = self.out_edit.text().strip()
        if isinstance(entry, list):
            paths = [Path(p) for p in entry]
            path = paths[0]
            work = Path(out) / path.stem
            is_pdf = False
            is_image = True
            image_paths: list[Path] | None = paths
            label = f"{path.name} (+{len(paths) - 1} page(s))" if len(paths) > 1 else path.name
        else:
            path = Path(entry)
            work = Path(out) / path.stem
            is_pdf = path.suffix.lower() == ".pdf"
            is_image = is_image_path(path)
            image_paths = [path] if is_image else None
            label = path.name

        self.step_label.setText(f"Processing {label}…")
        self.statusBar().showMessage(f"Processing {label}…")
        self.log(f"\n── {label} ──")
        if image_paths and len(image_paths) > 1:
            self.log(f"Input:  {len(image_paths)} images -> {', '.join(p.name for p in image_paths)}")
        else:
            self.log(f"Input:  {path}")
        self.log(f"Output: {work}")
        if is_pdf or is_image:
            extra = (
                f" · photo={self.photo_enhance_combo.currentData()}"
                if is_image
                else ""
            )
            self.log(
                f"OMR: per-page · white-out {self.whiteout_spin.value():.0f}% "
                f"· {self.whiteout_mode.currentText()}{extra}"
            )

        self._start_worker(
            path,
            work,
            is_pdf=is_pdf,
            divisi_overrides=self._load_overrides(work, path.stem),
            is_image=is_image,
            image_paths=image_paths,
        )

    def _cleanup_thread(self) -> None:
        if self._worker:
            self._worker.deleteLater()
        if self._thread:
            self._thread.deleteLater()
        self._worker = None
        self._thread = None
        if self._queue and not self._cancel.is_set():
            self._start_next_in_queue()
        else:
            self._idle_buttons()
            if not self._last_failed and not self._cancel.is_set():
                self._finish_queue()

    def _idle_buttons(self) -> None:
        self.btn_run.setEnabled(True)
        self.btn_run.setText("Convert && Split")
        self.btn_cancel.setVisible(False)
        self.progress.setVisible(False)

    def _finish_queue(self) -> None:
        self._idle_buttons()
        self.btn_open_out.setEnabled(bool(self._last_result))
        was_reexport = self._reexporting_divisi
        self._reexporting_divisi = False
        if self._last_result:
            satb = self._last_result.get("satb")
            self.btn_open_satb.setEnabled(bool(satb))
            self.btn_resolve_divisi.setEnabled(bool(self._last_result.get("divisi_choices")))
            self.step_label.setText(f"Completed — {self._last_result.get('voices_dir')}")
            self.statusBar().showMessage(f"Done — {self._last_result.get('voices_dir')}")
            self.tabs.setCurrentIndex(1)
            choices = self._last_result.get("divisi_choices") or []
            if (
                not was_reexport
                and str(self.divisi_combo.currentData()) == "ask"
                and any(getattr(ch, "ambiguous", False) for ch in choices)
            ):
                self.open_divisi_resolver()

    def open_divisi_resolver(self) -> None:
        if not self._last_result:
            return
        choices = list(self._last_result.get("divisi_choices") or [])
        if not choices:
            QMessageBox.information(self, APP_NAME, "No 3+ note simultaneous chords in this score.")
            return
        input_path = Path(self._last_result["input"])
        work_dir = Path(self._last_result["work_dir"])
        saved = self._load_overrides(work_dir, input_path.stem)
        dlg = DivisiResolverDialog(choices, overrides=saved, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new_overrides = dlg.selected_overrides()
        self._save_overrides(work_dir, input_path.stem, new_overrides)
        self._reexport_with_overrides(self._last_result, new_overrides)

    def _reexport_with_overrides(self, prev_result: dict, overrides: dict[str, str]) -> None:
        if self._thread is not None:
            return
        input_path = Path(prev_result["input"])
        work_dir = Path(prev_result["work_dir"])
        mxl_paths = [Path(p) for p in (prev_result.get("mxl") or [])]
        if not mxl_paths:
            return
        is_pdf = input_path.suffix.lower() == ".pdf"
        is_image = is_image_path(input_path)
        self._cancel.clear()
        self._reexporting_divisi = True
        self._last_failed = False
        self._all_flags_text = ""
        self.results_list.clear()
        self.flags_view.clear()
        self.btn_run.setEnabled(False)
        self.btn_run.setText("Working…")
        self.btn_resolve_divisi.setEnabled(False)
        self.progress.setVisible(True)
        self.step_label.setText(f"Re-exporting {input_path.name}…")
        self.statusBar().showMessage(f"Re-exporting {input_path.name} with updated chord choices…")
        self.log(f"\n── Re-exporting {input_path.name} ({len(overrides)} override(s)) ──")
        self._start_worker(
            input_path,
            work_dir,
            is_pdf=is_pdf,
            divisi_overrides=overrides,
            mxl_paths=mxl_paths,
            is_image=is_image,
        )

    def _refresh_kpis(self) -> None:
        n_queue = self.file_list.count()
        n_done = len(self._queue_results)
        self.kpi_scores_val.setText(str(n_done if n_done else n_queue))
        self.kpi_scores_sub.setText(
            f"{n_done} completed · {n_queue} queued" if n_done else f"{n_queue} in queue"
        )

        n_voices = self.results_list.count()
        self.kpi_voices_val.setText(str(n_voices))
        self.kpi_voices_sub.setText("Ready in MuseScore" if n_voices else "SATB + S/A/T/B")

        total_chords = 0
        ambig_chords = 0
        total_flags = 0
        for res in self._queue_results:
            chs = res.get("divisi_choices") or []
            total_chords += len(chs)
            ambig_chords += sum(1 for c in chs if getattr(c, "ambiguous", False))
            total_flags += len(res.get("flags") or [])

        self.kpi_divisi_val.setText(str(total_chords))
        self.kpi_divisi_sub.setText(f"{ambig_chords} ambiguous" if total_chords else "None detected")

        self.kpi_flags_val.setText(str(total_flags))
        self.kpi_flags_sub.setText("Needs review" if total_flags else "Clean split")
        self.flags_count_badge.setText(f"{total_flags} flag" + ("" if total_flags == 1 else "s"))

    def _on_finished(self, result: dict) -> None:
        self._last_failed = False
        self._last_result = result
        if self._reexporting_divisi and self._queue_results:
            self._queue_results[-1] = result
        else:
            self._queue_results.append(result)
        self.btn_open_out.setEnabled(True)
        self.btn_resolve_divisi.setEnabled(bool(result.get("divisi_choices")))
        self.result_stack.setCurrentIndex(1)

        stem = Path(result["input"]).stem
        satb = result.get("satb")
        if satb:
            _add_row(
                self.results_list,
                "SATB  —  Combined 4-voice proof score (open in MuseScore)",
                str(satb),
                satb,
                VOICE_COLORS["SATB"],
                badge="SATB · XML",
                status="Ready",
            )
            self.btn_open_satb.setEnabled(True)
        mscz = result.get("mscz")
        if mscz:
            _add_row(
                self.results_list,
                f"SATB MuseScore 4 file  —  {Path(mscz).name}",
                str(mscz),
                mscz,
                VOICE_COLORS["SATB"],
                badge="SATB · MSCZ",
                status="MuseScore 4",
            )

        for role in ("Soprano", "Alto", "Tenor", "Bass"):
            path = result.get("voices", {}).get(role)
            if not path:
                continue
            _add_row(
                self.results_list,
                f"{role}  —  {Path(path).name}",
                str(path),
                path,
                VOICE_COLORS.get(role, "#0f172a"),
                badge=role.upper(),
                status="Voice Part",
            )

        voices_dir = result.get("voices_dir")
        if voices_dir:
            review_file = Path(voices_dir) / f"{stem}_REVIEW.txt"
            if review_file.is_file():
                _add_row(
                    self.results_list,
                    f"Review Report  —  {review_file.name}",
                    str(review_file),
                    str(review_file),
                    VOICE_COLORS["Review"],
                    badge="REVIEW",
                    status=f"{len(result.get('flags') or [])} flags",
                )

        flags = result.get("flags") or []
        if flags:
            existing = self._all_flags_text.strip()
            block = f"## {Path(result['input']).name}\n" + "\n".join(flags)
            if existing and existing != "No review flags.":
                self._all_flags_text = existing + "\n\n" + block
            else:
                self._all_flags_text = block
        elif not self._all_flags_text.strip():
            self._all_flags_text = "No review flags."

        self.flags_view.setPlainText(self._all_flags_text)
        if self.flags_filter_edit.text().strip():
            self._apply_flags_filter()

        self._refresh_kpis()

        if self._mp3_thread is None:
            mp3_sources: dict[str, Path] = {}
            voices_dict = result.get("voices") or {}
            for role in ("Soprano", "Alto", "Tenor", "Bass"):
                vp = voices_dict.get(role)
                if vp:
                    mp3_sources[role] = Path(vp)
            for role, vp in voices_dict.items():
                if role not in mp3_sources and vp:
                    mp3_sources[role] = Path(vp)
            if satb:
                mp3_sources["SATB"] = Path(satb)
            self._mp3_sources = mp3_sources
            self._mp3_outputs = {}
            self._mp3_out_dir = Path(voices_dir) if voices_dir else None
            self._refresh_mp3_tab()

        self.log(f"Done. Voices → {result.get('voices_dir')}")
        if satb:
            self.log(f"Combined SATB score → {satb}")
        if result.get("mscz_message"):
            self.log(("" if mscz else "WARNING: ") + str(result.get("mscz_message")))
        self.statusBar().showMessage(f"{stem}: SATB + 4 voice files ready")
        self.tabs.setCurrentIndex(1)

    def _on_failed(self, message: str) -> None:
        self._last_failed = True
        self.log(f"\nERROR: {message}")
        self.step_label.setText("Failed — see Log")
        self.statusBar().showMessage("Failed — see Log")
        if message != "Cancelled" and not self._queue:
            QMessageBox.critical(self, APP_NAME, message)

    def log(self, msg: str) -> None:
        self.log_view.appendPlainText(msg)
        cursor = self.log_view.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.log_view.setTextCursor(cursor)
        clean = msg.strip()
        if clean:
            self.step_label.setText(clean.splitlines()[-1][:110])

    def open_output_folder(self) -> None:
        path = None
        if self._last_result:
            path = self._last_result.get("voices_dir") or self._last_result.get("work_dir")
        if not path:
            path = self.out_edit.text()
        if path:
            Path(path).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_result_item(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            prefer_ms = not str(path).lower().endswith(".txt")
            self._open_path(str(path), prefer_musescore=prefer_ms)

    def open_selected_result(self) -> None:
        items = self.results_list.selectedItems()
        if not items and self.results_list.count():
            items = [self.results_list.item(0)]
        for item in items:
            self._open_result_item(item)

    def open_satb_musescore(self) -> None:
        path = None
        if self._last_result:
            path = self._last_result.get("satb")
        if not path and self.results_list.count():
            path = self.results_list.item(0).data(Qt.ItemDataRole.UserRole)
        if not path:
            QMessageBox.information(self, APP_NAME, "No SATB score yet. Run Convert & split first.")
            return
        self._open_path(str(path), prefer_musescore=True)

    def _open_path(self, path: str, *, prefer_musescore: bool) -> None:
        if prefer_musescore:
            mscore = self._find_musescore()
            if mscore:
                try:
                    subprocess.Popen([mscore, path])
                    return
                except OSError:
                    pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @staticmethod
    def _find_musescore() -> str | None:
        hit = find_musescore()
        return str(hit) if hit is not None else None

    # ---- Tab 3: Grand Piano MP3 Audio ----

    def _refresh_mp3_tab(self, *, keep_status: bool = False) -> None:
        is_busy = self._mp3_thread is not None
        self.btn_export_mp3.setEnabled(bool(self._mp3_sources) and not is_busy)
        self.btn_mp3_load.setEnabled(not is_busy)
        self.btn_mp3_cancel.setVisible(is_busy)
        self.mp3_progress.setVisible(is_busy)

        if self._mp3_outputs and self.mp3_list.count() == 0:
            br = int(self.mp3_bitrate_combo.currentData() or 192)
            for role, path in self._mp3_outputs.items():
                p = Path(path)
                _add_row(
                    self.mp3_list,
                    f"{role}  —  {p.name}",
                    str(p),
                    str(p),
                    VOICE_COLORS.get(role, "#2563eb"),
                    badge=f"{role.upper()} · MP3",
                    status=f"{br} kbps",
                )
        elif not self._mp3_outputs and not is_busy:
            self.mp3_list.clear()

        self.mp3_stack.setCurrentIndex(1 if self.mp3_list.count() else 0)
        self.btn_play_mp3.setEnabled(bool(self._mp3_outputs) and self.mp3_list.count() > 0)
        self.btn_open_mp3_folder.setEnabled(bool(self._mp3_outputs) or self._mp3_out_dir is not None)

        if not keep_status and not is_busy and not self._mp3_outputs:
            if self._mp3_sources:
                roles_str = ", ".join(self._mp3_sources.keys())
                self.mp3_step_label.setText(
                    f"Ready — {len(self._mp3_sources)} voice file(s) loaded ({roles_str})."
                )
            else:
                self.mp3_step_label.setText(
                    "Run Convert & Split or click Load Voices… to select MusicXML files."
                )

    def load_mp3_sources(self) -> None:
        if self._mp3_thread is not None:
            return
        start_dir = str(
            self._mp3_out_dir
            or self.settings.value("last_dir", str(Path.home()))
        )
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Load voice MusicXML files for MP3 export",
            start_dir,
            "MusicXML (*.musicxml *.xml *.mxl);;All (*.*)",
        )
        if not paths:
            return
        selected = [Path(p) for p in paths]
        self.settings.setValue("last_dir", str(selected[0].parent))

        if len(selected) == 1:
            one = selected[0]
            stem_low = one.stem.lower()
            matched_suffix = next(
                (f"_{r.lower()}" for r in ("Soprano", "Alto", "Tenor", "Bass", "SATB")
                 if stem_low.endswith(f"_{r.lower()}")),
                None,
            )
            if matched_suffix is not None:
                prefix = one.stem[: -len(matched_suffix)].lower()
                siblings = [
                    child for child in sorted(one.parent.iterdir())
                    if child.is_file()
                    and child.suffix.lower() in {".musicxml", ".xml", ".mxl"}
                    and child.stem.lower().startswith(f"{prefix}_")
                ]
                discovered = discover_voice_musicxml_files(siblings or [one])
            elif stem_low in {"soprano", "alto", "tenor", "bass", "satb"}:
                discovered = discover_voice_musicxml_files([one.parent])
            else:
                discovered = discover_voice_musicxml_files([one])
        else:
            discovered = discover_voice_musicxml_files(selected)

        if not discovered:
            QMessageBox.warning(self, APP_NAME, "No valid MusicXML (.musicxml / .xml / .mxl) files selected.")
            return

        self._mp3_sources = discovered
        self._mp3_outputs = {}
        self._mp3_out_dir = selected[0].parent
        self.mp3_list.clear()
        self._refresh_mp3_tab()
        self.tabs.setCurrentIndex(3)
        self.statusBar().showMessage(f"Loaded {len(discovered)} voice file(s) for Grand Piano MP3 export.")

    def start_mp3_export(self) -> None:
        if self._mp3_thread is not None:
            return
        if not self._mp3_sources:
            QMessageBox.information(
                self,
                APP_NAME,
                "No voice MusicXML files loaded. Run Convert & Split or click Load Voices… first.",
            )
            return

        selected_files: dict[str, Path] = {}
        for role in ("Soprano", "Alto", "Tenor", "Bass", "SATB"):
            chk = self.mp3_voice_checks.get(role)
            if chk is not None and chk.isChecked() and role in self._mp3_sources:
                selected_files[role] = self._mp3_sources[role]
        for role, path in self._mp3_sources.items():
            if role not in self.mp3_voice_checks:
                selected_files[role] = path

        if not selected_files:
            QMessageBox.information(
                self,
                APP_NAME,
                "Select at least one available voice checkbox to export as MP3.",
            )
            return

        self._save_settings()
        bitrate = int(self.mp3_bitrate_combo.currentData() or 192)
        tempo_val = int(self.mp3_tempo_spin.value())
        tempo_bpm = tempo_val if tempo_val > 0 else None
        out_dir = self._mp3_out_dir or next(iter(selected_files.values())).parent
        musescore = self._find_musescore()
        if not musescore:
            QMessageBox.warning(
                self,
                APP_NAME,
                "MuseScore 4 was not found.\n\nInstall MuseScore 4 (or set SATB_MUSESCORE) to export Grand Piano MP3 files.",
            )
            return

        self._mp3_cancel.clear()
        self._mp3_outputs = {}
        self.mp3_list.clear()
        self.mp3_stack.setCurrentIndex(0)

        self._mp3_thread = QThread()
        self._mp3_worker = Mp3ExportWorker(
            selected_files,
            out_dir,
            bitrate=bitrate,
            tempo_bpm=tempo_bpm,
            musescore=musescore,
            cancel_event=self._mp3_cancel,
        )
        self._mp3_worker.moveToThread(self._mp3_thread)
        self._mp3_thread.started.connect(self._mp3_worker.run)
        self._mp3_worker.progress.connect(self._on_mp3_progress)
        self._mp3_worker.file_done.connect(self._on_mp3_file_done)
        self._mp3_worker.finished.connect(self._on_mp3_finished)
        self._mp3_worker.failed.connect(self._on_mp3_failed)
        self._mp3_worker.finished.connect(self._mp3_thread.quit)
        self._mp3_worker.failed.connect(self._mp3_thread.quit)
        self._mp3_thread.finished.connect(self._cleanup_mp3_thread)

        self.btn_export_mp3.setEnabled(False)
        self.btn_mp3_load.setEnabled(False)
        self.btn_mp3_cancel.setVisible(True)
        self.mp3_progress.setVisible(True)
        self.btn_play_mp3.setEnabled(False)
        self.mp3_step_label.setText(f"Exporting {len(selected_files)} Grand Piano MP3 file(s)…")
        self.statusBar().showMessage("Exporting Grand Piano MP3…")
        self.log(f"\n── Grand Piano MP3 Export ({bitrate} kbps) ──")
        self._mp3_thread.start()

    def cancel_mp3_export(self) -> None:
        self._mp3_cancel.set()
        if self._mp3_worker:
            self._mp3_worker.request_cancel()
        self.mp3_step_label.setText("Stopping MP3 export…")
        self.log("MP3 export cancel requested…")

    def _on_mp3_progress(self, msg: str) -> None:
        self.log(msg)
        clean = msg.strip()
        if clean:
            self.mp3_step_label.setText(clean[:110])

    def _on_mp3_file_done(self, role: str, path_str: str, _message: str) -> None:
        p = Path(path_str)
        self._mp3_outputs[role] = p
        self.mp3_stack.setCurrentIndex(1)
        br = int(self.mp3_bitrate_combo.currentData() or 192)
        _add_row(
            self.mp3_list,
            f"{role}  —  {p.name}",
            str(p),
            str(p),
            VOICE_COLORS.get(role, "#2563eb"),
            badge=f"{role.upper()} · MP3",
            status=f"{br} kbps",
        )
        self.btn_play_mp3.setEnabled(True)
        self.btn_open_mp3_folder.setEnabled(True)

    def _on_mp3_finished(self, result: dict) -> None:
        mp3_files = result.get("mp3_files") or {}
        errors = result.get("errors") or []
        if result.get("out_dir"):
            self._mp3_out_dir = Path(result["out_dir"])
        for role, path_str in mp3_files.items():
            if role not in self._mp3_outputs:
                self._mp3_outputs[role] = Path(path_str)
        if self._mp3_outputs and self.mp3_list.count() == 0:
            self._refresh_mp3_tab(keep_status=True)

        summary = f"Exported {len(mp3_files)} Grand Piano MP3 file(s)"
        if errors:
            summary += f" ({len(errors)} failed)"
        self.mp3_step_label.setText(summary)
        self.statusBar().showMessage(summary)
        self.log(f"MP3 export done: {summary} → {self._mp3_out_dir}")
        if errors:
            QMessageBox.warning(self, APP_NAME, "Some MP3 exports failed:\n\n" + "\n".join(errors))

    def _on_mp3_failed(self, message: str) -> None:
        self.log(f"\nMP3 ERROR: {message}")
        if message == "Cancelled":
            self.mp3_step_label.setText("MP3 export cancelled.")
            self.statusBar().showMessage("MP3 export cancelled.")
        else:
            self.mp3_step_label.setText("MP3 export failed — see Log")
            self.statusBar().showMessage("MP3 export failed — see Log")
            QMessageBox.critical(self, APP_NAME, message)

    def _cleanup_mp3_thread(self) -> None:
        if self._mp3_worker:
            self._mp3_worker.deleteLater()
        if self._mp3_thread:
            self._mp3_thread.deleteLater()
        self._mp3_worker = None
        self._mp3_thread = None
        self._refresh_mp3_tab(keep_status=True)

    def _open_mp3_item(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def play_selected_mp3(self) -> None:
        items = self.mp3_list.selectedItems()
        if not items and self.mp3_list.count():
            items = [self.mp3_list.item(0)]
        if not items:
            QMessageBox.information(self, APP_NAME, "No MP3 file selected.")
            return
        self._open_mp3_item(items[0])

    def open_mp3_folder(self) -> None:
        folder = self._mp3_out_dir
        if not folder and self._mp3_outputs:
            folder = next(iter(self._mp3_outputs.values())).parent
        if not folder and self._last_result:
            v = self._last_result.get("voices_dir") or self._last_result.get("work_dir")
            if v:
                folder = Path(v)
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            (
                f"<h2>{APP_NAME} · Studio Edition</h2>"
                "<p>Convert choral PDFs, sheet music photos, and MusicXML into Soprano, Alto, Tenor, Bass parts "
                "and MuseScore 4 (.mscz) proof scores.</p>"
                "<p>After a split, open <b>*_SATB.musicxml</b> or <b>*_SATB.mscz</b> in MuseScore "
                "to review all four voices together.</p>"
            ),
        )

    def closeEvent(self, event) -> None:
        self._save_settings()
        super().closeEvent(event)
