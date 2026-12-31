# SPDX-License-Identifier: AGPL-3.0-or-later
"""Apps that run on the phone and draw on the glasses.

They keep to the lower third and the edges, so the middle of the view stays clear, and use few
lit pixels, because lit pixels are what drains the battery.
"""
import math

from . import protocol as p
from .protocol import Bar, Clock, Outline, Picture, Text


class Captions:
    """Live captions. Feed it text from a speech recognizer; none is included."""

    def __init__(self, glasses):
        self.g, self.lines, self.partial = glasses, [], ""

    def start(self):
        self.g.mic(True)
        self._draw()

    def stop(self):
        self.g.mic(False)
        self.g.clear()

    def heard(self, text, final=True, speaker=""):
        line = f"{speaker}: {text}" if speaker else text
        if final:
            self.lines, self.partial = (self.lines + [line])[-6:], ""
        else:
            self.partial = line
        self._draw()

    def _draw(self):
        text = "\n".join(self.lines + ([self.partial] if self.partial else []))
        self.g.show([Text(20, 340, 600, 3 * p.LINE[p.BODY], text or "Listening", valign=p.BOTTOM)], wake_s=255)


ARROWS = {"straight": 0, "slight right": 45, "right": 90, "sharp right": 135, "back": 180,
          "sharp left": -135, "left": -90, "slight left": -45}


def arrow(degrees, side=72):
    """A direction arrow with smooth edges. 0 is straight on, 90 is right."""
    a, rows, n = math.radians(degrees), [], 3
    for y in range(side):
        row = []
        for x in range(side):
            hits = 0
            for k in range(n * n):
                u = ((x + (k % n + .5) / n) / side - .5) * 2
                v = (.5 - (y + (k // n + .5) / n) / side) * 2
                across = u * math.cos(a) - v * math.sin(a)
                along = u * math.sin(a) + v * math.cos(a)
                head = 0.05 < along < 0.9 and abs(across) < (0.9 - along) * 0.72
                hits += head or (-0.85 < along <= 0.06 and abs(across) < 0.17)
            row.append(round(15 * hits / (n * n)))
        rows.append(row)
    return rows


class Directions:
    """Turn-by-turn. Positions and routes come from the phone's own maps."""

    VALID_S = 15        # a turn older than this may already be behind you

    def __init__(self, glasses, imperial=True):
        self.g, self.imperial, self._turn = glasses, imperial, None

    def distance(self, metres):
        if not self.imperial:
            return f"{metres / 1000:.1f} km" if metres >= 950 else f"{max(0, round(metres / 10) * 10)} m"
        feet = metres * 3.28084
        return f"{metres / 1609.344:.1f} mi" if feet >= 1000 else f"{max(0, round(feet / 50) * 50)} ft"

    def update(self, turn, metres, street, progress=0.0):
        if turn not in ARROWS:
            raise ValueError(f"turn is one of {', '.join(ARROWS)}")
        if turn != self._turn:
            self.g.image(0, 72, arrow(ARROWS[turn]))
            self._turn = turn
        self.g.show([Picture(24, 372, 72, 72, image=0),
                     Text(116, 368, 400, 40, self.distance(metres)),
                     Text(116, 408, 500, 58, street, size=p.SMALL, level=12),
                     Bar(24, 464, 592, 6, fraction=progress, level=6)], valid_s=self.VALID_S, wake_s=255)


class Notifications:
    def __init__(self, glasses):
        self.g = glasses

    def show(self, app, title, body, seconds=8):
        self.g.show([Outline(20, 326, 600, 146, level=6),
                     Text(36, 334, 440, 30, app, size=p.SMALL, level=9),
                     Clock(484, 334, 120, 30, align=p.RIGHT, level=9),
                     Text(36, 364, 568, 39, title),
                     Text(36, 404, 568, 60, body, size=p.SMALL, level=12)], valid_s=seconds, wake_s=seconds)


class Prompter:
    """A script, one screen at a time. Swipe or tap to move."""

    LINES, CHARS = 3, 36

    def __init__(self, glasses, script):
        self.g, self.at, self.pages = glasses, 0, []
        page, line = [], ""
        for paragraph in script.splitlines():
            for word in paragraph.split():
                if line and len(line) + 1 + len(word) > self.CHARS:
                    page.append(line)
                    line = ""
                line = f"{line} {word}".strip()
            if line:
                page.append(line)
                line = ""
        self.pages = ["\n".join(page[i:i + self.LINES]) for i in range(0, len(page), self.LINES)] or [""]

    def start(self):
        self.at = 0
        self._draw()

    def event(self, name):
        step = {"tap": 1, "swipe_forward": 1, "swipe_back": -1}.get(name, 0)
        if step:
            self.at = max(0, min(len(self.pages) - 1, self.at + step))
            self._draw()

    def _draw(self):
        self.g.show([Text(12, 340, 616, 117, self.pages[self.at]),
                     Bar(12, 466, 616, 6, fraction=(self.at + 1) / len(self.pages), level=6)], wake_s=255)
