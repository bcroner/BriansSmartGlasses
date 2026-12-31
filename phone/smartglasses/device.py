# SPDX-License-Identifier: AGPL-3.0-or-later
"""The real firmware core, compiled for this computer and run with pretend sensors."""
import ctypes as C
import math
import os
import pathlib
import struct
import subprocess
import sysconfig
import zlib

from . import protocol as p

ROOT = pathlib.Path(__file__).resolve().parents[2]


class Out(C.Structure):
    _fields_ = [("display", C.c_uint8), ("redraw", C.c_uint8), ("mic_on", C.c_uint8), ("charge_ok", C.c_uint8),
                ("shut_down", C.c_uint8), ("drive_ppm", C.c_uint32), ("nits", C.c_uint32), ("projector_mw", C.c_uint32)]


def library():
    out = ROOT / "build" / ("smartglasses" + (sysconfig.get_config_var("SHLIB_SUFFIX") or ".so"))
    sources = sorted((ROOT / "firmware/src").glob("*.c"))
    inputs = sources + list((ROOT / "firmware").rglob("*.h"))
    if not out.exists() or out.stat().st_mtime < max(f.stat().st_mtime for f in inputs):
        out.parent.mkdir(exist_ok=True)
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O2", "-shared", "-fPIC", "-I", str(ROOT / "firmware/include"),
                        "-o", str(out), *map(str, sources)], check=True)
    lib = C.CDLL(str(out))
    lib.sg_sizeof.restype = C.c_uint32
    lib.sg_tick.restype = lib.sg_output.restype = C.POINTER(Out)
    lib.sg_send.restype = C.c_uint32
    lib.sg_init.argtypes = [C.c_void_p, C.c_uint32, C.c_uint32]
    lib.sg_link.argtypes = lib.sg_touch.argtypes = [C.c_void_p, C.c_int]
    lib.sg_receive.argtypes = [C.c_void_p, C.c_char_p, C.c_uint32]
    lib.sg_send.argtypes = lib.sg_draw.argtypes = [C.c_void_p, C.c_void_p]
    lib.sg_motion.argtypes = [C.c_void_p, C.c_int32, C.c_int32, C.c_int32]
    lib.sg_light.argtypes = lib.sg_tick.argtypes = [C.c_void_p, C.c_uint32]
    lib.sg_wear.argtypes = [C.c_void_p, C.c_int, C.c_int]
    lib.sg_power.argtypes = [C.c_void_p, C.c_uint32, C.c_int, C.c_int32, C.c_int32]
    lib.sg_audio.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32]
    lib.sg_output.argtypes = [C.c_void_p]
    return lib


class Device:
    TOUCHES = {name: code for code, name in p.EVENTS.items() if code <= 5}

    def __init__(self, boot_id=1, now_ms=0):
        self.lib = library()
        self.g = C.create_string_buffer(self.lib.sg_sizeof())
        self.fb = C.create_string_buffer(p.WIDTH * p.HEIGHT // 2)
        self._packet = C.create_string_buffer(p.PACKET_MAX)
        self.ms = now_ms
        self.worn, self.folded, self.lux, self.pitch = True, False, 500, 0.0
        self.cell_mv, self.charging, self.cell_c, self.skin_c, self.sensors = 3950, False, 28.0, 32.0, True
        self.send_to_phone = lambda packet: None
        self.lib.sg_init(self.g, boot_id, now_ms & 0xFFFFFFFF)
        self.out = self.lib.sg_output(self.g).contents
        self._sensed = None

    def link(self, up):
        self.lib.sg_link(self.g, int(up))

    def receive(self, packet):
        self.lib.sg_receive(self.g, bytes(packet), len(packet))

    def touch(self, name):
        self.lib.sg_touch(self.g, self.TOUCHES[name])

    def hear(self, samples):
        self.lib.sg_audio(self.g, (C.c_int16 * len(samples))(*samples), len(samples))

    def step(self, ms=40):
        """Let time pass, in one tick."""
        self.ms += ms
        L, g = self.lib, self.g
        L.sg_tick(g, self.ms & 0xFFFFFFFF)
        L.sg_wear(g, self.worn, self.folded)
        L.sg_light(g, int(self.lux))
        a = math.radians(self.pitch)
        L.sg_motion(g, round(1000 * math.sin(a)), 0, round(1000 * math.cos(a)))
        if self.sensors and (self._sensed is None or self.ms - self._sensed >= 1000):
            self._sensed = self.ms
            L.sg_power(g, int(self.cell_mv), self.charging, round(self.cell_c * 10), round(self.skin_c * 10))
        out = L.sg_tick(g, self.ms & 0xFFFFFFFF).contents
        if out.redraw:
            L.sg_draw(g, self.fb)
            out = L.sg_tick(g, self.ms & 0xFFFFFFFF).contents
        self.out = out
        while n := L.sg_send(g, self._packet):
            self.send_to_phone(self._packet.raw[:n])
        return out

    def run(self, seconds, also=None):
        for _ in range(round(seconds * 25)):
            self.step()
            if also:
                also()

    @property
    def display(self):
        return p.DISPLAY[self.out.display]

    def pixels(self):
        """One byte a pixel, 0 to 15. All dark when the display is off."""
        if self.out.display:
            return bytes(p.WIDTH * p.HEIGHT)
        raw = self.fb.raw
        out = bytearray(2 * len(raw))
        out[0::2] = bytes(b >> 4 for b in raw)
        out[1::2] = bytes(b & 15 for b in raw)
        return bytes(out)


def png(pixels, width=p.WIDTH, height=p.HEIGHT):
    table = bytes(min(255, i * 17) for i in range(256))
    grey = pixels.translate(table)
    raw = b"".join(b"\0" + grey[y * width:(y + 1) * width] for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b""))
