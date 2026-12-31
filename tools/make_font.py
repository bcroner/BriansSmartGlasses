#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rasterize Inter into firmware/src/sg_font.c. Only needed to change sizes or characters.

usage: make_font.py Inter-Regular.otf Inter-SemiBold.otf      (needs Pillow)
"""
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

regular, bold = sys.argv[1:]
CHARS = [*range(0x20, 0x7F), *range(0xA0, 0x100), 0x2013, 0x2014, 0x2018, 0x2019,
         0x201C, 0x201D, 0x2022, 0x2026, 0x20AC, 0x2190, 0x2192]
CLOCK = [ord(c) for c in " 0123456789:"]
FACES = [(regular, 24, CHARS), (bold, 32, CHARS), (bold, 88, CLOCK)]

out = ["/* SPDX-License-Identifier: OFL-1.1 */",
       "/* Made by tools/make_font.py from the Inter typeface. Do not edit.",
       " * Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter) */",
       '#include "sg_font.h"', ""]
faces = []
for n, (path, size, chars) in enumerate(FACES):
    font = ImageFont.truetype(path, size)
    ascent, descent = font.getmetrics()
    glyphs, data = [], []
    for c in chars:
        x0, y0, x1, y1 = font.getbbox(chr(c))
        w, h = max(0, x1 - x0), max(0, y1 - y0)
        at = len(data)
        if w and h:
            im = Image.new("L", (w, h))
            ImageDraw.Draw(im).text((-x0, -y0), chr(c), font=font, fill=255)
            px = [(v + 8) // 17 for v in im.tobytes()]
            for y in range(h):
                row = px[y * w:(y + 1) * w] + [0] * (w & 1)
                data += [row[i] << 4 | row[i + 1] for i in range(0, len(row), 2)]
        glyphs.append(f"{{{c},{at},{round(font.getlength(chr(c)) * 16)},{w},{h},{x0},{y0}}}")
    out.append(f"static const uint8_t data{n}[] = {{")
    out += [",".join(map(str, data[i:i + 32])) + "," for i in range(0, len(data), 32)]
    out += ["};", f"static const sg_glyph_t glyphs{n}[] = {{"]
    out += [",".join(glyphs[i:i + 6]) + "," for i in range(0, len(glyphs), 6)]
    out.append("};")
    faces.append(f"    {{glyphs{n}, data{n}, {len(glyphs)}, {ascent + descent}}},")
out += ["const sg_face_t sg_faces[SG_FACES] = {", *faces, "};", ""]
dest = pathlib.Path(__file__).parent.parent / "firmware/src/sg_font.c"
dest.write_text("\n".join(out))
print(dest, dest.stat().st_size, "bytes")
