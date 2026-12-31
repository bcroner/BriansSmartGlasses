# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keeps the glasses showing what the phone wants, across lost packets and reconnections.

The transport is anything that carries packets in order: give it `send(packet)`, call
`receive(packet)` for each one that arrives, and call `tick()` a few times a second.
"""
import struct
import time

from . import protocol as p


class Glasses:
    def __init__(self, send, clock=time.monotonic, wall=time.time, zone_minutes=None, clock_24h=False):
        self._send, self._now, self._wall = send, clock, wall
        self._zone, self._24h = zone_minutes, clock_24h
        self._sender = p.Sender()
        self.connected = self.ready = False
        self.boot_id = None
        self.battery = self.charging = self.skin_c = None
        self.display = "idle"
        self.shown_scene = None
        self.mic_wanted = self.mic_on = False
        self.on_event = lambda name: None
        self.on_audio = lambda samples: None
        self.lost_audio = 0
        self._audio_next = None
        self._scene, self._sent = {}, {}
        self._images, self._images_sent = {}, {}
        self._valid_s = self._wake_s = 0
        self._deadline = None
        self._scene_no = 0
        self._bias, self._tilt = 0, 20
        self._hello_at = self._sent_at = self._heard_at = 0.0

    # --- what apps call ---

    def show(self, elements, valid_s=0, wake_s=0):
        """Replace the scene. elements: up to 16, or {slot: element}.

        valid_s: after this many seconds the glasses clear it by themselves; use it for anything
        that turns wrong with age, such as directions. 0 keeps it.
        wake_s: turn the display on for this long; 255 means as long as the scene stays.
        A wearer who has dismissed the display is not disturbed."""
        scene = dict(elements) if isinstance(elements, dict) else dict(enumerate(elements))
        for slot, e in scene.items():
            e.body(slot)                # raises before anything is sent
        if not 0 <= valid_s <= 65535 or not 0 <= wake_s <= 255:
            raise ValueError("valid_s is 0 to 65535 and wake_s 0 to 255")
        self._scene, self._valid_s, self._wake_s = scene, int(valid_s), int(wake_s)
        self._deadline = self._now() + valid_s if valid_s else None
        self._scene_no = (self._scene_no + 1) & 0xFFFF
        if self.ready:
            self._sync()

    def clear(self):
        self.show([])

    def image(self, slot, width, rows):
        """Store a picture: rows of `width` levels, 0 to 15. Up to 96 x 96, in 6 slots."""
        rows = [bytes(r) for r in rows]
        if not 0 <= slot < p.IMAGES or width % 2 or not 0 < width <= p.IMAGE_SIDE or not 0 < len(rows) <= p.IMAGE_SIDE:
            raise ValueError("a picture is up to 96 x 96 with an even width, in slot 0 to 5")
        if any(len(r) != width or max(r) > 15 for r in rows):
            raise ValueError("each row needs `width` levels from 0 to 15")
        self._images[slot] = (width, tuple(bytes(r[i] << 4 | r[i + 1] for i in range(0, width, 2)) for r in rows))
        if self.ready:
            self._sync_images()

    def mic(self, on):
        """The glasses show MIC in the lens and light a lamp outside while it is on."""
        self.mic_wanted = bool(on)
        if self.ready:
            self._message(p.MIC, bytes([on]))

    def settings(self, brightness=0, tilt_degrees=20):
        if not -4 <= brightness <= 4 or not 8 <= tilt_degrees <= 45:
            raise ValueError("brightness is -4 to 4, tilt 8 to 45")
        self._bias, self._tilt = int(brightness), int(tilt_degrees)
        if self.ready:
            self._message(p.SETTINGS, struct.pack("<bB", self._bias, self._tilt))

    # --- what the transport calls ---

    def link(self, up):
        self.connected, self.ready = bool(up), False
        if up:
            self._sender = p.Sender()
            self._hello()

    def tick(self):
        now = self._now()
        if self._deadline is not None and now >= self._deadline:
            self._deadline, self._scene, self._sent = None, {}, {}    # the glasses have done the same
        if not self.connected:
            return
        if self.ready and now - self._heard_at > 25:                  # they report every 10 s
            self.ready = False
        if not self.ready:
            if now - self._hello_at >= 1:
                self._hello()
        elif now - self._sent_at >= 2:
            self._message(p.PING)

    def receive(self, packet):
        got = p.read(packet)
        if not got or not self.connected:
            return
        kind, b = got
        self._heard_at = self._now()
        if kind == p.WELCOME and len(b) == 10:
            if b[0] != p.VERSION:
                return
            self.boot_id = struct.unpack_from("<I", b, 5)[0]
            self.ready = True
            self._sent, self._images_sent = None, {}
            self._audio_next = None
            self._message(p.SETTINGS, struct.pack("<bB", self._bias, self._tilt))
            self._sync_images()
            self._sync()
            if self.mic_wanted:
                self._message(p.MIC, b"\1")
        elif kind == p.ERROR and self.ready:
            self.ready = False              # packets already on their way will also be refused
            self._hello()
        elif kind == p.EVENT and len(b) == 1 and b[0] in p.EVENTS:
            name = p.EVENTS[b[0]]
            if name in ("put_on", "resumed") and self.mic_wanted:
                self._message(p.MIC, b"\1")
            self.on_event(name)
        elif kind == p.STATUS and len(b) == 8:
            pct, charging, skin, why, scene, mic = struct.unpack("<BBhBHB", b)
            self.battery, self.charging, self.skin_c = pct, bool(charging), skin / 10
            self.display = p.DISPLAY[why] if why < len(p.DISPLAY) else "unknown"
            self.shown_scene, self.mic_on = scene, bool(mic)
        elif kind == p.AUDIO:
            audio = p.decode_audio(b)
            if audio:
                number, samples = audio
                if self._audio_next is not None:
                    self.lost_audio += (number - self._audio_next) & 255
                self._audio_next = (number + 1) & 255
                self.on_audio(samples)

    # --- inside ---

    def _message(self, kind, body=b""):
        for packet in self._sender.packets(kind, body):
            self._send(packet)
        self._sent_at = self._now()

    def _hello(self):
        wall = self._wall()
        zone = self._zone if self._zone is not None else round(time.localtime(wall).tm_gmtoff / 60)
        self._hello_at = self._now()
        self._message(p.HELLO, struct.pack("<BIhB", p.VERSION, int(wall), zone, self._24h))

    def _sync_images(self):
        for slot, (width, rows) in self._images.items():
            if self._images_sent.get(slot) == (width, rows):
                continue
            step = (p.PACKET_MAX * 3 - 6) // (width // 2)
            for at in range(0, len(rows), step):
                self._message(p.IMAGE, bytes([slot, width, len(rows), at]) + b"".join(rows[at:at + step]))
            self._images_sent[slot] = (width, rows)

    def _sync(self):
        """Send only what changed. After WELCOME `_sent` is None: send everything."""
        sent = self._sent or {}
        if self._sent is None:
            self._message(p.REMOVE, b"\xff")
        for slot in sent.keys() - self._scene.keys():
            self._message(p.REMOVE, bytes([slot]))
        for slot, e in self._scene.items():
            if sent.get(slot) != e:
                self._message(p.PUT, e.body(slot))
        valid = self._valid_s
        if self._deadline is not None:      # after a reconnection, only the time that is left
            valid = max(1, round(self._deadline - self._now()))
        self._message(p.COMMIT, struct.pack("<HHB", self._scene_no, valid, self._wake_s))
        self._sent = dict(self._scene)
