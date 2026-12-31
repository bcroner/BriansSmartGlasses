#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The printable frame, drawn from hardware/glasses.json.

pip install cadquery && python3 hardware/frame/frame.py

x: across the face, y: up, z: forward. The rear of the front piece is z = 0.
Lenses load from the front, onto a lip, and the face plate closes them in.
"""
import json
import math
import pathlib
import sys

import cadquery as cq

HERE = pathlib.Path(__file__).resolve().parent
H = json.loads((HERE.parent / "glasses.json").read_text())
F, S = H["frame_mm"], H["optics_stack_mm"]
c = F["clearance"]
lw, lh = F["lens"]
lens_x = (F["bridge"] + lw) / 2
tab_w, tab_h = F["tab"]
tab_y = F["tab_center_y"]
stack = sum(v for k, v in S.items() if k[0] != "_")
plate = F["face_plate"]
body = F["lip_depth"] + stack + 0.1        # the front piece, without its face plate
edge = lens_x + lw / 2                     # outer edge of the lens
block_x = (edge - 2.0, edge + tab_w + 2.4)
back = F["block_back"]
hr, gap = F["hinge_radius"], F["hinge_gap"]
bat, board, proj = H["battery"]["size_mm"], F["board_mm"], H["projector"]["size_allowance_mm"]
cav_x = bat[2] + H["battery"]["swell_gap_mm"] + 0.1
temple_t = F["wall"] + cav_x + F["lid"]
temple_x = block_x[1] - temple_t           # inner face
pin_x, pin_z = temple_x - hr - gap, -back - hr - gap
block_y = (tab_y - F["block_height"] / 2, tab_y + F["block_height"] / 2)
th, straight = F["temple_height"], F["temple_straight"]
cav_len, cav_h = straight - 10, th - 2 * F["wall"]
cav_z0 = -back - 6
splay = F["splay_deg"]


def box(x, y, z):
    return (cq.Workplane("XY").box(x[1] - x[0], y[1] - y[0], z[1] - z[0], centered=False)
            .translate((x[0], y[0], z[0])))


def lens(grow, z0, z1, tab=False, tab_grow=None):
    """Right-hand lens outline, grown all round, from z0 to z1."""
    r = F["lens_corner"] + grow
    s = (cq.Workplane("XY").workplane(offset=z0).center(lens_x, 0)
         .rect(lw + 2 * grow, lh + 2 * grow).extrude(z1 - z0).edges("|Z").fillet(r))
    if tab:
        t = grow if tab_grow is None else tab_grow
        s = s.union(box((edge - 8, edge + tab_w + t), (tab_y - tab_h / 2 - t, tab_y + tab_h / 2 + t), (z0, z1)))
    return s


def both(s):
    return s.union(s.mirror("YZ"))


def outline(z0, z1):
    """The front seen face on: rims, bridge and end blocks."""
    s = lens(F["rim"], z0, z1).union(box((-1, F["bridge"] / 2 + 1), (3, 10), (z0, z1)))
    s = s.union(box((edge - 6, block_x[1]), block_y, (z0, z1)))
    return both(s)


def front():
    s = outline(0, body)
    half = lens(-F["lip"], -1, body + 1)                                                # what you look through
    half = half.union(lens(c, F["lip_depth"], F["lip_depth"] + S["inner_lens"] + S["rear_gap"] + .01))
    half = half.union(lens(c, F["lip_depth"] + S["inner_lens"] + S["rear_gap"], body + 1, tab=True))
    solid = box(block_x, block_y, (-back, 0.01)).edges("|Z and >X").fillet(2)
    s = s.union(both(solid)).cut(both(half))
    # Projector: drops in from the front, and shines forward into the waveguide's tab.
    wg_back = F["lip_depth"] + S["inner_lens"] + S["rear_gap"]
    px = edge + tab_w / 2 + 0.6
    pocket = box((px - proj[0] / 2 - c, px + proj[0] / 2 + c), (tab_y - proj[1] / 2 - c, tab_y + proj[1] / 2 + c),
                 (wg_back - proj[2] - c, wg_back + 1))
    cable = box((temple_x + 1.6, temple_x + 5.0), (tab_y - 2, tab_y + 2), (-back - 1, wg_back - proj[2] + 1))
    s = s.cut(both(pocket.union(cable)))
    # Cable between the two sides: a channel over the lenses, closed by the face plate.
    y = lh / 2 + F["rim"] / 2
    depth = (body - 1.0, body + 1)
    channel = both(box((lens_x - 1, edge - 1), (y - .6, y + .6), depth))
    ring = both(lens(F["rim"] / 2 + .6, *depth).cut(lens(F["rim"] / 2 - .6, depth[0] - 1, depth[1] + 1))
                .intersect(box((8, edge + 9), (tab_y - 1, 60), (0, 20))))
    s = s.cut(channel.union(ring)).cut(box((-13, 13), (tab_y - 1, tab_y + .2), depth))
    s = s.cut(both(box((edge - 1, px), (tab_y - 1, tab_y + 1), depth)))
    # Hinge: two knuckles on each end block, one on the temple between them.
    lug = cq.Workplane("XZ").center(pin_x, pin_z).circle(hr).extrude(-F["block_height"]).translate((0, block_y[0], 0))
    lug = lug.union(box((pin_x - hr, pin_x + hr), block_y, (pin_z, -back + 2)))
    lug = lug.cut(box((0, 200), (tab_y - 3 - gap, tab_y + 3 + gap), (pin_z - 20, -back)))
    s = s.union(both(lug)).cut(both(pin(0.05)))
    # Nose: two pads that slope down, out and back.
    pad = (cq.Workplane("XY").box(3.2, 13, 7).edges("|X").fillet(3).rotate((0, 0, 0), (0, 0, 1), 18)
           .rotate((0, 0, 0), (0, 1, 0), -24).translate((F["bridge"] / 2 - 1.2, -7.5, -1.6)))
    pad = pad.cut(lens(-F["lip"], -20, 20)).cut(lens(c, F["lip_depth"], 20))
    return s.union(both(pad))


def pin(extra=0.0):
    r = F["hinge_pin"] / 2 + extra
    return (cq.Workplane("XZ").center(pin_x, pin_z).circle(r).extrude(-(F["block_height"] + 2))
            .translate((0, block_y[0] - 1, 0)))


def face_plate():
    s = outline(body, body + plate)
    return s.cut(both(lens(-F["lip"], body - 1, body + plate + 1)))


def temple():
    """The +x temple, drawn straight. opened() splays it."""
    y0, y1 = tab_y - th / 2, tab_y + th / 2
    z0 = -back + 2                      # overlong: opened() trims it against the end block
    z1 = -back - gap - straight
    z2 = z1 - F["temple_tail"]
    drop = F["temple_tail_drop"]
    side = [(z0, y0), (z0, y1), (z1, y1), (z1 - 12, y1 - 3), (z2, y1 - drop), (z2 + 3, y1 - drop - 7), (z1 + 4, y0)]
    # The YZ plane's first axis is y, its second z.
    s = cq.Workplane("YZ").polyline([(y, z) for z, y in side]).close().extrude(temple_t).translate((temple_x, 0, 0))
    s = s.edges("|X").fillet(1.2)
    # The tail thins from the outside, to save weight and to bend a little.
    t = F["tail_thickness"]
    wedge = (cq.Workplane("XZ").polyline([(temple_x + temple_t + 1, z1 + 1), (temple_x + temple_t, z1 + 1), (temple_x + t, z1 - 16),
                                          (temple_x + t, z2 - 1), (temple_x + temple_t + 1, z2 - 1)]).close()
             .extrude(100, both=True))
    s = s.cut(wedge)
    cavity = box((temple_x + F["wall"], temple_x + temple_t + 1), (tab_y - cav_h / 2, tab_y + cav_h / 2), (cav_z0 - cav_len, cav_z0))
    seat = box((temple_x + F["wall"] + cav_x, temple_x + temple_t + 1),
               (tab_y - cav_h / 2 - .55, tab_y + cav_h / 2 + .55), (cav_z0 - cav_len - .8, cav_z0 + .8))
    cable = box((temple_x + 1.6, temple_x + 5.0), (tab_y - 2, tab_y + 2), (cav_z0 - 1, z0 + 1))
    s = s.cut(cavity).cut(seat).cut(cable)
    knuckle = cq.Workplane("XZ").center(pin_x, pin_z).circle(hr).extrude(-6).translate((0, tab_y - 3, 0))
    knuckle = knuckle.union(box((pin_x, temple_x + .5), (tab_y - 3, tab_y + 3), (pin_z - hr, pin_z + hr)))
    return s.union(knuckle).cut(pin(0.1))


def lid():
    g = 0.1
    s = box((temple_x + F["wall"] + cav_x, temple_x + temple_t), (tab_y - cav_h / 2 - .55 + g, tab_y + cav_h / 2 + .55 - g),
            (cav_z0 - cav_len - .8 + g, cav_z0 + .8 - g))
    # Outward light and microphone, near the front.
    for z, r in ((cav_z0 - 4, 0.75), (cav_z0 - 8, 0.4)):
        s = s.cut(cq.Workplane("YZ").center(tab_y + 3, z).circle(r).extrude(200))
    return s


def contents():
    """What goes inside, to check that it fits."""
    x = temple_x + F["wall"]
    z = cav_z0 - 1
    out = {"board": box((x + .05, x + .05 + board[2]), (tab_y - board[1] / 2, tab_y + board[1] / 2), (z - board[0], z))}
    z -= board[0] + 4
    out["battery"] = box((x + .05, x + .05 + bat[2]), (tab_y - bat[1] / 2, tab_y + bat[1] / 2), (z - bat[0], z))
    out = {k: fold(v, -splay) for k, v in out.items()}
    z = F["lip_depth"]
    out["inner lens"] = lens(0, z, z + S["inner_lens"])
    z += S["inner_lens"] + S["rear_gap"]
    px = edge + tab_w / 2 + 0.6
    out["projector"] = box((px - proj[0] / 2, px + proj[0] / 2), (tab_y - proj[1] / 2, tab_y + proj[1] / 2), (z - proj[2], z))
    out["waveguide"] = lens(0, z, z + S["waveguide"], tab=True)
    z += S["waveguide"] + S["front_gap"]
    out["outer cover"] = lens(0, z, z + S["outer_cover"], tab=True)
    out["hinge pin"] = pin()
    return out


def opened(shape):
    """Splay outwards for the head, and trim where it stops against the end block."""
    return fold(shape, -splay).cut(box((0, 200), (-90, 90), (-back - gap, 50)))


def fold(shape, degrees):
    return shape.rotate((pin_x, 0, pin_z), (pin_x, 1, pin_z), degrees)


def overlap(a, b):
    return a.intersect(b).val().Volume() if a.intersect(b).vals() else 0.0


def main():
    parts = {"front": front(), "face_plate": face_plate(), "temple_right": opened(temple()), "lid_right": opened(lid())}
    parts["temple_left"] = parts["temple_right"].mirror("YZ")
    parts["lid_left"] = parts["lid_right"].mirror("YZ")
    bad = []
    for name, p in parts.items():
        n, ok = p.solids().size(), p.val().isValid()
        if n != 1 or not ok:
            bad.append(f"{name}: {n} solids, valid={ok}")
    printed = [parts[k] for k in ("front", "face_plate", "temple_right", "lid_right")]
    names = ("front", "face_plate", "temple_right", "lid_right")
    for i in range(4):
        for j in range(i):
            v = overlap(printed[i], printed[j])
            if v > .01:
                bad.append(f"{names[i]} and {names[j]} overlap by {v:.2f} mm3")
    inside = contents()
    for name, item in inside.items():
        for k, p in zip(names, printed):
            v = overlap(item, p)
            if v > .01:
                bad.append(f"{name} does not fit in {k}: {v:.2f} mm3")
    keys = list(inside)
    for i, a in enumerate(keys):
        for b in keys[:i]:
            if overlap(inside[a], inside[b]) > .01:
                bad.append(f"{a} and {b} overlap")
    moving = parts["temple_right"].union(parts["lid_right"])
    for degrees in range(0, 96, 5):
        v = overlap(fold(moving, degrees), parts["front"])
        if v > .01:
            bad.append(f"temple hits the front at {degrees} degrees: {v:.2f} mm3")
    for b in bad:
        print("FAIL", b)
    if bad:
        sys.exit(1)

    out = HERE / "stl"
    out.mkdir(exist_ok=True)
    for name, p in parts.items():
        if name.endswith("_right") or name.endswith("_left"):       # lay it straight for printing
            p = p.rotate((0, 0, 0), (0, 1, 0), splay if "right" in name else -splay)
        cq.exporters.export(p, str(out / f"{name}.stl"), tolerance=0.03, angularTolerance=0.15)
    whole = cq.Assembly()
    for name, p in parts.items():
        whole.add(p, name=name, color=cq.Color(.13, .14, .17))
    for name, p in inside.items():
        glass = name in ("waveguide", "outer cover", "inner lens")
        for side, q in (("right", p), ("left", p.mirror("YZ"))):
            whole.add(q, name=f"{name.replace(' ', '_')}_{side}", color=cq.Color(*((.6, .8, .75, .35) if glass else (.75, .6, .3, 1))))
    whole.export(str(HERE / "glasses.step"))
    bb = parts["front"].val().BoundingBox()
    volume = sum(p.val().Volume() for p in parts.values()) / 1000
    info = {"_about": "Written by frame.py and read by tools/budget.py.",
            "volume_cc": round(volume, 2),
            "part_cc": {k: round(p.val().Volume() / 1000, 2) for k, p in parts.items()},
            "lens_area_mm2": round(lens(0, 0, 1).val().Volume(), 1),
            "tabbed_area_mm2": round(lens(0, 0, 1, tab=True).val().Volume(), 1),
            "temple_cavity_mm": [round(cav_len, 2), round(cav_h, 2), round(cav_x, 2)],
            "front_width_mm": round(bb.xlen, 1), "between_temples_mm": round(2 * temple_x, 1),
            "at_the_ears_mm": round(2 * (temple_x + F["ear_behind_hinge"] * math.sin(math.radians(splay))), 1),
            "front_thickness_mm": round(body + plate, 2), "temple_length_mm": round(straight + F["temple_tail"], 1)}
    (HERE / "frame.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
