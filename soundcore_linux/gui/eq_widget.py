"""Interactive 8-band EQ curve visualizer and categorized preset panel."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PyQt6.QtCore import QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from soundcore_linux.protocol import (
    BAND_FREQUENCIES_HZ,
    CUSTOM_PRESET_ID,
    OFFICIAL_PRESETS,
    CustomPresetStore,
    EqualizerConfig,
    EqualizerPreset,
    match_preset_for_config,
)

from .theme import LIGHT_PALETTE, ThemePalette

PRESET_CATEGORIES = (
    "All",
    "Balanced",
    "Bass",
    "Instrumental",
    "Vocal & Pop",
    "Electronic",
    "Voice",
    "Rock",
    "Treble",
)


def _format_hz(freq: int) -> str:
    return f"{freq / 1000:.1f}k" if freq >= 1000 else f"{freq}"


class EqCurveCanvas(QWidget):
    """Interactive QPainter cubic-spline EQ curve supporting direct node dragging."""

    band_dragged = pyqtSignal(int, int)  # band index, tenths of dB (-60..60)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette: ThemePalette = LIGHT_PALETTE
        self._bands_db: list[float] = [0.0] * 8
        self._drag_index: int | None = None
        self._hover_index: int | None = None
        self.setMinimumHeight(156)
        self.setMaximumHeight(196)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def set_bands(self, bands_tenths_db: Sequence[int]) -> None:
        vals = [max(-6.0, min(6.0, v / 10.0)) for v in bands_tenths_db[:8]]
        while len(vals) < 8:
            vals.append(0.0)
        self._bands_db = vals
        self.update()

    def _geometry_metrics(self) -> tuple[float, float, float, float]:
        pad_l, pad_r, pad_t, pad_b = 44.0, 22.0, 18.0, 28.0
        cw = max(10.0, self.width() - pad_l - pad_r)
        ch = max(10.0, self.height() - pad_t - pad_b)
        return pad_l, pad_t, cw, ch

    def _y_for(self, db: float) -> float:
        _, pad_t, _, ch = self._geometry_metrics()
        return pad_t + (6.0 - db) / 12.0 * ch

    def _x_for(self, idx: int) -> float:
        pad_l, _, cw, _ = self._geometry_metrics()
        return pad_l + (idx / 7.0) * cw

    def _db_from_y(self, y: float) -> int:
        _, pad_t, _, ch = self._geometry_metrics()
        ratio = (y - pad_t) / ch
        raw_db = 6.0 - ratio * 12.0
        snapped = round(raw_db * 2.0) / 2.0  # 0.5 dB steps
        return max(-60, min(60, int(round(snapped * 10.0))))

    def _nearest_band(self, pos: QPointF, max_dist: float = 28.0) -> int | None:
        best_idx = None
        best_d = max_dist
        for i, db in enumerate(self._bands_db):
            dx = pos.x() - self._x_for(i)
            dy = pos.y() - self._y_for(db)
            d = (dx * dx + dy * dy) ** 0.5
            if d < best_d:
                best_d = d
                best_idx = i
        return best_idx

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            idx = self._nearest_band(pos, max_dist=34.0)
            if idx is None:
                # Allow clicking anywhere in a column to adjust that band
                pad_l, _, cw, _ = self._geometry_metrics()
                idx = max(0, min(7, int(round((pos.x() - pad_l) / cw * 7.0))))
            self._drag_index = idx
            val = self._db_from_y(pos.y())
            self._bands_db[idx] = val / 10.0
            self.band_dragged.emit(idx, val)
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        if self._drag_index is not None:
            val = self._db_from_y(pos.y())
            self._bands_db[self._drag_index] = val / 10.0
            self.band_dragged.emit(self._drag_index, val)
            self.update()
            return
        hover = self._nearest_band(pos, max_dist=22.0)
        if hover != self._hover_index:
            self._hover_index = hover
            self.setCursor(Qt.CursorShape.SizeVerCursor if hover is not None else Qt.CursorShape.CrossCursor)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_index = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self._palette

        w, h = self.width(), self.height()
        pad_l, pad_t, cw, ch = self._geometry_metrics()

        # Subtle inset background
        p.setBrush(QColor(pal.surface_alt))
        p.setPen(QPen(QColor(pal.border), 1))
        p.drawRoundedRect(1, 1, w - 2, h - 2, 10, 10)

        # Horizontal grid lines
        font = p.font()
        font.setPixelSize(11)
        p.setFont(font)
        for db in (-6, -3, 0, 3, 6):
            y = self._y_for(db)
            grid_color = QColor(pal.border_strong) if db == 0 else QColor(pal.border)
            style = Qt.PenStyle.SolidLine if db == 0 else Qt.PenStyle.DashLine
            p.setPen(QPen(grid_color, 1, style))
            p.drawLine(QPointF(pad_l, y), QPointF(pad_l + cw, y))
            p.setPen(QColor(pal.text_muted))
            label = f"{db:+d}" if db != 0 else "0 dB"
            p.drawText(2, int(y) - 7, int(pad_l) - 8, 14, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)

        pts = [QPointF(self._x_for(i), self._y_for(db)) for i, db in enumerate(self._bands_db)]

        # Smooth Catmull-Rom spline
        line_path = QPainterPath(pts[0])
        for i in range(len(pts) - 1):
            p0 = pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[i + 1]
            p3 = pts[min(len(pts) - 1, i + 2)]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6.0, p1.y() + (p2.y() - p0.y()) / 6.0)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6.0, p2.y() - (p3.y() - p1.y()) / 6.0)
            line_path.cubicTo(c1, c2, p2)

        # Gradient fill toward 0 dB axis
        accent = QColor(pal.accent)
        top_fill = QColor(accent.red(), accent.green(), accent.blue(), 68 if pal.is_dark else 48)
        mid_fill = QColor(accent.red(), accent.green(), accent.blue(), 12 if pal.is_dark else 8)
        bot_fill = QColor(accent.red(), accent.green(), accent.blue(), 52 if pal.is_dark else 36)

        fill_path = QPainterPath(line_path)
        fill_path.lineTo(pts[-1].x(), self._y_for(0))
        fill_path.lineTo(pts[0].x(), self._y_for(0))
        fill_path.closeSubpath()

        grad = QLinearGradient(0, pad_t, 0, pad_t + ch)
        grad.setColorAt(0.0, top_fill)
        grad.setColorAt(0.5, mid_fill)
        grad.setColorAt(1.0, bot_fill)
        p.fillPath(fill_path, grad)

        # Curve line
        p.setPen(QPen(accent, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line_path)

        # Nodes and frequency labels
        for i, pt in enumerate(pts):
            is_active = i in (self._drag_index, self._hover_index)
            if is_active:
                halo = QColor(accent.red(), accent.green(), accent.blue(), 55)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(pt, 10.0, 10.0)
            p.setBrush(QColor(pal.card))
            p.setPen(QPen(accent, 2.2))
            p.drawEllipse(pt, 5.0 if is_active else 4.2, 5.0 if is_active else 4.2)

            p.setPen(QColor(pal.text_muted))
            p.drawText(
                int(pt.x()) - 22,
                int(pad_t + ch + 7),
                44,
                16,
                Qt.AlignmentFlag.AlignCenter,
                _format_hz(BAND_FREQUENCIES_HZ[i]),
            )

            if self._drag_index == i:
                db_val = self._bands_db[i]
                tip_y = max(pad_t + 2, pt.y() - 24)
                p.setPen(QColor(pal.text_primary))
                p.drawText(
                    int(pt.x()) - 26,
                    int(tip_y),
                    52,
                    16,
                    Qt.AlignmentFlag.AlignCenter,
                    f"{db_val:+.1f} dB",
                )


class EqWidget(QWidget):
    """Equalizer page with interactive spline curve, 8 sliders, categorized presets, and custom profiles."""

    eq_changed = pyqtSignal(int, list)  # preset_id, 8-band tenths of dB

    def __init__(self, preset_store: CustomPresetStore | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = preset_store or CustomPresetStore()
        self._palette: ThemePalette = LIGHT_PALETTE
        self._suppress_emit = False
        self._current_preset_id = CUSTOM_PRESET_ID
        self._active_category = "All"

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(120)
        self._debounce.timeout.connect(self._emit_current_eq)

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        # Page header
        ph = QVBoxLayout()
        ph.setSpacing(2)
        title = QLabel("Equalizer")
        title.setObjectName("pageTitle")
        sub = QLabel("Drag points on the curve or adjust the sliders below.")
        sub.setObjectName("pageSubtitle")
        ph.addWidget(title)
        ph.addWidget(sub)
        root.addLayout(ph)

        # Curve + Sliders Card
        curve_card = QFrame()
        curve_card.setProperty("class", "card")
        curve_lay = QVBoxLayout(curve_card)
        curve_lay.setContentsMargins(20, 16, 20, 18)
        curve_lay.setSpacing(14)

        hdr = QHBoxLayout()
        ct = QLabel("Frequency Response")
        ct.setObjectName("sectionTitle")
        self.active_label = QLabel("Soundcore Signature")
        self.active_label.setProperty("class", "pillAccent")
        reset_btn = QPushButton("Reset Flat")
        reset_btn.clicked.connect(self._flatten)
        hdr.addWidget(ct)
        hdr.addSpacing(6)
        hdr.addWidget(self.active_label)
        hdr.addStretch(1)
        hdr.addWidget(reset_btn)
        curve_lay.addLayout(hdr)

        self.curve = EqCurveCanvas()
        self.curve.band_dragged.connect(self._on_curve_dragged)
        curve_lay.addWidget(self.curve)

        sliders_row = QHBoxLayout()
        sliders_row.setSpacing(8)
        self._sliders: list[QSlider] = []
        self._db_labels: list[QLabel] = []
        for freq in BAND_FREQUENCIES_HZ:
            col = QVBoxLayout()
            col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            col.setSpacing(6)
            db_lbl = QLabel("+0.0")
            db_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sl = QSlider(Qt.Orientation.Vertical)
            sl.setRange(-60, 60)
            sl.setSingleStep(5)
            sl.setPageStep(10)
            sl.setValue(0)
            sl.setFixedWidth(24)
            sl.setMinimumHeight(96)
            sl.valueChanged.connect(self._on_slider_moved)
            hz_lbl = QLabel(_format_hz(freq))
            hz_lbl.setObjectName("muted")
            hz_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(db_lbl)
            col.addWidget(sl, 1, Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(hz_lbl)
            sliders_row.addLayout(col)
            self._sliders.append(sl)
            self._db_labels.append(db_lbl)
        curve_lay.addLayout(sliders_row)
        root.addWidget(curve_card)

        # Official Presets Card
        presets_card = QFrame()
        presets_card.setProperty("class", "card")
        presets_lay = QVBoxLayout(presets_card)
        presets_lay.setContentsMargins(20, 16, 20, 16)
        presets_lay.setSpacing(12)

        phdr = QHBoxLayout()
        pt = QLabel("Presets")
        pt.setObjectName("sectionTitle")
        pcount = QLabel(f"{len(OFFICIAL_PRESETS)} built-in")
        pcount.setProperty("class", "pill")
        phdr.addWidget(pt)
        phdr.addSpacing(6)
        phdr.addWidget(pcount)
        phdr.addStretch(1)
        presets_lay.addLayout(phdr)

        # Category filter chips
        cat_row = QHBoxLayout()
        cat_row.setSpacing(6)
        self._cat_group = QButtonGroup(self)
        self._cat_group.setExclusive(True)
        for cat in PRESET_CATEGORIES:
            btn = QPushButton(cat.replace("&", "&&"))
            btn.setCheckable(True)
            btn.setProperty("class", "filterChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if cat == "All":
                btn.setChecked(True)
            btn.clicked.connect(lambda checked, c=cat: self._set_category(c))
            self._cat_group.addButton(btn)
            cat_row.addWidget(btn)
        cat_row.addStretch(1)
        presets_lay.addLayout(cat_row)

        self._preset_group = QButtonGroup(self)
        self._preset_group.setExclusive(True)
        self._preset_buttons: dict[str, QPushButton] = {}
        self._preset_grid = QGridLayout()
        self._preset_grid.setSpacing(8)
        presets_lay.addLayout(self._preset_grid)
        root.addWidget(presets_card)

        # Custom Profiles Card
        custom_card = QFrame()
        custom_card.setProperty("class", "card")
        custom_lay = QVBoxLayout(custom_card)
        custom_lay.setContentsMargins(20, 16, 20, 16)
        custom_lay.setSpacing(10)

        chdr = QHBoxLayout()
        ct2 = QLabel("Custom Profiles")
        ct2.setObjectName("sectionTitle")
        save_btn = QPushButton("Save Current")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save_custom)
        del_btn = QPushButton("Delete")
        del_btn.clicked.connect(self._delete_custom)
        imp_btn = QPushButton("Import")
        imp_btn.clicked.connect(self._import_custom)
        exp_btn = QPushButton("Export")
        exp_btn.clicked.connect(self._export_custom)
        chdr.addWidget(ct2)
        chdr.addStretch(1)
        chdr.addWidget(save_btn)
        chdr.addWidget(del_btn)
        chdr.addWidget(imp_btn)
        chdr.addWidget(exp_btn)
        custom_lay.addLayout(chdr)

        self._custom_grid = QGridLayout()
        self._custom_grid.setSpacing(8)
        custom_lay.addLayout(self._custom_grid)
        self._custom_buttons: dict[str, QPushButton] = {}
        self._selected_custom_name: str | None = None
        root.addWidget(custom_card)
        root.addStretch(1)

        self._rebuild_preset_grid()
        self._reload_custom_buttons()
        self.set_palette(self._palette)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.curve.set_palette(palette)
        for lbl in self._db_labels:
            lbl.setStyleSheet(
                f"font-size: 11px; font-weight: 600; color: {palette.accent_text};"
            )

    def _set_category(self, category: str) -> None:
        self._active_category = category
        self._rebuild_preset_grid()

    def _rebuild_preset_grid(self) -> None:
        active_name = self.active_label.text()
        while self._preset_grid.count():
            item = self._preset_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                self._preset_group.removeButton(w)
                w.deleteLater()
        self._preset_buttons.clear()

        items = [
            p for p in OFFICIAL_PRESETS
            if self._active_category == "All" or p.category == self._active_category
        ]
        cols = 4
        for idx, preset in enumerate(items):
            btn = QPushButton(preset.name)
            btn.setCheckable(True)
            btn.setProperty("class", "chip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if preset.name == active_name:
                btn.setChecked(True)
            btn.clicked.connect(lambda checked, p=preset: self._apply_preset(p))
            self._preset_group.addButton(btn)
            self._preset_buttons[preset.name] = btn
            self._preset_grid.addWidget(btn, idx // cols, idx % cols)

    def _reload_custom_buttons(self) -> None:
        while self._custom_grid.count():
            item = self._custom_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                if isinstance(w, QPushButton):
                    self._preset_group.removeButton(w)
                w.deleteLater()
        self._custom_buttons.clear()
        customs = self.store.load()
        if not customs:
            hint = QLabel("No saved custom profiles yet. Adjust the equalizer above and click Save Current.")
            hint.setObjectName("muted")
            self._custom_grid.addWidget(hint, 0, 0)
            return
        cols = 4
        for idx, preset in enumerate(customs):
            btn = QPushButton(preset.name)
            btn.setCheckable(True)
            btn.setProperty("class", "chip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, p=preset: self._apply_custom_preset(p))
            self._preset_group.addButton(btn)
            self._custom_buttons[preset.name] = btn
            self._custom_grid.addWidget(btn, idx // cols, idx % cols)

    def set_state(self, eq: EqualizerConfig) -> None:
        self._suppress_emit = True
        try:
            self._current_preset_id = eq.preset_id
            bands = eq.visible_bands
            for sl, lbl, val in zip(self._sliders, self._db_labels, bands):
                clamped = max(-60, min(60, val))
                sl.setValue(clamped)
                lbl.setText(f"{clamped / 10.0:+.1f}")
            self.curve.set_bands(bands)
            name, is_custom = match_preset_for_config(eq, self.store.load())
            self.active_label.setText(name)
            btn = self._custom_buttons.get(name) if is_custom else self._preset_buttons.get(name)
            if btn is not None:
                btn.setChecked(True)
                self._selected_custom_name = name if is_custom else None
            else:
                self._preset_group.setExclusive(False)
                for b in self._preset_group.buttons():
                    b.setChecked(False)
                self._preset_group.setExclusive(True)
                self._selected_custom_name = None
        finally:
            self._suppress_emit = False

    def _current_bands(self) -> list[int]:
        return [sl.value() for sl in self._sliders]

    def _on_curve_dragged(self, idx: int, tenths_db: int) -> None:
        self._sliders[idx].setValue(tenths_db)

    def _on_slider_moved(self) -> None:
        bands = self._current_bands()
        for lbl, val in zip(self._db_labels, bands):
            lbl.setText(f"{val / 10.0:+.1f}")
        self.curve.set_bands(bands)
        if self._suppress_emit:
            return
        self._current_preset_id = CUSTOM_PRESET_ID
        self.active_label.setText("Custom")
        self._debounce.start()

    def _emit_current_eq(self) -> None:
        self.eq_changed.emit(self._current_preset_id, self._current_bands())

    def _apply_preset(self, preset: EqualizerPreset) -> None:
        self._suppress_emit = True
        try:
            self._current_preset_id = preset.id
            self._selected_custom_name = None
            for sl, lbl, val in zip(self._sliders, self._db_labels, preset.visible_bands):
                sl.setValue(val)
                lbl.setText(f"{val / 10.0:+.1f}")
            self.curve.set_bands(preset.visible_bands)
            self.active_label.setText(preset.name)
        finally:
            self._suppress_emit = False
        self.eq_changed.emit(preset.id, list(preset.visible_bands))

    def _apply_custom_preset(self, preset: EqualizerPreset) -> None:
        self._suppress_emit = True
        try:
            self._current_preset_id = CUSTOM_PRESET_ID
            self._selected_custom_name = preset.name
            for sl, lbl, val in zip(self._sliders, self._db_labels, preset.visible_bands):
                sl.setValue(val)
                lbl.setText(f"{val / 10.0:+.1f}")
            self.curve.set_bands(preset.visible_bands)
            self.active_label.setText(preset.name)
        finally:
            self._suppress_emit = False
        self.eq_changed.emit(CUSTOM_PRESET_ID, list(preset.visible_bands))

    def _flatten(self) -> None:
        self._apply_preset(OFFICIAL_PRESETS[0])

    def _save_custom(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Custom Profile", "Profile name:")
        if not ok or not name.strip():
            return
        clean = name.strip()
        self.store.upsert(clean, self._current_bands())
        self._reload_custom_buttons()
        self.active_label.setText(clean)
        self._selected_custom_name = clean
        btn = self._custom_buttons.get(clean)
        if btn:
            btn.setChecked(True)

    def _delete_custom(self) -> None:
        if not self._selected_custom_name:
            QMessageBox.information(self, "Delete Profile", "Select a saved custom profile first.")
            return
        self.store.delete(self._selected_custom_name)
        self._selected_custom_name = None
        self._reload_custom_buttons()

    def _import_custom(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Custom Profiles", "", "JSON Files (*.json)")
        if not path:
            return
        try:
            self.store.import_from(Path(path))
            self._reload_custom_buttons()
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))

    def _export_custom(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Custom Profiles", "soundcore_eq.json", "JSON Files (*.json)")
        if not path:
            return
        try:
            self.store.export_to(Path(path))
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))
