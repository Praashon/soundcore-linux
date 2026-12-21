"""Soundcore RFCOMM packet framing, checksum calculation, and stream deframing."""

from __future__ import annotations

from dataclasses import dataclass

OUTBOUND_HEADER = b"\x08\xee\x00\x00\x00"
INBOUND_HEADER = b"\x09\xff\x00\x00\x01"
MIN_PACKET_LEN = 10
MAX_PACKET_LEN = 1024


def checksum(data: bytes) -> int:
    """Compute Soundcore's 8-bit additive checksum."""
    return sum(data) & 0xFF


def encode_packet(cmd_group: int, cmd_id: int, payload: bytes = b"") -> bytes:
    """Encode an outbound Soundcore packet.

    Frame layout:
        [0..4]  08 ee 00 00 00  (outbound header)
        [5]     cmd_group
        [6]     cmd_id
        [7..8]  total packet length (uint16 LE, including header, length, payload, checksum)
        [9..n]  payload
        [n+1]   checksum = sum(packet[0..n]) & 0xFF
    """
    if not (0 <= cmd_group <= 0xFF and 0 <= cmd_id <= 0xFF):
        raise ValueError("cmd_group and cmd_id must fit in one byte")
    total_len = len(OUTBOUND_HEADER) + 2 + 2 + len(payload) + 1
    if total_len > MAX_PACKET_LEN:
        raise ValueError(f"Packet length {total_len} exceeds maximum {MAX_PACKET_LEN}")
    body = (
        OUTBOUND_HEADER
        + bytes((cmd_group, cmd_id))
        + total_len.to_bytes(2, "little")
        + payload
    )
    return body + bytes((checksum(body),))


@dataclass(frozen=True)
class InboundPacket:
    """Parsed inbound Soundcore packet."""

    group: int
    cmd_id: int
    body: bytes
    raw: bytes

    @property
    def command(self) -> tuple[int, int]:
        return (self.group, self.cmd_id)

    @property
    def is_ack(self) -> bool:
        return self.cmd_id >= 0x80 and len(self.body) == 0


class PacketDeframer:
    """Incremental stream deframer for inbound Soundcore RFCOMM frames.

    Handles arbitrarily split reads, coalesced back-to-back packets, leading
    noise bytes, invalid lengths, and bad checksums without losing sync.
    """

    def __init__(self, header: bytes = INBOUND_HEADER) -> None:
        self._header = header
        self._buffer = bytearray()

    def reset(self) -> None:
        self._buffer.clear()

    def feed(self, chunk: bytes) -> list[InboundPacket]:
        if chunk:
            self._buffer.extend(chunk)
            max_buf = MAX_PACKET_LEN * 4
            if len(self._buffer) > max_buf:
                del self._buffer[: len(self._buffer) - max_buf]
        packets: list[InboundPacket] = []
        hdr_len = len(self._header)

        while len(self._buffer) >= hdr_len:
            idx = self._buffer.find(self._header)
            if idx < 0:
                # Keep at most hdr_len - 1 trailing bytes in case header spans chunks
                if len(self._buffer) >= hdr_len:
                    del self._buffer[: len(self._buffer) - (hdr_len - 1)]
                break
            if idx > 0:
                del self._buffer[:idx]

            if len(self._buffer) < MIN_PACKET_LEN:
                break

            total_len = int.from_bytes(self._buffer[7:9], "little")
            if total_len < MIN_PACKET_LEN or total_len > MAX_PACKET_LEN:
                # False header match; advance by one byte and resync
                del self._buffer[:1]
                continue

            if len(self._buffer) < total_len:
                break

            raw = bytes(self._buffer[:total_len])
            expected_chk = checksum(raw[:-1])
            if raw[-1] != expected_chk:
                # Corrupted frame; advance past first byte so a real header inside still parses
                del self._buffer[:1]
                continue

            del self._buffer[:total_len]
            packets.append(
                InboundPacket(
                    group=raw[5],
                    cmd_id=raw[6],
                    body=raw[9:-1],
                    raw=raw,
                )
            )

        return packets
