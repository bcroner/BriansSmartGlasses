# Hardware specification, version 0.1

All numbers come from `hardware/glasses.json`, which also lists the sources. `python3 tools/budget.py` works out the current figures.

## Main parts

| Part | Choice | Why |
|---|---|---|
| Projectors | 2 × JBD Hummingbird Mini II class: green, 640 × 480, 30°, 0.3 g, 0.15 cc | Small enough for the corner of a frame |
| Lenses | Diffractive waveguide between a polycarbonate cover and an inner lens | The inner lens can carry a prescription |
| Processor and radio | Nordic nRF54LM20A class: 128 MHz Cortex-M33, 512 KB RAM, 2 MB flash, Bluetooth LE | The picture takes 154 KB of RAM, the firmware state 40 KB, its code 105 KB of flash |
| Battery | 2 × 100 mAh lithium polymer, one in each temple | Balances the weight |
| Motion sensor | 3-axis, with tap and swipe sensing on the temple | Looking up wakes the display |
| Other sensors | Ambient light, worn or not, skin-side temperature, battery temperature | |
| Microphones | 2, with an outward light wired to the same power switch | People nearby can see when it listens |
| Camera, speakers | None | |

The electronics sit in the right temple. A flat cable runs through both hinges and over the lenses to the left projector and battery.

### Why the phone does the work

The BriansBonerCores phone package is specified at about 6 W sustained. This battery holds 0.74 Wh, which would last about 7 minutes. So the glasses draw text and simple shapes from short commands, and everything else happens on the phone. This also suits the radio: a caption line takes 1 ms to send, a full screen of pixels 1.8 s.

## Weight

| Part | Grams |
|---|---|
| Printed frame | 24.2 |
| Waveguides | 8.2 |
| Covers and inner lenses | 7.9 |
| Batteries | 6.0 |
| Everything else | 7.6 |
| **Total** | **53.9** |

The Even Realities G2, a similar product you can buy, weighs 36 g with a magnesium and titanium frame. The printed nylon frame is nearly half our weight, so that is where to save next.

## Power

Projector power is modeled as 30 mW plus 2,080 mW × lit share of the picture × drive. The slope comes from a preliminary datasheet that gives 550 mW with a quarter of the picture lit. JBD's product page says 60 mW "typical" without saying what is on the screen. The two agree only if little is lit, so apps should light few pixels. The 30 mW is an assumption.

| State | Draw | On one charge |
|---|---|---|
| Worn, display off | 1.1 mW | 22 days |
| Showing, indoors | 80 mW | 7.8 h |
| Showing, brightest | 124 mW | 5.1 h |
| Live captions, indoors | 91 mW | 6.9 h |

The display-off figure adds up chip currents and leaves out battery self-discharge and leakage. Expect days, not weeks.

The firmware also estimates this for every picture and dims it to keep each projector under 120 mW, or 70 mW once the skin side reaches 39 °C.

## Brightness

The display adds light to the scene, so what matters is contrast with what is behind it. The model assumes a scene that reflects 30% and lenses that pass 85%.

| Light | Display | Contrast | |
|---|---|---|---|
| Office, 500 lx | 28 nits | 1.7 : 1 | Readable |
| Overcast, 10,000 lx | 491 nits | 1.6 : 1 | Readable |
| Open shade, 20,000 lx | 978 nits | 1.6 : 1 | Readable |
| Full sun, 100,000 lx | 1,500 nits | 1.2 : 1 | Washed out |

JBD claims 8,000 nits at the eye with its own waveguide. The limit here is 1,500, for heat and battery. Clip-on dark lenses are the cheap fix for sun.

## Heat

| Skin side | What happens |
|---|---|
| 39 °C | Projectors limited to 70 mW |
| 41 °C | Display and microphone off until it falls to 38.5 °C |
| Sensor silent for 10 s, or reading nonsense | Display off |

IEC 62368-1 allows 43 °C for contact beyond 8 hours. Comfort on the face calls for about 40 °C.

## Battery safety

Charging is allowed only off the face, from 0 to 45 °C. **These limits in software are not enough to protect a lithium battery.** Each cell needs its own protection circuit, and the charger chip must enforce temperature limits by itself. The temples leave 0.5 mm for the cells to swell.

## Frame

| | |
|---|---|
| Width, front | 135 mm |
| Between the temples, at the ears | 140 mm |
| Temple length | 138 mm |
| Lens opening | 47 × 34 mm, 18 mm bridge |
| Front thickness | 5.9 mm |
| Eye spacing | Made for 63 mm; about 53 to 72 mm sees the whole picture |

Assembly, from the front: inner lens, projectors, cable, waveguides, outer covers, face plate. Hinge pins are 1.6 mm steel. The waveguide needs an air gap on both sides or it stops guiding light.

The projector pocket is 5.5 × 6 × 8 mm. JBD gives the volume but not the shape on its public page, so **check the pocket against the real drawing before printing**. The waveguide outline, with a tab over the projector, is our own: a supplier has to make it or offer something close.

## Open decisions

1. **Projector and waveguide supplier.** Neither has a public price. A comparable 26° micro-OLED module starts at $119 for one eye.
2. **Bluetooth LE or something faster.** Bluetooth is enough for text and small pictures, not video.
3. **Frame sizes.** One size won't fit all faces.
4. **Metal frame.** It would save weight but needs an antenna window.
5. **Water.** There are no seals.

## Before anyone wears them

1. **Impact.** US rules (21 CFR 801.410) require eyeglass lenses to survive a dropped 5/8 inch steel ball. Glass waveguides sit in front of the eye, so test the whole lens stack, and never wear one without its cover and inner lens.
2. **Light.** Have the display's output measured against eye safety limits (IEC 62471), including with failed firmware. The brightness limit must also exist in hardware.
3. **Battery and heat.** Have a battery engineer review the design. Measure the skin side in the sun.
4. **Alignment.** If the two pictures don't line up, they cause headaches. Each pair needs measuring and correcting.
5. **Skin.** Use materials that are safe for long wear, and avoid nickel.
6. **Driving.** Don't use them while driving.
7. **Radio.** Selling them needs FCC certification, or the local equivalent.
