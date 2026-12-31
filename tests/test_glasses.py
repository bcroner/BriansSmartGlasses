# SPDX-License-Identifier: AGPL-3.0-or-later
"""The real firmware core and the real phone library, talking to each other."""
import math
import pathlib
import random
import struct
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "phone"))
from smartglasses import Box, Clock, Glasses, Picture, Text, protocol as p  # noqa: E402
from smartglasses.apps import ARROWS, Captions, Directions, Notifications, Prompter, arrow  # noqa: E402
from smartglasses.device import Device  # noqa: E402

NOON = 1798718400 + 43200       # 2027-01-01 00:00 UTC plus 12 h, near enough: only the time of day matters


class Pair:
    def __init__(self, start_ms=0, loss=0.0, seed=1):
        self.d = Device(boot_id=99, now_ms=start_ms)
        self.rng, self.loss, self.sent = random.Random(seed), loss, []
        self.g = Glasses(self._down, clock=lambda: (self.d.ms - start_ms) / 1000,
                         wall=lambda: NOON - NOON % 86400 + 43200 + (self.d.ms - start_ms) / 1000, zone_minutes=0, clock_24h=True)
        self.d.send_to_phone = self._up
        self.events, self.sound = [], []
        self.g.on_event, self.g.on_audio = self.events.append, self.sound.extend
        self.connect()

    def _down(self, packet):
        self.sent.append(packet)
        if self.rng.random() >= self.loss:
            self.d.receive(packet)

    def _up(self, packet):
        if self.rng.random() >= self.loss:
            self.g.receive(packet)

    def connect(self):
        self.d.link(True)
        self.g.link(True)
        self.run(0.2)

    def run(self, seconds):
        self.d.run(seconds, self.g.tick)

    def lit(self, x=0, y=0, w=640, h=480):
        px = self.d.pixels()
        return sum(1 for r in range(y, y + h) for v in px[r * 640 + x:r * 640 + x + w] if v)


class Link(unittest.TestCase):
    def test_connects_and_reports(self):
        q = Pair()
        q.run(1.2)
        self.assertTrue(q.g.ready)
        self.assertEqual(q.g.boot_id, 99)
        q.d.touch("tap")
        q.run(0.2)
        self.assertEqual(q.g.display, "showing")
        self.assertEqual(q.g.battery, 70)

    def test_only_changes_are_sent(self):
        q = Pair()
        scene = [Text(0, 0, 600, 40, "one"), Text(0, 40, 600, 40, "two")]
        q.g.show(scene)
        q.sent.clear()
        q.g.show([scene[0], Text(0, 40, 600, 40, "three")])
        self.assertEqual([s[2] for s in q.sent], [p.PUT, p.COMMIT])

    def test_long_messages_are_split_and_joined(self):
        q = Pair()
        q.g.image(2, 96, [[15] * 96] * 96)
        q.g.show([Picture(0, 0, 96, 96, image=2)], wake_s=255)
        q.run(0.2)
        self.assertEqual(q.lit(), 96 * 96)

    def test_survives_loss(self):
        for seed in range(12):
            q = Pair(loss=0.08, seed=seed)
            for i in range(40):
                q.g.show([Box(0, 0, 10 + i, 10), Text(0, 40, 640, 200, f"line {i} " * 20)], wake_s=255)
                q.run(0.3)
            q.loss = 0
            q.run(30)
            q.g.show([Box(0, 0, 77, 10)], wake_s=255)
            q.run(3)
            self.assertTrue(q.g.ready)
            self.assertEqual(q.lit(), 770, f"seed {seed}")

    def test_half_a_scene_is_never_shown(self):
        q = Pair()
        q.g.show([Box(0, 0, 10, 10)], wake_s=255)
        q.run(0.1)
        keep, q.g._send = q.g._send, lambda packet: None        # one PUT is lost on the way
        q.g._message(p.PUT, Box(100, 0, 10, 10).body(1))
        q.g._send = lambda packet: q.d.receive(packet)
        q.g._message(p.PUT, Box(200, 0, 10, 10).body(2))
        q.g._message(p.COMMIT, struct.pack("<HHB", 9, 0, 255))
        q.d.step()
        self.assertEqual(q.lit(150, 0, 200, 50), 0)
        q.g._send = keep
        q.run(2)
        self.assertEqual(q.lit(), 100)                          # and the phone put its own scene back

    def test_bad_packets_are_refused(self):
        good = Text(0, 0, 10, 10, "x").body(0)
        bad = [good[:10], good[:1] + b"\x09" + good[2:], b"\x10" + good[1:], good[:3] + b"\x10" + good[4:],
               good[:4] + b"\xff\xff" + good[6:], good[:8] + b"\xff\xff" + good[10:], good + b"y" * 200]
        for body in bad:
            q = Pair()
            answers = []
            q.d.send_to_phone = answers.append
            for packet in p.Sender.packets(q.g._sender, p.PUT, body):
                q.d.receive(packet)
            q.d.step()
            self.assertIn((p.ERROR, b"\2"), [p.read(a) for a in answers], body)

    def test_says_nothing_before_hello(self):
        d = Device()
        d.link(True)
        for packet in p.Sender().packets(p.PUT, Box(0, 0, 50, 50).body(0)) + p.Sender().packets(p.COMMIT, bytes([1, 0, 0, 0, 255])):
            d.receive(packet)
        d.step()
        self.assertEqual(d.display, "idle")

    def test_clock_wrap(self):
        q = Pair(start_ms=2 ** 32 - 3000)
        q.g.show([Box(0, 0, 10, 10)], wake_s=20)
        q.run(10)
        self.assertEqual(q.d.display, "showing")
        q.run(11)
        self.assertEqual(q.d.display, "idle")


class Wearer(unittest.TestCase):
    def test_dismiss_beats_the_phone(self):
        q = Pair()
        q.g.show([Box(0, 0, 10, 10)], wake_s=255)
        q.run(0.1)
        q.d.touch("long_press")
        q.run(0.1)
        self.assertEqual(q.d.display, "idle")
        for i in range(20):
            q.g.show([Box(0, 0, 10 + i, 10)], wake_s=255)
            q.run(0.1)
        q.d.pitch = 35
        q.run(2)
        self.assertEqual(q.d.display, "idle")
        self.assertIn("dismissed", q.events)
        q.d.touch("tap")
        q.run(0.1)
        self.assertEqual(q.d.display, "showing")

    def test_first_tap_only_wakes(self):
        q = Pair()
        q.d.touch("tap")
        q.run(0.1)
        self.assertNotIn("tap", q.events)
        q.d.touch("tap")
        q.run(0.1)
        self.assertIn("tap", q.events)

    def test_old_directions_disappear(self):
        q = Pair()
        Directions(q.g).update("left", 100, "Main St")
        q.run(14)
        self.assertEqual(q.d.display, "showing")
        q.run(3)
        self.assertEqual(q.d.display, "idle")

    def test_lost_phone_clears_the_scene(self):
        for cut_link in (True, False):          # out of range, or the phone's software hangs
            q = Pair()
            q.g.show([Box(0, 0, 640, 60)], wake_s=255)
            q.run(1)
            if cut_link:
                q.d.link(False)
                q.g.link(False)
            q.d.run(3.5)                        # pings are 2 s apart and the limit is 6 s
            self.assertGreater(q.lit(0, 0, 640, 60), 30000)
            q.d.run(3)
            self.assertEqual(q.lit(0, 0, 640, 60), 0)
            self.assertGreater(q.lit(), 100)    # says the phone is lost
            q.d.run(5)
            self.assertEqual(q.d.display, "idle")

    def test_reconnecting_does_not_make_old_news_new(self):
        q = Pair()
        q.g.show([Box(0, 0, 10, 10)], valid_s=10, wake_s=255)
        q.run(8)
        q.d.link(False)
        q.g.link(False)
        q.run(0.4)
        q.connect()
        q.run(0.3)
        self.assertEqual(q.lit(), 100)
        q.run(3)
        self.assertEqual(q.d.display, "idle")

    def test_look_up(self):
        q = Pair()
        q.run(1)
        q.d.pitch = 30
        q.run(1.2)
        self.assertEqual(q.d.display, "showing")
        q.d.pitch = 0
        q.run(2)
        self.assertEqual(q.d.display, "idle")
        q.d.pitch = 12
        q.run(3)
        self.assertEqual(q.d.display, "idle")

    def test_lying_back_does_not_drain_the_battery(self):
        q = Pair()
        q.d.pitch = 60
        q.run(12)
        self.assertEqual(q.d.display, "idle")
        q.run(60)
        self.assertEqual(q.d.display, "idle")

    def test_walking_does_not_wake_it(self):
        q, rng = Pair(), random.Random(3)
        for i in range(25 * 120):
            q.d.pitch = 6 * math.sin(i / 25 * 2 * math.pi * 1.9) + rng.gauss(0, 3)
            q.d.step()
        self.assertNotIn("head_up", q.events)

    def test_off_when_taken_off_or_folded(self):
        for part, value, why in (("worn", False, "not worn"), ("folded", True, "folded")):
            q = Pair()
            q.g.show([Box(0, 0, 10, 10)], wake_s=255)
            q.run(0.1)
            setattr(q.d, part, value)
            q.run(0.1)
            self.assertEqual(q.d.display, why)


class Limits(unittest.TestCase):
    def on(self, **sensors):
        q = Pair()
        for k, v in sensors.items():
            setattr(q.d, k, v)
        q.g.show([Text(20, 340, 600, 117, "The quick brown fox jumps over the lazy dog " * 3)], wake_s=255)
        q.run(3)
        return q

    def test_brightness_follows_the_light(self):
        got = [self.on(lux=lux).d.out.nits for lux in (0, 500, 10000, 100000)]
        self.assertEqual(got, sorted(got))
        self.assertLess(got[0], 10)
        self.assertGreater(got[3], 1000)
        self.assertLessEqual(got[3], 1500)

    def test_a_white_screen_is_held_to_the_power_limit(self):
        q = self.on(lux=100000)
        q.g.show([Box(0, 0, 640, 480)], wake_s=255)
        q.run(3)
        self.assertLessEqual(q.d.out.projector_mw, 120)
        self.assertGreater(q.d.out.projector_mw, 110)

    def test_heat(self):
        q = self.on(lux=100000)
        q.d.skin_c = 39.5
        q.g.show([Box(0, 0, 640, 480)], wake_s=255)
        q.run(2)
        self.assertLessEqual(q.d.out.projector_mw, 70)
        q.d.skin_c = 41
        q.run(1.2)
        self.assertEqual(q.d.display, "too warm")
        q.d.skin_c = 39.5
        q.run(1.2)
        self.assertEqual(q.d.display, "too warm")
        q.d.skin_c = 38
        q.run(1.2)
        self.assertEqual(q.d.display, "showing")

    def test_silent_or_broken_temperature_sensor(self):
        q = self.on()
        q.d.sensors = False
        q.run(12)
        self.assertEqual(q.d.display, "sensor fault")
        q = self.on()
        q.d.skin_c = -100
        q.run(1.2)
        self.assertEqual(q.d.display, "sensor fault")

    def test_battery(self):
        q = self.on()
        q.d.cell_mv = 3700
        q.run(11)
        low = q.g.battery
        self.assertEqual(low, 12)
        q.d.cell_mv = 3800                      # recovers when the load drops
        q.run(12)
        self.assertEqual(q.g.battery, low)
        q.d.cell_mv = 3250
        q.run(1.2)
        self.assertEqual((q.d.display, q.d.out.shut_down), ("battery empty", 1))

    def test_charging_rules(self):
        q = self.on()
        self.assertFalse(q.d.out.charge_ok)     # never on the face
        q.d.worn = False
        q.run(1.2)
        self.assertTrue(q.d.out.charge_ok)
        for cell in (-1, 46):
            q.d.cell_c = cell
            q.run(1.2)
            self.assertFalse(q.d.out.charge_ok)


class Microphone(unittest.TestCase):
    def test_sound_arrives(self):
        q = Pair()
        q.g.mic(True)
        q.run(0.1)
        tone = [round(8000 * math.sin(2 * math.pi * 440 * i / 16000)) for i in range(16000)]
        for i in range(0, len(tone), 640):
            q.d.hear(tone[i:i + 640])
            q.d.step()
        got = q.sound[8000:15000]
        noise = sum((a - b) ** 2 for a, b in zip(got, tone[8000:15000]))
        signal = sum(b * b for b in tone[8000:15000])
        self.assertGreater(10 * math.log10(signal / noise), 25)
        self.assertEqual(q.g.lost_audio, 0)

    def test_wearer_always_sees_it(self):
        q = Pair()
        q.g.show([Box(0, 0, 640, 480, level=0)], wake_s=255)
        q.run(0.1)
        self.assertEqual(q.lit(), 0)
        q.g.mic(True)
        q.g.show([Box(0, 0, 640, 480, level=0)], wake_s=255)
        q.run(0.1)
        self.assertTrue(q.d.out.mic_on)
        self.assertGreater(q.lit(544, 0, 96, 34), 150)

    def test_dismissing_stops_it(self):
        q = Pair()
        Captions(q.g).start()
        q.run(0.1)
        self.assertTrue(q.d.out.mic_on)
        q.d.touch("long_press")
        q.g.mic(True)                           # the phone asks again, and is refused
        q.run(0.5)
        self.assertFalse(q.d.out.mic_on)
        q.d.touch("tap")
        q.run(0.1)
        self.assertTrue(q.d.out.mic_on)
        self.assertEqual(q.d.display, "showing")

    def test_off_when_not_worn_or_phone_lost(self):
        q = Pair()
        q.g.mic(True)
        q.run(0.1)
        q.d.worn = False
        q.run(0.1)
        self.assertFalse(q.d.out.mic_on)
        q.d.worn = True
        q.run(0.2)
        self.assertTrue(q.d.out.mic_on)         # still wanted, so it resumes, and shows it
        q.d.run(7)                              # phone hangs
        self.assertFalse(q.d.out.mic_on)


class Drawing(unittest.TestCase):
    def test_text_stays_in_its_box(self):
        rng = random.Random(5)
        for _ in range(60):
            x, y = rng.randrange(600), rng.randrange(440)
            w, h = rng.randrange(1, 641 - x), rng.randrange(1, 481 - y)
            q = Pair()
            text = "".join(rng.choice("abc déf\nWMjgy €—…☃漢 ") for _ in range(60))
            q.g.show([Text(x, y, w, h, text, size=rng.randrange(2), align=rng.randrange(3), valign=rng.randrange(3))], wake_s=255)
            q.d.step()
            self.assertEqual(q.lit(), q.lit(x, y, w, h))

    def test_newest_captions_win(self):
        q = Pair()
        c = Captions(q.g)
        c.start()
        for i in range(30):
            c.heard("filler words that go on for a while")
        c.heard("iiiiiiii")
        q.d.step()
        a = q.d.pixels()
        c.heard("filler", final=False)
        c.partial = ""
        c._draw()
        q.d.step()
        self.assertEqual(a, q.d.pixels())
        self.assertLess(q.lit(0, 420, 640, 37), q.lit(0, 380, 640, 37) / 2)      # thin letters on the last line

    def test_cut_between_characters(self):
        self.assertEqual(p.utf8("é" * 150).decode(), "é" * 100)
        self.assertEqual(p.utf8("a" + "é" * 150, tail=True).decode(), "é" * 100)

    def test_clock_advances_alone(self):
        q = Pair()
        q.g.show([Clock(0, 0, 200, 40)], wake_s=255)
        q.d.step()
        a = q.d.pixels()
        q.run(61)
        self.assertNotEqual(a, q.d.pixels())

    def test_arrows_point_the_right_way(self):
        for name, degrees in ARROWS.items():
            rows = arrow(degrees)
            n = len(rows)
            # The widest part of the arrow, across its direction, is the head.
            a = math.radians(degrees)
            wide = {}
            for y in range(n):
                for x in range(n):
                    if rows[y][x] > 7:
                        u, v = x - n / 2 + .5, n / 2 - y - .5
                        k = round((u * math.sin(a) + v * math.cos(a)) / 4)
                        wide[k] = max(wide.get(k, 0), abs(u * math.cos(a) - v * math.sin(a)))
            self.assertGreater(max(wide, key=wide.get), 0, name)

    def test_apps_draw(self):
        q = Pair()
        Notifications(q.g).show("Messages", "Emma", "Dinner at 7?")
        q.run(0.1)
        self.assertGreater(q.lit(36, 334, 200, 30), 100)
        q.run(9)
        self.assertEqual(q.d.display, "idle")
        t = Prompter(q.g, "word " * 60)
        t.start()
        t.event("tap")
        self.assertEqual(t.at, 1)
        self.assertEqual(" ".join(t.pages).split(), ["word"] * 60)


if __name__ == "__main__":
    unittest.main()
