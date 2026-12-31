# SPDX-License-Identifier: AGPL-3.0-or-later
"""Messages and packets. docs/PROTOCOL.md describes them."""
import struct
from dataclasses import dataclass

VERSION = 1
PACKET_MAX = 244
MESSAGE_MAX = 1024
TEXT_MAX = 200
ELEMENTS = 16
IMAGES = 6
IMAGE_SIDE = 96
WIDTH, HEIGHT = 640, 480
FIRST, LAST = 1, 2

HELLO, PING, PUT, REMOVE, COMMIT, IMAGE, MIC, SETTINGS = 0x01, 0x02, 0x10, 0x11, 0x12, 0x13, 0x20, 0x21
WELCOME, EVENT, STATUS, AUDIO, ERROR = 0x81, 0x82, 0x83, 0x84, 0x85

EVENTS = {1: "tap", 2: "double_tap", 3: "long_press", 4: "swipe_forward", 5: "swipe_back",
          6: "head_up", 7: "head_down", 8: "put_on", 9: "taken_off", 10: "dismissed", 11: "resumed"}
DISPLAY = ("showing", "battery empty", "too warm", "sensor fault", "folded", "not worn", "idle")

SMALL, BODY, HUGE = 0, 1, 2         # HUGE has digits and ':' only
LINE = {SMALL: 30, BODY: 39, HUGE: 108}   # height of a line in pixels
LEFT, CENTER, RIGHT = 0, 1, 2
TOP, MIDDLE, BOTTOM = 0, 1, 2       # BOTTOM keeps the newest lines when there are too many


def utf8(text, limit=TEXT_MAX, tail=False):
    """Encode, cutting between characters to fit. tail keeps the end instead of the start."""
    raw = text.encode("utf-8", "replace")
    if len(raw) <= limit:
        return raw
    return (raw[-limit:] if tail else raw[:limit]).decode("utf-8", "ignore").encode()


@dataclass(frozen=True)
class _Element:
    x: int
    y: int
    w: int
    h: int

    def body(self, slot):
        kind, style, level, value, text = self._parts()
        if not 0 <= slot < ELEMENTS:
            raise ValueError(f"slot {slot} is not 0 to {ELEMENTS - 1}")
        if self.x < 0 or self.y < 0 or self.w < 0 or self.h < 0 or self.x + self.w > WIDTH or self.y + self.h > HEIGHT:
            raise ValueError(f"{self} is not inside {WIDTH} x {HEIGHT}")
        if not 0 <= level <= 15:
            raise ValueError("level is 0 to 15")
        return struct.pack("<BBBBhhHHH", slot, kind, style, level, self.x, self.y, self.w, self.h, value) + text


@dataclass(frozen=True)
class Text(_Element):
    text: str = ""
    size: int = BODY
    align: int = LEFT
    valign: int = TOP
    level: int = 15

    def _parts(self):
        return 1, self.size | self.align << 2 | self.valign << 4, self.level, 0, utf8(self.text, tail=self.valign == BOTTOM)


@dataclass(frozen=True)
class Clock(_Element):
    size: int = SMALL
    align: int = LEFT
    valign: int = TOP
    level: int = 15

    def _parts(self):
        return 6, self.size | self.align << 2 | self.valign << 4, self.level, 0, b""


@dataclass(frozen=True)
class Box(_Element):
    level: int = 15

    def _parts(self):
        return 2, 0, self.level, 0, b""


@dataclass(frozen=True)
class Outline(_Element):
    level: int = 15

    def _parts(self):
        return 3, 0, self.level, 0, b""


@dataclass(frozen=True)
class Bar(_Element):
    fraction: float = 0.0
    level: int = 15

    def _parts(self):
        return 4, 0, self.level, round(1000 * min(1.0, max(0.0, self.fraction))), b""


@dataclass(frozen=True)
class Picture(_Element):
    image: int = 0
    level: int = 15

    def _parts(self):
        return 5, 0, self.level, self.image, b""


class Sender:
    """Cuts messages into packets."""

    def __init__(self):
        self.seq = 0

    def packets(self, kind, body=b""):
        message = bytes([kind]) + body
        if len(message) > MESSAGE_MAX:
            raise ValueError("message too long")
        step, out = PACKET_MAX - 2, []
        for at in range(0, len(message), step):
            flags = (FIRST if at == 0 else 0) | (LAST if at + step >= len(message) else 0)
            out.append(bytes([VERSION << 4 | flags, self.seq]) + message[at:at + step])
            self.seq = (self.seq + 1) & 255
        return out


def read(packet):
    """(type, body) of a packet from the glasses, or None. They never split a message."""
    if len(packet) < 3 or len(packet) > PACKET_MAX or packet[0] != (VERSION << 4 | FIRST | LAST):
        return None
    return packet[2], bytes(packet[3:])


_STEPS = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107,
          118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
          1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894,
          6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767)
_CHANGE = (-1, -1, -1, -1, 2, 4, 6, 8)


def decode_audio(body):
    """(packet number, 320 samples at 16 kHz) from the body of an AUDIO message, or None."""
    if len(body) != 164 or body[2] > 88:
        return None
    value, step, number = struct.unpack_from("<hBB", body)
    samples = []
    for byte in body[4:]:
        for code in (byte >> 4, byte & 15):
            size = _STEPS[step]
            d = (size >> 3) + (size if code & 4 else 0) + (size >> 1 if code & 2 else 0) + (size >> 2 if code & 1 else 0)
            value = max(-32768, min(32767, value - d if code & 8 else value + d))
            step = max(0, min(88, step + _CHANGE[code & 7]))
            samples.append(value)
    return number, samples
