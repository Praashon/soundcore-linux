"""Threaded RFCOMM client and mock simulator for Soundcore headphones."""

from __future__ import annotations

import copy
import socket
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence

from soundcore_linux.protocol import (
    A3004_CAPABILITIES,
    AmbientSoundMode,
    AmbientSoundModeCycle,
    AutoPowerOff,
    DeviceCapabilities,
    DeviceState,
    DualConnectionDevice,
    EqualizerConfig,
    InboundPacket,
    NoiseCancelingMode,
    PacketDeframer,
    SoundModes,
    TransparencyMode,
    build_dual_connect,
    build_dual_disconnect,
    build_dual_forget,
    build_request_battery,
    build_request_charging,
    build_request_dual_connections,
    build_request_eq,
    build_request_sound_modes,
    build_request_state,
    build_set_ambient_sound_mode_cycle,
    build_set_auto_power_off,
    build_set_dual_connections_enabled,
    build_set_equalizer,
    build_set_equalizer_with_drc,
    build_set_sound_modes,
    capabilities_for_model,
    parse_battery_level,
    parse_charging_status,
    parse_dual_connections,
    parse_equalizer_update,
    parse_sound_modes_update,
    parse_state_update,
)

from .discovery import is_valid_mac, load_channel_cache, save_channel_cache

StateCallback = Callable[[DeviceState], None]
PacketLogCallback = Callable[[str, bytes], None]  # direction ("TX"|"RX"), raw bytes
ConnectionCallback = Callable[[bool, str], None]  # connected, message


class SoundcoreError(RuntimeError):
    """Raised when RFCOMM communication fails."""


class AbstractSoundcoreClient(ABC):
    def __init__(self) -> None:
        self._state_callbacks: list[StateCallback] = []
        self._packet_callbacks: list[PacketLogCallback] = []
        self._conn_callbacks: list[ConnectionCallback] = []
        self.state = DeviceState()
        self.capabilities: DeviceCapabilities = A3004_CAPABILITIES
        self.device_name: str = "soundcore Q20i"
        self.mac: str = ""
        self.channel: int | None = None

    def on_state_change(self, cb: StateCallback) -> None:
        self._state_callbacks.append(cb)

    def on_packet(self, cb: PacketLogCallback) -> None:
        self._packet_callbacks.append(cb)

    def on_connection_change(self, cb: ConnectionCallback) -> None:
        self._conn_callbacks.append(cb)

    def _emit_state(self) -> None:
        snapshot = copy.deepcopy(self.state)
        for cb in list(self._state_callbacks):
            cb(snapshot)

    def _emit_packet(self, direction: str, raw: bytes) -> None:
        for cb in list(self._packet_callbacks):
            cb(direction, raw)

    def _emit_connection(self, connected: bool, message: str = "") -> None:
        for cb in list(self._conn_callbacks):
            cb(connected, message)

    @property
    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    def connect(self, mac: str, channel: int | None = None) -> DeviceState: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def refresh_state(self) -> DeviceState: ...

    @abstractmethod
    def refresh_dual_connections(self) -> list[DualConnectionDevice]: ...

    @abstractmethod
    def set_ambient_mode(self, mode: AmbientSoundMode) -> None: ...

    @abstractmethod
    def set_sound_modes(self, modes: SoundModes) -> None: ...

    @abstractmethod
    def set_mode_cycle(self, cycle: AmbientSoundModeCycle) -> None: ...

    @abstractmethod
    def set_equalizer(self, preset_id: int, bands_tenths_db: Sequence[int]) -> None: ...

    @abstractmethod
    def set_dual_connections_enabled(self, enabled: bool) -> None: ...

    @abstractmethod
    def dual_connect(self, mac: str) -> None: ...

    @abstractmethod
    def dual_disconnect(self, mac: str) -> None: ...

    @abstractmethod
    def dual_forget(self, mac: str) -> None: ...

    @abstractmethod
    def set_auto_power_off(self, enabled: bool, duration_index: int) -> None: ...


class SoundcoreClient(AbstractSoundcoreClient):
    """Real BlueZ RFCOMM client with background deframer & unsolicited event handling."""

    def __init__(self, device_name: str = "soundcore Q20i") -> None:
        super().__init__()
        self.device_name = device_name
        self._sock: socket.socket | None = None
        self._reader_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._send_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._wait_lock = threading.Lock()
        self._waiters: list[tuple[tuple[int, int], threading.Event, list[InboundPacket]]] = []
        self._connected = False
        self._dual_accum: dict[int, list[DualConnectionDevice]] = {}

    @property
    def is_connected(self) -> bool:
        return self._connected and self._sock is not None

    def connect(self, mac: str, channel: int | None = None) -> DeviceState:
        target_mac = mac.strip().upper()
        if not is_valid_mac(target_mac):
            raise SoundcoreError(f"Invalid Bluetooth MAC address: {mac!r}")
        if channel is not None and not (1 <= channel <= 30):
            raise SoundcoreError(f"Invalid RFCOMM channel: {channel!r}")
        self.disconnect()
        self.mac = target_mac

        candidates = self._channel_candidates(target_mac, channel)
        sock: socket.socket | None = None
        found_channel: int | None = None
        initial_state_raw: InboundPacket | None = None

        probe_pkt = build_request_state()
        for ch in candidates:
            s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            s.settimeout(0.8)
            try:
                s.connect((target_mac, ch))
                s.sendall(probe_pkt)
                deframer = PacketDeframer()
                t0 = time.monotonic()
                while time.monotonic() - t0 < 1.0:
                    try:
                        chunk = s.recv(1024)
                    except socket.timeout:
                        break
                    if not chunk:
                        break
                    for pkt in deframer.feed(chunk):
                        if pkt.command == (0x01, 0x01):
                            initial_state_raw = pkt
                            break
                    if initial_state_raw is not None:
                        break
                if initial_state_raw is not None:
                    sock = s
                    found_channel = ch
                    break
                s.close()
            except OSError:
                s.close()

        if sock is None or found_channel is None or initial_state_raw is None:
            raise SoundcoreError(
                f"Could not establish Soundcore RFCOMM protocol with {target_mac}. "
                "Make sure the headphones are powered on and connected."
            )

        sock.settimeout(0.25)
        self._sock = sock
        self.channel = found_channel
        self._connected = True
        save_channel_cache(target_mac, found_channel)

        self._emit_packet("TX", probe_pkt)
        self._handle_inbound(initial_state_raw)

        self._stop_event.clear()
        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            name="soundcore-rfcomm-reader",
            daemon=True,
        )
        self._reader_thread.start()
        self._emit_connection(True, f"Connected on RFCOMM channel {found_channel}")

        if self.capabilities.has_dual_connections:
            try:
                self.refresh_dual_connections()
            except SoundcoreError:
                pass

        return copy.deepcopy(self.state)

    def _channel_candidates(self, mac: str, explicit_channel: int | None) -> list[int]:
        seen: list[int] = []
        if explicit_channel is not None:
            seen.append(explicit_channel)
        cached = load_channel_cache().get(mac)
        if cached is not None and cached not in seen:
            seen.append(cached)
        # Channel 6 is standard on A3004 Q20i; try it early
        if 6 not in seen:
            seen.append(6)
        for ch in range(1, 21):
            if ch not in seen:
                seen.append(ch)
        return seen

    def disconnect(self) -> None:
        was_connected = self._connected
        self._connected = False
        self._stop_event.set()
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        thread = self._reader_thread
        self._reader_thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        if was_connected:
            self._emit_connection(False, "Disconnected")

    def _reader_loop(self) -> None:
        deframer = PacketDeframer()
        while not self._stop_event.is_set():
            sock = self._sock
            if sock is None:
                break
            try:
                chunk = sock.recv(1024)
            except socket.timeout:
                continue
            except OSError:
                if not self._stop_event.is_set():
                    self._connected = False
                    self._emit_connection(False, "Connection lost")
                break
            if not chunk:
                if not self._stop_event.is_set():
                    self._connected = False
                    self._emit_connection(False, "Device disconnected")
                break
            for pkt in deframer.feed(chunk):
                self._handle_inbound(pkt)

    def _handle_inbound(self, pkt: InboundPacket) -> None:
        self._emit_packet("RX", pkt.raw)
        changed = False
        with self._state_lock:
            cmd = pkt.command
            try:
                if cmd == (0x01, 0x01):
                    parsed = parse_state_update(pkt.body)
                    parsed.dual_devices = list(self.state.dual_devices)
                    self.state = parsed
                    self.capabilities = capabilities_for_model(
                        parsed.serial_number, self.device_name
                    )
                    self.state.battery_max = self.capabilities.battery_max_level
                    changed = True
                elif cmd == (0x01, 0x03):
                    self.state.battery_level = parse_battery_level(pkt.body)
                    changed = True
                elif cmd == (0x01, 0x04):
                    self.state.is_charging = parse_charging_status(pkt.body)
                    changed = True
                elif cmd == (0x02, 0x01):
                    self.state.equalizer = parse_equalizer_update(pkt.body)
                    changed = True
                elif cmd == (0x06, 0x01):
                    sm, counter = parse_sound_modes_update(pkt.body)
                    self.state.sound_modes = sm
                    if counter is not None:
                        self.state.counter = counter
                    changed = True
                elif cmd == (0x0B, 0x01):
                    total, idx, devs = parse_dual_connections(pkt.body)
                    if 1 <= total <= 16 and 1 <= idx <= total:
                        if idx == 1:
                            self._dual_accum.clear()
                        self._dual_accum[idx] = devs
                        if len(self._dual_accum) >= total:
                            merged: list[DualConnectionDevice] = []
                            for k in sorted(self._dual_accum):
                                merged.extend(self._dual_accum[k])
                            self.state.dual_devices = merged
                            self._dual_accum.clear()
                            changed = True
            except ValueError:
                pass

        if changed:
            self._emit_state()

        # Notify waiters
        with self._wait_lock:
            for expected_cmd, event, holder in list(self._waiters):
                if pkt.command == expected_cmd:
                    holder.append(pkt)
                    event.set()

    def _send_and_wait(
        self,
        raw_pkt: bytes,
        expected_cmd: tuple[int, int] | None = None,
        timeout: float = 1.5,
    ) -> InboundPacket | None:
        if not self.is_connected or self._sock is None:
            raise SoundcoreError("Not connected to any Soundcore device")

        waiter = None
        if expected_cmd is not None:
            event = threading.Event()
            holder: list[InboundPacket] = []
            waiter = (expected_cmd, event, holder)
            with self._wait_lock:
                self._waiters.append(waiter)

        try:
            with self._send_lock:
                sock = self._sock
                if sock is None:
                    raise SoundcoreError("Socket closed")
                try:
                    sock.sendall(raw_pkt)
                except OSError as exc:
                    self._connected = False
                    self._emit_connection(False, f"Write error: {exc}")
                    raise SoundcoreError(f"RFCOMM write failed: {exc}") from exc
                self._emit_packet("TX", raw_pkt)

            if waiter is None:
                return None
            _, event, holder = waiter
            if not event.wait(timeout):
                raise SoundcoreError(
                    f"Timed out waiting for response {expected_cmd[0]:02x},{expected_cmd[1]:02x}"
                )
            return holder[0] if holder else None
        finally:
            if waiter is not None:
                with self._wait_lock:
                    if waiter in self._waiters:
                        self._waiters.remove(waiter)

    def refresh_state(self) -> DeviceState:
        self._send_and_wait(build_request_state(), (0x01, 0x01), timeout=2.0)
        return copy.deepcopy(self.state)

    def refresh_battery(self) -> None:
        self._send_and_wait(build_request_battery(), (0x01, 0x03), timeout=1.5)
        self._send_and_wait(build_request_charging(), (0x01, 0x04), timeout=1.5)

    def refresh_dual_connections(self) -> list[DualConnectionDevice]:
        self._send_and_wait(build_request_dual_connections(), (0x0B, 0x01), timeout=2.0)
        return copy.deepcopy(self.state.dual_devices)

    def set_ambient_mode(self, mode: AmbientSoundMode) -> None:
        sm = SoundModes(
            ambient_sound_mode=mode,
            noise_canceling_mode=self.state.sound_modes.noise_canceling_mode,
            transparency_mode=self.state.sound_modes.transparency_mode,
            custom_noise_canceling=self.state.sound_modes.custom_noise_canceling,
        )
        self.set_sound_modes(sm)

    def set_sound_modes(self, modes: SoundModes) -> None:
        self._send_and_wait(build_set_sound_modes(modes), (0x06, 0x81), timeout=1.5)
        with self._state_lock:
            self.state.sound_modes = copy.deepcopy(modes)
        self._emit_state()

    def set_mode_cycle(self, cycle: AmbientSoundModeCycle) -> None:
        self._send_and_wait(build_set_ambient_sound_mode_cycle(cycle), (0x06, 0x82), timeout=1.5)
        with self._state_lock:
            self.state.mode_cycle = copy.deepcopy(cycle)
        self._emit_state()

    def set_equalizer(self, preset_id: int, bands_tenths_db: Sequence[int]) -> None:
        if self.capabilities.has_eq_drc:
            pkt = build_set_equalizer_with_drc(preset_id, bands_tenths_db)
            ack_cmd = (0x02, 0x83)
        else:
            pkt = build_set_equalizer(preset_id, bands_tenths_db)
            ack_cmd = (0x02, 0x81)
        self._send_and_wait(pkt, ack_cmd, timeout=1.5)
        vals = list(bands_tenths_db[:10])
        while len(vals) < 8:
            vals.append(0)
        if len(vals) == 8:
            vals.extend([0, -120])
        elif len(vals) == 9:
            vals.append(-120)
        with self._state_lock:
            self.state.equalizer = EqualizerConfig(preset_id=preset_id, bands=vals)
        self._emit_state()

    def set_dual_connections_enabled(self, enabled: bool) -> None:
        self._send_and_wait(build_set_dual_connections_enabled(enabled), (0x0B, 0x84), timeout=1.5)
        with self._state_lock:
            self.state.dual_connections_enabled = bool(enabled)
        self._emit_state()

    def dual_connect(self, mac: str) -> None:
        self._send_and_wait(build_dual_connect(mac), (0x0B, 0x82), timeout=2.0)
        self.refresh_dual_connections()

    def dual_disconnect(self, mac: str) -> None:
        self._send_and_wait(build_dual_disconnect(mac), (0x0B, 0x81), timeout=2.0)
        self.refresh_dual_connections()

    def dual_forget(self, mac: str) -> None:
        self._send_and_wait(build_dual_forget(mac), (0x0B, 0x83), timeout=2.0)
        self.refresh_dual_connections()

    def set_auto_power_off(self, enabled: bool, duration_index: int) -> None:
        self._send_and_wait(
            build_set_auto_power_off(enabled, duration_index), (0x01, 0x86), timeout=1.5
        )
        with self._state_lock:
            self.state.auto_power_off = AutoPowerOff(
                enabled=bool(enabled), duration_index=int(duration_index)
            )
        self._emit_state()

    def request_eq(self) -> EqualizerConfig:
        self._send_and_wait(build_request_eq(), (0x02, 0x01), timeout=1.5)
        return copy.deepcopy(self.state.equalizer)

    def request_sound_modes(self) -> SoundModes:
        self._send_and_wait(build_request_sound_modes(), (0x06, 0x01), timeout=1.5)
        return copy.deepcopy(self.state.sound_modes)


class MockSoundcoreClient(AbstractSoundcoreClient):
    """In-memory Q20i simulator for --demo mode and automated testing."""

    def __init__(self) -> None:
        super().__init__()
        self._connected = False
        self.device_name = "soundcore Q20i (Demo)"
        self.capabilities = A3004_CAPABILITIES
        self.state = DeviceState(
            battery_level=4,
            battery_max=5,
            is_charging=False,
            firmware_version="05.07",
            serial_number="3004A767764B9D84",
            equalizer=EqualizerConfig(preset_id=0x0002, bands=[40, 30, 10, 0, 0, 0, 0, 0, 0, -120]),
            sound_modes=SoundModes(
                ambient_sound_mode=AmbientSoundMode.NORMAL,
                noise_canceling_mode=NoiseCancelingMode.TRANSPORT,
                transparency_mode=TransparencyMode.FULLY_TRANSPARENT,
                custom_noise_canceling=0,
            ),
            dual_connections_enabled=True,
            dual_devices=[
                DualConnectionDevice(True, "3C:55:76:E9:57:34", "prashondev"),
                DualConnectionDevice(False, "70:35:7B:31:FA:14", "vivo V40"),
                DualConnectionDevice(False, "0C:2D:71:6E:64:9F", "Pujan"),
            ],
            auto_power_off=AutoPowerOff(enabled=True, duration_index=0),
            mode_cycle=AmbientSoundModeCycle(True, True, True),
        )

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self, mac: str = "84:9D:4B:76:67:A7", channel: int | None = 6) -> DeviceState:
        self.mac = mac
        self.channel = channel or 6
        self._connected = True
        self._emit_packet("TX", build_request_state())
        self._emit_connection(True, "Connected to Demo Q20i")
        self._emit_state()
        return copy.deepcopy(self.state)

    def disconnect(self) -> None:
        self._connected = False
        self._emit_connection(False, "Disconnected (Demo)")

    def refresh_state(self) -> DeviceState:
        self._emit_packet("TX", build_request_state())
        self._emit_state()
        return copy.deepcopy(self.state)

    def refresh_dual_connections(self) -> list[DualConnectionDevice]:
        self._emit_packet("TX", build_request_dual_connections())
        self._emit_state()
        return copy.deepcopy(self.state.dual_devices)

    def set_ambient_mode(self, mode: AmbientSoundMode) -> None:
        sm = copy.deepcopy(self.state.sound_modes)
        sm.ambient_sound_mode = mode
        self.set_sound_modes(sm)

    def set_sound_modes(self, modes: SoundModes) -> None:
        self._emit_packet("TX", build_set_sound_modes(modes))
        self.state.sound_modes = copy.deepcopy(modes)
        self._emit_state()

    def set_mode_cycle(self, cycle: AmbientSoundModeCycle) -> None:
        self._emit_packet("TX", build_set_ambient_sound_mode_cycle(cycle))
        self.state.mode_cycle = copy.deepcopy(cycle)
        self._emit_state()

    def set_equalizer(self, preset_id: int, bands_tenths_db: Sequence[int]) -> None:
        self._emit_packet("TX", build_set_equalizer_with_drc(preset_id, bands_tenths_db))
        vals = list(bands_tenths_db[:8]) + [0, -120]
        self.state.equalizer = EqualizerConfig(preset_id=preset_id, bands=vals)
        self._emit_state()

    def set_dual_connections_enabled(self, enabled: bool) -> None:
        self._emit_packet("TX", build_set_dual_connections_enabled(enabled))
        self.state.dual_connections_enabled = bool(enabled)
        self._emit_state()

    def dual_connect(self, mac: str) -> None:
        self._emit_packet("TX", build_dual_connect(mac))
        for d in self.state.dual_devices:
            if d.mac.upper() == mac.upper():
                d.connected = True
        self._emit_state()

    def dual_disconnect(self, mac: str) -> None:
        self._emit_packet("TX", build_dual_disconnect(mac))
        for d in self.state.dual_devices:
            if d.mac.upper() == mac.upper():
                d.connected = False
        self._emit_state()

    def dual_forget(self, mac: str) -> None:
        self._emit_packet("TX", build_dual_forget(mac))
        self.state.dual_devices = [
            d for d in self.state.dual_devices if d.mac.upper() != mac.upper()
        ]
        self._emit_state()

    def set_auto_power_off(self, enabled: bool, duration_index: int) -> None:
        self._emit_packet("TX", build_set_auto_power_off(enabled, duration_index))
        self.state.auto_power_off = AutoPowerOff(enabled=bool(enabled), duration_index=duration_index)
        self._emit_state()
