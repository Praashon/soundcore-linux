"""Main PyQt6 desktop window with sidebar navigation and live Light/Dark theming."""

from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from soundcore_linux.audio import MIX_PRESETS, SOUNDSCAPE_TRACKS, SoundscapeEngine
from soundcore_linux.bluetooth import DiscoveredDevice, discover_soundcore_devices
from soundcore_linux.protocol import (
    AUTO_POWER_OFF_LABELS,
    AmbientSoundMode,
    DeviceState,
    match_preset_for_config,
)

from .eq_widget import EqWidget
from .theme import LIGHT_PALETTE, ThemePalette
from .widgets import (
    BatteryPill,
    ModeOptionCard,
    SegmentedControl,
    ToggleSwitch,
    make_icon,
)

_NAV_ITEMS = (
    ("controls", "Controls", "headphones"),
    ("equalizer", "Equalizer", "sliders"),
    ("devices", "Devices", "devices"),
    ("soundscapes", "Soundscapes", "waves"),
    ("settings", "Settings", "settings"),
)


class MainWindow(QMainWindow):
    connect_requested = pyqtSignal(str, object)
    disconnect_requested = pyqtSignal()
    refresh_requested = pyqtSignal()
    mode_requested = pyqtSignal(int)
    mode_cycle_requested = pyqtSignal(bool, bool, bool)
    eq_requested = pyqtSignal(int, list)
    dual_refresh_requested = pyqtSignal()
    dual_enabled_requested = pyqtSignal(bool)
    dual_connect_requested = pyqtSignal(str)
    dual_disconnect_requested = pyqtSignal(str)
    dual_forget_requested = pyqtSignal(str)
    auto_off_requested = pyqtSignal(bool, int)
    theme_changed = pyqtSignal(str)  # "light" | "dark" | "system"
    tray_pref_changed = pyqtSignal(bool)

    def __init__(self, demo: bool = False, initial_theme: str = "system", minimize_to_tray: bool = True) -> None:
        super().__init__()
        self.demo = demo
        self.minimize_to_tray = minimize_to_tray
        self._palette: ThemePalette = LIGHT_PALETTE
        self._theme_mode: str = initial_theme
        self._suppress_ui = False
        self._allow_quit = False
        self._last_state: DeviceState | None = None
        self._connected = False
        self.soundscape = SoundscapeEngine()
        self._sleep_remaining_s = 0
        self._sleep_timer = QTimer(self)
        self._sleep_timer.setInterval(1000)
        self._sleep_timer.timeout.connect(self._on_sleep_tick)

        self.setWindowTitle("Soundcore Linux" + (" (Demo)" if demo else ""))
        self.resize(980, 680)
        self.setMinimumSize(820, 560)

        self._build_ui()
        self.set_palette(self._palette)
        self.refresh_device_list()

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left Sidebar
        sidebar = self._build_sidebar()
        outer.addWidget(sidebar)

        # Right Stacked Content Area
        content = QFrame()
        content.setObjectName("contentArea")
        clay = QVBoxLayout(content)
        clay.setContentsMargins(0, 0, 0, 0)
        clay.setSpacing(0)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._wrap_scroll(self._build_controls_page()))
        self.eq_widget = EqWidget()
        self.eq_widget.eq_changed.connect(self.eq_requested.emit)
        self.pages.addWidget(self._wrap_scroll(self.eq_widget))
        self.pages.addWidget(self._wrap_scroll(self._build_devices_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_soundscapes_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_settings_page()))

        clay.addWidget(self.pages)
        outer.addWidget(content, 1)

        self.select_page(0)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(0)
        lay.addWidget(inner)
        lay.addStretch(1)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(container)
        return area

    def _build_sidebar(self) -> QFrame:
        sb = QFrame()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(240)
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(16, 18, 16, 16)
        lay.setSpacing(14)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        self._brand_badge = QLabel()
        self._brand_badge.setFixedSize(30, 30)
        self._brand_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_title = QLabel("Soundcore")
        brand_title.setObjectName("brandTitle")
        brand_row.addWidget(self._brand_badge)
        brand_row.addWidget(brand_title)
        brand_row.addStretch(1)
        lay.addLayout(brand_row)

        # Compact device card
        dev_card = QFrame()
        dev_card.setObjectName("deviceCard")
        dlay = QVBoxLayout(dev_card)
        dlay.setContentsMargins(12, 12, 12, 12)
        dlay.setSpacing(8)

        name_row = QHBoxLayout()
        name_row.setSpacing(6)
        self.dev_name_lbl = QLabel("No device")
        self.dev_name_lbl.setObjectName("deviceName")
        self.model_badge = QLabel("Q20i")
        self.model_badge.setProperty("class", "pill")
        name_row.addWidget(self.dev_name_lbl, 1)
        name_row.addWidget(self.model_badge)
        dlay.addLayout(name_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        self.status_lbl = QLabel("● Disconnected")
        self.status_lbl.setObjectName("statusDisconnected")
        self.battery_pill = BatteryPill()
        meta_row.addWidget(self.status_lbl, 1)
        meta_row.addWidget(self.battery_pill)
        dlay.addLayout(meta_row)

        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(160)
        dlay.addWidget(self.device_combo)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.scan_btn = QPushButton("Scan")
        self.scan_btn.clicked.connect(self.refresh_device_list)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setObjectName("primaryBtn")
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        btn_row.addWidget(self.scan_btn)
        btn_row.addWidget(self.connect_btn, 1)
        dlay.addLayout(btn_row)
        lay.addWidget(dev_card)

        # Navigation buttons
        nav_lay = QVBoxLayout()
        nav_lay.setSpacing(4)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: list[tuple[QPushButton, str]] = []
        for idx, (_, label, icon_name) in enumerate(_NAV_ITEMS):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "navBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(lambda checked, i=idx: self.select_page(i))
            self._nav_group.addButton(btn)
            self._nav_buttons.append((btn, icon_name))
            nav_lay.addWidget(btn)
        lay.addLayout(nav_lay)

        lay.addStretch(1)

        div = QFrame()
        div.setObjectName("divider")
        lay.addWidget(div)

        # Theme switcher footer
        theme_lbl = QLabel("Appearance")
        theme_lbl.setObjectName("muted")
        lay.addWidget(theme_lbl)
        self.theme_switcher = SegmentedControl()
        self.theme_switcher.set_options([
            ("light", "Light", "sun"),
            ("dark", "Dark", "moon"),
            ("system", "Auto", "auto"),
        ])
        self.theme_switcher.set_value(self._theme_mode)
        self.theme_switcher.changed.connect(self._on_theme_selected)
        lay.addWidget(self.theme_switcher)

        return sb

    def _build_controls_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        ph = QVBoxLayout()
        ph.setSpacing(2)
        title = QLabel("Controls")
        title.setObjectName("pageTitle")
        sub = QLabel("Switch noise control modes and check your headset at a glance.")
        sub.setObjectName("pageSubtitle")
        ph.addWidget(title)
        ph.addWidget(sub)
        lay.addLayout(ph)

        # Ambient Sound Card
        mode_card = QFrame()
        mode_card.setProperty("class", "card")
        mlay = QVBoxLayout(mode_card)
        mlay.setContentsMargins(20, 18, 20, 20)
        mlay.setSpacing(14)

        mlbl = QLabel("Ambient Sound")
        mlbl.setObjectName("sectionTitle")
        mlay.addWidget(mlbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_buttons: dict[AmbientSoundMode, ModeOptionCard] = {}

        specs = [
            (AmbientSoundMode.NOISE_CANCELING, "anc", "Noise Cancellation", "Blocks low-frequency rumble."),
            (AmbientSoundMode.NORMAL, "normal", "Normal", "Balanced passive sound."),
            (AmbientSoundMode.TRANSPARENCY, "transparency", "Transparency", "Hear your surroundings clearly."),
        ]
        for mode, icon_name, label, desc in specs:
            card_btn = ModeOptionCard(icon_name, label, desc)
            card_btn.clicked.connect(lambda checked, m=mode: self._on_mode_btn_clicked(m))
            self._mode_group.addButton(card_btn)
            self._mode_buttons[mode] = card_btn
            btn_row.addWidget(card_btn, 1)
        mlay.addLayout(btn_row)
        lay.addWidget(mode_card)

        # Physical NC Button Cycle Card
        cyc_card = QFrame()
        cyc_card.setProperty("class", "card")
        cylay = QVBoxLayout(cyc_card)
        cylay.setContentsMargins(20, 16, 20, 18)
        cylay.setSpacing(10)

        cy_title = QLabel("Headphone Button Cycle")
        cy_title.setObjectName("sectionTitle")
        cy_sub = QLabel("Choose which modes the physical NC button cycles through.")
        cy_sub.setObjectName("muted")
        cylay.addWidget(cy_title)
        cylay.addWidget(cy_sub)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(8)
        self.chk_cyc_anc = QPushButton("Noise Cancellation")
        self.chk_cyc_trans = QPushButton("Transparency")
        self.chk_cyc_norm = QPushButton("Normal")
        for chip in (self.chk_cyc_anc, self.chk_cyc_trans, self.chk_cyc_norm):
            chip.setCheckable(True)
            chip.setChecked(True)
            chip.setProperty("class", "chip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.toggled.connect(self._on_cycle_toggled)
            chip_row.addWidget(chip)
        chip_row.addStretch(1)
        cylay.addLayout(chip_row)
        lay.addWidget(cyc_card)

        # Quick Overview 3-column strip
        ov_row = QHBoxLayout()
        ov_row.setSpacing(14)

        self.ov_eq_val, eq_card = self._make_overview_card("Equalizer", "Bass Booster", "Adjust EQ", lambda: self.select_page(1))
        self.ov_dual_val, dual_card = self._make_overview_card("Dual Connections", "On · 1 active", "Manage", lambda: self.select_page(2))
        self.ov_apo_val, apo_card = self._make_overview_card("Auto Power Off", "10 min", "Configure", lambda: self.select_page(4))

        ov_row.addWidget(eq_card, 1)
        ov_row.addWidget(dual_card, 1)
        ov_row.addWidget(apo_card, 1)
        lay.addLayout(ov_row)

        return page

    def _make_overview_card(self, heading: str, value: str, link_text: str, on_click) -> tuple[QLabel, QFrame]:
        card = QFrame()
        card.setProperty("class", "card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(18, 14, 18, 14)
        cl.setSpacing(6)
        h = QLabel(heading)
        h.setObjectName("muted")
        v = QLabel(value)
        v.setObjectName("metricValue")
        btn = QPushButton(link_text)
        btn.setObjectName("ghostBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(on_click)
        cl.addWidget(h)
        cl.addWidget(v)
        b_row = QHBoxLayout()
        b_row.setContentsMargins(0, 2, 0, 0)
        b_row.addWidget(btn)
        b_row.addStretch(1)
        cl.addLayout(b_row)
        return v, card

    def _build_devices_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        ph = QVBoxLayout()
        ph.setSpacing(2)
        title = QLabel("Devices")
        title.setObjectName("pageTitle")
        sub = QLabel("Connect to two devices at once and manage paired hosts.")
        sub.setObjectName("pageSubtitle")
        ph.addWidget(title)
        ph.addWidget(sub)
        lay.addLayout(ph)

        card = QFrame()
        card.setProperty("class", "card")
        clay = QVBoxLayout(card)
        clay.setContentsMargins(20, 16, 20, 18)
        clay.setSpacing(14)

        top = QHBoxLayout()
        info = QVBoxLayout()
        info.setSpacing(2)
        t = QLabel("Dual Connections")
        t.setObjectName("sectionTitle")
        d = QLabel("Stay connected to both your computer and phone simultaneously.")
        d.setObjectName("muted")
        info.addWidget(t)
        info.addWidget(d)
        self.dual_enabled_switch = ToggleSwitch()
        self.dual_enabled_switch.toggled.connect(self._on_dual_enabled_toggled)
        self.dual_refresh_btn = QPushButton("Refresh")
        self.dual_refresh_btn.setIconSize(QSize(14, 14))
        self.dual_refresh_btn.clicked.connect(self.dual_refresh_requested.emit)
        top.addLayout(info, 1)
        top.addWidget(self.dual_refresh_btn)
        top.addSpacing(8)
        top.addWidget(self.dual_enabled_switch)
        clay.addLayout(top)

        div = QFrame()
        div.setObjectName("divider")
        clay.addWidget(div)

        self._dual_list_layout = QVBoxLayout()
        self._dual_list_layout.setSpacing(8)
        clay.addLayout(self._dual_list_layout)
        lay.addWidget(card)
        return page

    def _build_soundscapes_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        ph = QVBoxLayout()
        ph.setSpacing(2)
        title = QLabel("Soundscapes")
        title.setObjectName("pageTitle")
        sub = QLabel("Mix gentle background audio for focus, rest, or masking noise.")
        sub.setObjectName("pageSubtitle")
        ph.addWidget(title)
        ph.addWidget(sub)
        lay.addLayout(ph)

        ctrl_card = QFrame()
        ctrl_card.setProperty("class", "card")
        clay = QVBoxLayout(ctrl_card)
        clay.setContentsMargins(20, 16, 20, 16)
        clay.setSpacing(14)

        top = QHBoxLayout()
        self.wn_play_btn = QPushButton("Play Mix")
        self.wn_play_btn.setObjectName("primaryBtn")
        self.wn_play_btn.setIconSize(QSize(14, 14))
        self.wn_play_btn.clicked.connect(self.toggle_white_noise)
        clear_btn = QPushButton("Reset")
        clear_btn.clicked.connect(self._reset_white_noise)
        top.addWidget(self.wn_play_btn)
        top.addWidget(clear_btn)
        top.addSpacing(14)
        mv_lbl = QLabel("Volume")
        mv_lbl.setObjectName("muted")
        self.wn_master = QSlider(Qt.Orientation.Horizontal)
        self.wn_master.setRange(0, 100)
        self.wn_master.setValue(70)
        self.wn_master.valueChanged.connect(self._on_master_volume_changed)
        self.wn_master_lbl = QLabel("70%")
        self.wn_master_lbl.setMinimumWidth(38)
        self.wn_master_lbl.setObjectName("secondary")
        top.addWidget(mv_lbl)
        top.addWidget(self.wn_master, 1)
        top.addWidget(self.wn_master_lbl)
        top.addSpacing(14)
        st_lbl = QLabel("Timer")
        st_lbl.setObjectName("muted")
        self.sleep_combo = QComboBox()
        self.sleep_combo.addItem("Off", 0)
        self.sleep_combo.addItem("5 min", 300)
        self.sleep_combo.addItem("15 min", 900)
        self.sleep_combo.addItem("30 min", 1800)
        self.sleep_combo.addItem("60 min", 3600)
        self.sleep_combo.currentIndexChanged.connect(self._on_sleep_timer_changed)
        self.sleep_lbl = QLabel("")
        self.sleep_lbl.setObjectName("muted")
        top.addWidget(st_lbl)
        top.addWidget(self.sleep_combo)
        top.addWidget(self.sleep_lbl)
        clay.addLayout(top)

        mix_row = QHBoxLayout()
        mix_row.setSpacing(6)
        ml = QLabel("Quick mixes:")
        ml.setObjectName("muted")
        mix_row.addWidget(ml)
        for mname, levels in MIX_PRESETS.items():
            b = QPushButton(mname)
            b.setProperty("class", "filterChip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked, lv=levels: self._apply_mix_preset(lv))
            mix_row.addWidget(b)
        mix_row.addStretch(1)
        clay.addLayout(mix_row)
        lay.addWidget(ctrl_card)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self._wn_sliders: dict[str, QSlider] = {}
        self._wn_labels: dict[str, QLabel] = {}
        for idx, track in enumerate(SOUNDSCAPE_TRACKS):
            card = QFrame()
            card.setObjectName("trackCard")
            bl = QVBoxLayout(card)
            bl.setContentsMargins(16, 14, 16, 14)
            bl.setSpacing(6)
            hdr = QHBoxLayout()
            nl = QLabel(track.name)
            nl.setObjectName("sectionTitle")
            vl = QLabel("0%")
            vl.setObjectName("muted")
            hdr.addWidget(nl)
            hdr.addStretch(1)
            hdr.addWidget(vl)
            dl = QLabel(track.description)
            dl.setObjectName("muted")
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, 100)
            sl.setValue(0)
            sl.valueChanged.connect(lambda val, tid=track.track_id: self._on_track_volume(tid, val))
            bl.addLayout(hdr)
            bl.addWidget(dl)
            bl.addSpacing(2)
            bl.addWidget(sl)
            grid.addWidget(card, idx // 2, idx % 2)
            self._wn_sliders[track.track_id] = sl
            self._wn_labels[track.track_id] = vl
        lay.addLayout(grid)
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        ph = QVBoxLayout()
        ph.setSpacing(2)
        title = QLabel("Settings")
        title.setObjectName("pageTitle")
        sub = QLabel("Headset preferences, appearance, and device details.")
        sub.setObjectName("pageSubtitle")
        ph.addWidget(title)
        ph.addWidget(sub)
        lay.addLayout(ph)

        # Auto Power Off Card
        apo_card = QFrame()
        apo_card.setProperty("class", "card")
        al = QVBoxLayout(apo_card)
        al.setContentsMargins(20, 16, 20, 18)
        al.setSpacing(12)
        top = QHBoxLayout()
        info = QVBoxLayout()
        info.setSpacing(2)
        t = QLabel("Auto Power Off")
        t.setObjectName("sectionTitle")
        d = QLabel("Automatically turn off the headphones when idle.")
        d.setObjectName("muted")
        info.addWidget(t)
        info.addWidget(d)
        self.apo_switch = ToggleSwitch()
        self.apo_switch.toggled.connect(self._on_auto_off_changed)
        top.addLayout(info, 1)
        top.addWidget(self.apo_switch)
        al.addLayout(top)
        self.apo_seg = SegmentedControl()
        self.apo_seg.set_options([(str(k), v, None) for k, v in AUTO_POWER_OFF_LABELS.items()])
        self.apo_seg.set_value("0")
        self.apo_seg.changed.connect(lambda _: self._on_auto_off_changed())
        al.addWidget(self.apo_seg)
        lay.addWidget(apo_card)

        # Appearance & Behavior Card
        pref_card = QFrame()
        pref_card.setProperty("class", "card")
        pl = QVBoxLayout(pref_card)
        pl.setContentsMargins(20, 16, 20, 18)
        pl.setSpacing(14)
        pt = QLabel("Appearance & Behavior")
        pt.setObjectName("sectionTitle")
        pl.addWidget(pt)

        th_row = QHBoxLayout()
        th_lbl = QLabel("Theme")
        th_lbl.setObjectName("secondary")
        self.settings_theme_seg = SegmentedControl()
        self.settings_theme_seg.set_options([
            ("light", "Light", "sun"),
            ("dark", "Dark", "moon"),
            ("system", "Follow System", "auto"),
        ])
        self.settings_theme_seg.set_value(self._theme_mode)
        self.settings_theme_seg.changed.connect(self._on_theme_selected)
        th_row.addWidget(th_lbl)
        th_row.addStretch(1)
        th_row.addWidget(self.settings_theme_seg)
        pl.addLayout(th_row)

        tr_row = QHBoxLayout()
        tr_info = QVBoxLayout()
        tr_info.setSpacing(1)
        tr_t = QLabel("Keep running in system tray")
        tr_t.setObjectName("secondary")
        tr_d = QLabel("Closing the window minimizes the app to the tray.")
        tr_d.setObjectName("muted")
        tr_info.addWidget(tr_t)
        tr_info.addWidget(tr_d)
        self.tray_switch = ToggleSwitch()
        self.tray_switch.setChecked(self.minimize_to_tray)
        self.tray_switch.toggled.connect(self._on_tray_pref_toggled)
        tr_row.addLayout(tr_info, 1)
        tr_row.addWidget(self.tray_switch)
        pl.addLayout(tr_row)
        lay.addWidget(pref_card)

        # Device Info Card
        info_card = QFrame()
        info_card.setProperty("class", "card")
        il = QGridLayout(info_card)
        il.setContentsMargins(20, 16, 20, 18)
        il.setVerticalSpacing(10)
        il.setHorizontalSpacing(20)
        ihdr = QHBoxLayout()
        it = QLabel("Device Information")
        it.setObjectName("sectionTitle")
        ref_btn = QPushButton("Refresh")
        ref_btn.clicked.connect(self.refresh_requested.emit)
        ihdr.addWidget(it)
        ihdr.addStretch(1)
        ihdr.addWidget(ref_btn)
        il.addLayout(ihdr, 0, 0, 1, 2)

        self.info_labels: dict[str, QLabel] = {}
        rows = [
            ("model", "Model"),
            ("firmware", "Firmware"),
            ("serial", "Serial Number"),
            ("mac", "Bluetooth Address"),
            ("battery", "Battery"),
        ]
        for row_idx, (key, label) in enumerate(rows, start=1):
            kl = QLabel(label)
            kl.setObjectName("muted")
            vl = QLabel("--")
            vl.setObjectName("secondary")
            il.addWidget(kl, row_idx, 0)
            il.addWidget(vl, row_idx, 1, Qt.AlignmentFlag.AlignRight)
            self.info_labels[key] = vl
        lay.addWidget(info_card)

        # Collapsible Protocol Log
        log_card = QFrame()
        log_card.setProperty("class", "card")
        ll = QVBoxLayout(log_card)
        ll.setContentsMargins(20, 14, 20, 14)
        ll.setSpacing(10)
        lhdr = QHBoxLayout()
        lt = QLabel("Diagnostics")
        lt.setObjectName("sectionTitle")
        self._log_toggle_btn = QPushButton("Show Protocol Log")
        self._log_toggle_btn.setCheckable(True)
        self._log_toggle_btn.clicked.connect(self._toggle_protocol_log)
        self._log_clear_btn = QPushButton("Clear")
        self._log_clear_btn.setVisible(False)
        lhdr.addWidget(lt)
        lhdr.addStretch(1)
        lhdr.addWidget(self._log_clear_btn)
        lhdr.addWidget(self._log_toggle_btn)
        ll.addLayout(lhdr)

        self.packet_log = QPlainTextEdit()
        self.packet_log.setReadOnly(True)
        self.packet_log.setMinimumHeight(140)
        self.packet_log.setMaximumBlockCount(400)
        self.packet_log.setVisible(False)
        self._log_clear_btn.clicked.connect(self.packet_log.clear)
        ll.addWidget(self.packet_log)
        lay.addWidget(log_card)

        return page

    # ------------------------------------------------------------------
    # Theme & Navigation
    # ------------------------------------------------------------------

    def select_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        for i, (btn, _) in enumerate(self._nav_buttons):
            btn.setChecked(i == index)
        self._refresh_nav_icons()

    def set_theme_mode(self, mode: str) -> None:
        self._theme_mode = mode
        self.theme_switcher.set_value(mode)
        self.settings_theme_seg.set_value(mode)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._brand_badge.setStyleSheet(
            f"background-color: {palette.accent}; border-radius: 8px;"
        )
        self._brand_badge.setPixmap(make_icon("headphones", palette.accent_on, 16).pixmap(16, 16))
        self.battery_pill.set_palette(palette)
        self.theme_switcher.set_palette(palette)
        self.settings_theme_seg.set_palette(palette)
        self.apo_seg.set_palette(palette)
        self.dual_enabled_switch.set_palette(palette)
        self.apo_switch.set_palette(palette)
        self.tray_switch.set_palette(palette)
        self.eq_widget.set_palette(palette)
        for card_btn in self._mode_buttons.values():
            card_btn.set_palette(palette)
        self.dual_refresh_btn.setIcon(make_icon("refresh", palette.text_secondary, 14))
        self._refresh_play_icon()
        self._refresh_nav_icons()
        if self._last_state is not None:
            self._populate_dual_list(self._last_state)

    def _refresh_nav_icons(self) -> None:
        pal = self._palette
        for btn, icon_name in self._nav_buttons:
            color = pal.accent_text if btn.isChecked() else pal.text_muted
            btn.setIcon(make_icon(icon_name, color, 16))

    def _refresh_play_icon(self) -> None:
        icon_name = "stop" if self.soundscape.is_playing else "play"
        self.wn_play_btn.setIcon(make_icon(icon_name, self._palette.accent_on, 14))

    def _on_theme_selected(self, mode: str) -> None:
        self.set_theme_mode(mode)
        self.theme_changed.emit(mode)

    # ------------------------------------------------------------------
    # Device List & State Updates
    # ------------------------------------------------------------------

    def refresh_device_list(self) -> list[DiscoveredDevice]:
        self.device_combo.clear()
        if self.demo:
            self.device_combo.addItem("soundcore Q20i (Demo)", ("84:9D:4B:76:67:A7", 6))
            return []
        devices = discover_soundcore_devices()
        for dev in devices:
            self.device_combo.addItem(dev.name, (dev.mac, dev.cached_channel))
        if not devices:
            self.device_combo.addItem("No device found", ("", None))
        return devices

    def selected_device(self) -> tuple[str, int | None]:
        data = self.device_combo.currentData()
        if isinstance(data, tuple) and len(data) == 2:
            return (str(data[0]), data[1])
        return ("", None)

    def _on_connect_clicked(self) -> None:
        if self._connected:
            self.disconnect_requested.emit()
            return
        mac, ch = self.selected_device()
        if not mac:
            QMessageBox.information(
                self,
                "No Headphones Found",
                "Pair and connect your Soundcore headphones in Bluetooth settings, then click Scan.",
            )
            return
        self.connect_requested.emit(mac, ch)

    def set_connection_status(self, connected: bool, message: str = "") -> None:
        self._connected = connected
        if connected:
            self.status_lbl.setText("● Connected")
            self.status_lbl.setObjectName("statusConnected")
            self.connect_btn.setText("Disconnect")
            self.connect_btn.setObjectName("")
        else:
            self.status_lbl.setText("● Disconnected")
            self.status_lbl.setObjectName("statusDisconnected")
            self.connect_btn.setText("Connect")
            self.connect_btn.setObjectName("primaryBtn")
            self.battery_pill.set_battery(None, False)
        self.status_lbl.style().unpolish(self.status_lbl)
        self.status_lbl.style().polish(self.status_lbl)
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)

    def apply_device_state(self, state: DeviceState, mac: str = "", device_name: str = "") -> None:
        self._last_state = state
        self._suppress_ui = True
        try:
            display_name = device_name or ("soundcore Q20i" if state.model_code == "A3004" else "Soundcore")
            self.dev_name_lbl.setText(display_name)
            self.model_badge.setText(state.model_code)
            pct = state.battery_percent
            self.battery_pill.set_battery(pct, state.is_charging)

            mode_btn = self._mode_buttons.get(state.sound_modes.ambient_sound_mode)
            if mode_btn is not None:
                mode_btn.setChecked(True)

            self.chk_cyc_anc.setChecked(state.mode_cycle.noise_canceling)
            self.chk_cyc_trans.setChecked(state.mode_cycle.transparency)
            self.chk_cyc_norm.setChecked(state.mode_cycle.normal)

            self.eq_widget.set_state(state.equalizer)

            eq_name, _ = match_preset_for_config(state.equalizer, self.eq_widget.store.load())
            self.ov_eq_val.setText(eq_name)
            active_hosts = sum(1 for d in state.dual_devices if d.connected)
            if state.dual_connections_enabled:
                self.ov_dual_val.setText(f"On · {active_hosts} active")
            else:
                self.ov_dual_val.setText("Off")
            apo_label = AUTO_POWER_OFF_LABELS.get(state.auto_power_off.duration_index, "10 min")
            self.ov_apo_val.setText(apo_label if state.auto_power_off.enabled else "Off")

            self.dual_enabled_switch.setChecked(state.dual_connections_enabled)
            self._populate_dual_list(state)

            self.apo_switch.setChecked(state.auto_power_off.enabled)
            self.apo_seg.set_value(str(state.auto_power_off.duration_index))

            self.info_labels["model"].setText(
                f"soundcore Q20i ({state.model_code})" if state.model_code == "A3004" else state.model_code
            )
            self.info_labels["firmware"].setText(state.firmware_version or "--")
            self.info_labels["serial"].setText(state.serial_number or "--")
            self.info_labels["mac"].setText(mac or "--")
            chg = " (Charging)" if state.is_charging else ""
            self.info_labels["battery"].setText(f"{pct}%{chg}")
        finally:
            self._suppress_ui = False

    def _populate_dual_list(self, state: DeviceState) -> None:
        while self._dual_list_layout.count():
            item = self._dual_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        devs = state.dual_devices
        if not devs:
            empty = QLabel("No paired host devices reported yet. Click Refresh to load them.")
            empty.setObjectName("muted")
            self._dual_list_layout.addWidget(empty)
            return

        pal = self._palette
        for dev in devs:
            row = QFrame()
            row.setObjectName("hostRow")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 10, 14, 10)
            rl.setSpacing(12)

            lower = dev.name.lower()
            is_phone = any(k in lower for k in ("phone", "iphone", "pixel", "galaxy", "vivo", "oneplus", "xiaomi", "redmi", "android"))
            ico = QLabel()
            ico.setFixedSize(32, 32)
            ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ico.setStyleSheet(f"background-color: {pal.hover}; border-radius: 8px; border: none;")
            ico.setPixmap(make_icon("phone" if is_phone else "laptop", pal.text_secondary, 16).pixmap(16, 16))
            rl.addWidget(ico)

            txt = QVBoxLayout()
            txt.setSpacing(1)
            nm = QLabel(dev.name)
            nm.setStyleSheet("font-size: 13px; font-weight: 600;")
            mc = QLabel(dev.mac)
            mc.setObjectName("mono")
            txt.addWidget(nm)
            txt.addWidget(mc)
            rl.addLayout(txt, 1)

            pill = QLabel("Connected" if dev.connected else "Saved")
            pill.setProperty("class", "pillSuccess" if dev.connected else "pill")
            rl.addWidget(pill)

            if dev.connected:
                cd_btn = QPushButton("Disconnect")
                cd_btn.clicked.connect(lambda checked, m=dev.mac: self.dual_disconnect_requested.emit(m))
            else:
                cd_btn = QPushButton("Connect")
                cd_btn.clicked.connect(lambda checked, m=dev.mac: self.dual_connect_requested.emit(m))
            fg_btn = QPushButton("Forget")
            fg_btn.setObjectName("dangerBtn")
            fg_btn.clicked.connect(lambda checked, m=dev.mac, n=dev.name: self._confirm_forget(m, n))
            rl.addWidget(cd_btn)
            rl.addWidget(fg_btn)
            self._dual_list_layout.addWidget(row)

    def _confirm_forget(self, mac: str, name: str) -> None:
        reply = QMessageBox.question(
            self,
            "Forget Device",
            f"Remove '{name}' ({mac}) from the headset's paired list?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.dual_forget_requested.emit(mac)

    def _toggle_protocol_log(self, checked: bool) -> None:
        self.packet_log.setVisible(checked)
        self._log_clear_btn.setVisible(checked)
        self._log_toggle_btn.setText("Hide Protocol Log" if checked else "Show Protocol Log")

    def append_packet_log(self, direction: str, raw: bytes) -> None:
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        cmd = f"{raw[5]:02x},{raw[6]:02x}" if len(raw) >= 7 else "??,??"
        self.packet_log.appendPlainText(f"[{ts}] {direction} ({cmd}) [{len(raw):2d}B] {raw.hex(' ')}")

    # ------------------------------------------------------------------
    # Control Callbacks
    # ------------------------------------------------------------------

    def _on_mode_btn_clicked(self, mode: AmbientSoundMode) -> None:
        if not self._suppress_ui:
            self.mode_requested.emit(int(mode))

    def _on_cycle_toggled(self) -> None:
        if self._suppress_ui:
            return
        a, t, n = self.chk_cyc_anc.isChecked(), self.chk_cyc_trans.isChecked(), self.chk_cyc_norm.isChecked()
        if not (a or t or n):
            self._suppress_ui = True
            self.chk_cyc_norm.setChecked(True)
            self._suppress_ui = False
            n = True
        self.mode_cycle_requested.emit(a, t, n)

    def _on_dual_enabled_toggled(self, checked: bool) -> None:
        if not self._suppress_ui:
            self.dual_enabled_requested.emit(checked)

    def _on_auto_off_changed(self) -> None:
        if self._suppress_ui:
            return
        dur = int(self.apo_seg.value() or "0")
        self.auto_off_requested.emit(self.apo_switch.isChecked(), dur)

    def _on_tray_pref_toggled(self, checked: bool) -> None:
        self.minimize_to_tray = checked
        self.tray_pref_changed.emit(checked)

    # Soundscapes
    def toggle_white_noise(self) -> None:
        playing = self.soundscape.toggle()
        self.wn_play_btn.setText("Stop Mix" if playing else "Play Mix")
        self._refresh_play_icon()
        if playing and self._sleep_remaining_s > 0:
            self._sleep_timer.start()
        elif not playing:
            self._sleep_timer.stop()

    def _on_track_volume(self, track_id: str, val: int) -> None:
        self._wn_labels[track_id].setText(f"{val}%")
        self.soundscape.set_track_volume(track_id, val)

    def _on_master_volume_changed(self, val: int) -> None:
        self.wn_master_lbl.setText(f"{val}%")
        self.soundscape.set_master_volume(val)

    def _apply_mix_preset(self, levels: dict[str, int]) -> None:
        for tid, sl in self._wn_sliders.items():
            sl.setValue(levels.get(tid, 0))
        if not self.soundscape.is_playing:
            self.toggle_white_noise()

    def _reset_white_noise(self) -> None:
        for sl in self._wn_sliders.values():
            sl.setValue(0)
        if self.soundscape.is_playing:
            self.toggle_white_noise()

    def _on_sleep_timer_changed(self) -> None:
        secs = int(self.sleep_combo.currentData() or 0)
        self._sleep_remaining_s = secs
        if secs <= 0:
            self._sleep_timer.stop()
            self.sleep_lbl.setText("")
            self.soundscape.apply_scale(1.0)
        else:
            self.sleep_lbl.setText(f"{secs // 60}:00")
            if self.soundscape.is_playing:
                self._sleep_timer.start()

    def _on_sleep_tick(self) -> None:
        if self._sleep_remaining_s <= 0:
            self._sleep_timer.stop()
            if self.soundscape.is_playing:
                self.toggle_white_noise()
            self.soundscape.apply_scale(1.0)
            self.sleep_lbl.setText("Done")
            return
        self._sleep_remaining_s -= 1
        mins, secs = divmod(self._sleep_remaining_s, 60)
        self.sleep_lbl.setText(f"{mins}:{secs:02d}")
        if self._sleep_remaining_s < 15:
            self.soundscape.apply_scale(max(0.0, self._sleep_remaining_s / 15.0))

    def allow_quit(self) -> None:
        self._allow_quit = True

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.minimize_to_tray and not self._allow_quit:
            self.hide()
            event.ignore()
            return
        self.soundscape.stop()
        event.accept()
