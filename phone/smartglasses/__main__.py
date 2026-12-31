# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wear the glasses in a browser: python3 -m smartglasses"""
import argparse
import json
import pathlib
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .apps import Captions, Directions, Notifications, Prompter
from .client import Glasses
from .device import Device, png

PAGE = (pathlib.Path(__file__).parent / "simulator.html").read_bytes()
SCRIPT = """Good evening, and thank you for coming. Tonight I want to show you something I have worked on for a long time.
It weighs less than a deck of cards. You wear it on your face. And it leaves your hands free.
Let me show you how it works."""
ROUTE = [("straight", 400, "NW 23rd Ave"), ("straight", 200, "NW 23rd Ave"), ("right", 90, "Turn right on Lovejoy St"),
         ("right", 30, "Turn right on Lovejoy St"), ("straight", 600, "Lovejoy St"), ("slight left", 120, "Keep left for the bridge"),
         ("left", 40, "Turn left on Broadway")]


class World:
    """The glasses, the phone and the wearer. One lock, because the firmware is single-threaded."""

    def __init__(self):
        self.lock = threading.RLock()
        self.device = Device(boot_id=int(time.time()) & 0xFFFFFFFF)
        self.phone = Glasses(self._to_glasses)
        self.device.send_to_phone = self._to_phone
        self.phone.on_event = self._event
        self.phone_on, self.app, self.log, self.route_at, self.route_next = False, None, [], 0, 0.0
        self.captions, self.directions = Captions(self.phone), Directions(self.phone)
        self.notifications, self.prompter = Notifications(self.phone), Prompter(self.phone, SCRIPT)
        self.set_phone(True)

    def _to_glasses(self, packet):
        if self.phone_on:
            self.device.receive(packet)

    def _to_phone(self, packet):
        if self.phone_on:
            self.phone.receive(packet)

    def _event(self, name):
        self.log = (self.log + [name.replace("_", " ")])[-6:]
        if self.app == "prompter":
            self.prompter.event(name)

    def set_phone(self, on):
        if on != self.phone_on:
            self.phone_on = on
            self.device.link(on)
            self.phone.link(on)

    def do(self, m):
        d, kind, v = self.device, m.get("do"), m.get("value")
        if kind == "touch" and v in d.TOUCHES:
            d.touch(v)
        elif kind in ("lux", "pitch", "cell_mv", "skin_c"):
            setattr(d, kind, float(v))
        elif kind in ("worn", "folded"):
            setattr(d, kind, bool(v))
        elif kind == "phone":
            self.set_phone(bool(v))
        elif kind == "say" and self.app == "captions":
            self.captions.heard(str(v)[:400])
        elif kind == "app":
            if self.app == "captions":
                self.captions.stop()
            self.app = v
            if v == "captions":
                self.captions.lines = []
                self.captions.start()
            elif v == "directions":
                self.route_at, self.route_next = 0, 0.0
            elif v == "prompter":
                self.prompter.start()
            elif v == "message":
                self.notifications.show("Messages", "Emma", "Dinner at 7? I can bring the bread.")
            else:
                self.phone.clear()

    def step(self, ms):
        if self.app == "directions" and time.monotonic() >= self.route_next:
            turn, metres, street = ROUTE[self.route_at % len(ROUTE)]
            self.directions.update(turn, metres, street, (self.route_at % len(ROUTE) + 1) / len(ROUTE))
            self.route_at += 1
            self.route_next = time.monotonic() + 4
        self.phone.tick()
        self.device.step(ms)

    def state(self):
        o, g = self.device.out, self.phone
        return {"display": self.device.display, "nits": o.nits, "projector_mw": o.projector_mw, "mic": bool(o.mic_on),
                "battery": g.battery, "ready": g.ready and self.phone_on, "events": self.log, "app": self.app}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--port", type=int, default=8480)
    a.add_argument("--no-browser", action="store_true")
    a = a.parse_args()
    world = World()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, kind, code=200):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            """Only pages from this simulator, not another site open in the same browser."""
            hosts = {f"127.0.0.1:{a.port}", f"localhost:{a.port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or origin.removeprefix("http://") in hosts)

        def do_GET(self):
            if not self.allowed():
                return self.reply(b"", "text/plain", 403)
            path = self.path.split("?")[0]
            if path == "/":
                return self.reply(PAGE, "text/html; charset=utf-8")
            with world.lock:
                if path == "/state":
                    return self.reply(json.dumps(world.state()).encode(), "application/json")
                if path == "/view.png":
                    pixels = world.device.pixels()
                else:
                    return self.reply(b"", "text/plain", 404)
            self.reply(png(pixels), "image/png")

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if not self.allowed() or not 0 < size < 10000:
                return self.reply(b"", "text/plain", 403)
            try:
                with world.lock:
                    world.do(json.loads(self.rfile.read(size)))
            except (ValueError, TypeError, AttributeError):
                return self.reply(b"", "text/plain", 400)
            self.reply(b"{}", "application/json")

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Smart glasses simulator at {url}  (Ctrl-C stops it)")
    if not a.no_browser:
        webbrowser.open(url)
    last = time.monotonic()
    try:
        while True:
            time.sleep(0.04)
            now = time.monotonic()
            with world.lock:
                world.step(min(1000, max(1, round((now - last) * 1000))))
            last = now
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
