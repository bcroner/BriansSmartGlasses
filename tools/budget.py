#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Weight, battery, brightness, heat, radio and fit, from hardware/glasses.json.

python3 tools/budget.py            print it; exit 1 if something doesn't fit
python3 tools/budget.py --write    also update firmware/include/sg_board.h
python3 tools/budget.py --check    exit 1 if sg_board.h is out of date
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
H = json.loads((ROOT / "hardware/glasses.json").read_text())
HEADER = ROOT / "firmware/include/sg_board.h"
FRAME = ROOT / "hardware/frame/frame.json"
D, P, B, F = H["display"], H["projector"], H["battery"], H["frame_mm"]

# Projector power = idle + slope x lit fraction x drive, through the datasheet's one loud point.
FULL_MW = (P["loud_mw"] - P["idle_mw"]) / P["loud_apl"]
BEHIND = 1000 * D["scene_reflectance"] * D["lens_transmission"] / math.pi


def projector_mw(nits, lit):
    return min(P["idle_mw"] + FULL_MW * lit * nits / D["nits_full_drive"], P["max_mw"])


def nits_for(lux):
    return min(D["nits_min"] + lux / 1000 * BEHIND * D["contrast_percent"] / 100, D["nits_max"])


def header():
    L = H["limits"]
    values = {
        "WIDTH": D["width_px"], "HEIGHT": D["height_px"],
        "NITS_FULL_DRIVE": D["nits_full_drive"], "NITS_MAX": D["nits_max"],
        "NITS_SAVER": D["nits_saver"], "NITS_MIN": D["nits_min"],
        "CONTRAST_PERCENT": D["contrast_percent"], "BEHIND_NITS_PER_KLUX": round(BEHIND),
        "PROJECTOR_IDLE_MW": P["idle_mw"], "PROJECTOR_FULL_MW": round(FULL_MW),
        "PROJECTOR_MAX_MW": P["max_mw"], "PROJECTOR_WARM_MW": P["warm_mw"],
        "SKIN_WARM_DC": L["skin_warm_dc"], "SKIN_RESUME_DC": L["skin_resume_dc"], "SKIN_OFF_DC": L["skin_off_dc"],
        "CHARGE_MIN_DC": L["charge_min_dc"], "CHARGE_MAX_DC": L["charge_max_dc"],
        "SAVER_PERCENT": L["saver_percent"], "EMPTY_PERCENT": L["empty_percent"],
    }
    return ("/* SPDX-License-Identifier: AGPL-3.0-or-later */\n"
            "/* Made from hardware/glasses.json by tools/budget.py --write. Do not edit. */\n"
            "#ifndef SG_BOARD_H\n#define SG_BOARD_H\n\n"
            + "".join(f"#define SG_{k:<21} {v}\n" for k, v in values.items()) + "\n#endif\n")


def main():
    if "--write" in sys.argv:
        HEADER.write_text(header())
    if "--check" in sys.argv and HEADER.read_text() != header():
        sys.exit("sg_board.h is out of date: run tools/budget.py --write")
    bad = []

    def check(ok, text):
        print(f"  {'ok  ' if ok else 'FAIL'} {text}")
        if not ok:
            bad.append(text)

    # Weight
    S, M = H["optics_stack_mm"], H["materials_g_cc"]
    frame = json.loads(FRAME.read_text())
    g = {"frame, printed": frame["volume_cc"] * M["frame_nylon_pa12"],
         "waveguides (2)": 2 * frame["tabbed_area_mm2"] * S["waveguide"] / 1000 * M["waveguide_glass"],
         "covers and inner lenses": 2 * (frame["tabbed_area_mm2"] * S["outer_cover"]
                                         + frame["lens_area_mm2"] * S["inner_lens"]) / 1000 * M["polycarbonate"],
         "batteries (2)": B["cells"] * B["weight_g_each"], "projectors (2)": 2 * P["weight_g"]}
    g.update({k.replace("_", " "): v for k, v in H["weights_g"].items() if k[0] != "_"})
    total = sum(g.values())
    print("Weight")
    for k, v in g.items():
        print(f"  {v:5.1f} g  {k}")
    check(total <= H["limits"]["weight_target_g"], f"{total:.1f} g without a prescription (target {H['limits']['weight_target_g']} g)")

    # Battery
    L, day, eff = H["loads_mw"], H["day"], H["converter_efficiency"]
    wh = B["cells"] * B["mah_each"] * B["nominal_v"] / 1000
    usable = wh * B["usable"] * 1000
    base = sum(L["always"].values())
    draw, listen = sum(L["showing"].values()), sum(L["listening"].values())
    show = {n: (base + draw + 2 * projector_mw(n, day["average_lit"])) / eff for n in (nits_for(500), D["nits_max"])}
    indoor, bright = show.values()
    mixed = bright * day["bright_fraction"] + indoor * (1 - day["bright_fraction"])
    need = base / eff * (day["worn_h"] - day["showing_h"]) + mixed * day["showing_h"] + listen / eff * day["listening_h"]
    print(f"\nBattery: {wh:.2f} Wh, {usable:.0f} mWh usable")
    print(f"  waiting            {base / eff:6.1f} mW   {usable / (base / eff) / 24:5.1f} days")
    print(f"  showing, indoors   {indoor:6.1f} mW   {usable / indoor:5.1f} h")
    print(f"  showing, brightest {bright:6.1f} mW   {usable / bright:5.1f} h")
    print(f"  live captions      {indoor + listen / eff:6.1f} mW   {usable / (indoor + listen / eff):5.1f} h")
    check(need <= usable, f"a {day['worn_h']} h day with {day['showing_h']:g} h showing and {day['listening_h']:g} h listening uses {100 * need / usable:.0f}%")

    # Can you read it?
    print("\nReading it (light added by the display, against what is behind it)")
    for name, lux in (("night street", 10), ("office", 500), ("overcast", 10000), ("open shade", 20000), ("full sun", 100000)):
        n, behind = nits_for(lux), lux / 1000 * BEHIND
        c = (n + behind) / behind
        print(f"  {name:12} {lux:6} lx  {n:5.0f} nits  contrast {c:5.2f}:1  {'readable' if c >= 1.5 else 'faint' if c >= 1.25 else 'washed out'}")
    diag = math.hypot(D["width_px"], D["height_px"])
    half = math.tan(math.radians(D["diagonal_deg"] / 2)) / (diag / 2)
    across = 2 * math.degrees(math.atan(half * D["width_px"] / 2))
    print(f"  picture {across:.1f} x {2 * math.degrees(math.atan(half * D['height_px'] / 2)):.1f} degrees, {D['width_px'] / across:.0f} pixels a degree")

    # Heat
    side = 2 * (F["temple_height"] + 7) * F["temple_straight"] / 1e6
    heat = (bright + listen / eff) / 1000
    print("\nHeat")
    check(heat / 2 / (side * 10) < 5, f"{heat * 1000:.0f} mW at most; temples about {heat / 2 / (side * 10):.1f} C over the air if spread evenly (hot spots not counted)")

    # Radio
    kbps = H["radio"]["kbps"] * H["radio"]["derate"]
    print(f"\nRadio, at half the best-case speed ({kbps:.0f} kbit/s)")
    for name, size in (("one caption line", 80), ("full screen of 16 texts", 16 * 217), ("96 x 96 picture", 4700), ("whole screen as pixels", 153600)):
        print(f"  {size * 8 / kbps:7.1f} ms  {name}")
    check(67.2 < kbps / 4, f"microphone sound needs 67 kbit/s, {100 * 67.2 / kbps:.0f}% of it")

    # Fit
    fit = H["fit"]
    play = D["eyebox_mm"][0] - fit["pupil_mm"]
    lo, hi = fit["eye_spacing_mm"] - play, fit["eye_spacing_mm"] + play
    cdf = lambda x: 0.5 * (1 + math.erf((x - fit["eye_spacing_mean"]) / fit["eye_spacing_sd"] / math.sqrt(2)))
    print("\nFit")
    check(cdf(hi) - cdf(lo) > 0.95, f"eye spacing {lo:.1f} to {hi:.1f} mm sees the whole picture, about {100 * (cdf(hi) - cdf(lo)):.0f}% of adults if centered")
    c, bz = frame["temple_cavity_mm"], B["size_mm"]
    check(bz[2] + B["swell_gap_mm"] <= c[2] and bz[1] <= c[1], f"battery with room to swell in the temple ({bz[2] + B['swell_gap_mm']:.1f} of {c[2]:.1f} mm)")
    check(bz[0] + F["board_mm"][0] + 6 <= c[0], f"battery and board end to end ({bz[0] + F['board_mm'][0] + 6:.0f} of {c[0]:.0f} mm)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
