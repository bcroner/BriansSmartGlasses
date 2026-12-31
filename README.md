# BriansSmartGlasses

Open smart glasses with a display in both lenses. The glasses stay simple; the thinking happens on the four-die [BriansBonerCores](https://github.com/bcroner/BriansBonerCores) phone. Free and open source, GNU AGPL v3.0.

![Turn-by-turn directions in the simulator](docs/simulator.png)

> **Status: version 0.1. No glasses have been built.** The software runs and is tested on a computer with pretend sensors and a pretend radio. The hardware numbers are published figures and estimates, not measurements. Nothing here is ready to put in front of an eye; see [before anyone wears them](docs/SPEC.md#before-anyone-wears-them).

## Try it

Needs Python 3.9 or newer and a C compiler. On a Mac, `xcode-select --install` provides the compiler.

```bash
git clone https://github.com/bcroner/BriansSmartGlasses.git
cd BriansSmartGlasses/phone
python3 -m smartglasses
```

A browser opens with the view through the lenses. It runs the real firmware core, talking to the real phone library. Try captions, directions, a message and a teleprompter; look up; make it noon; walk away from the phone.

## What is here

| Folder | What it is |
|---|---|
| `firmware/` | What runs on the glasses, in plain C: no floating point, no memory allocation, no libraries |
| `phone/` | The phone's side, in Python with nothing to install: connection, apps, simulator |
| `hardware/glasses.json` | The one place for every hardware number, with sources |
| `hardware/frame/` | The 3D frame: the script that draws it, printable STL files and a STEP file |
| `tools/budget.py` | Weight, battery, brightness, heat, radio and fit, worked out from those numbers |
| `docs/` | [Hardware specification](docs/SPEC.md) and [the protocol](docs/PROTOCOL.md) |

## The glasses in numbers

| | |
|---|---|
| Display | 640 × 480 green, 30° diagonal, both eyes |
| Weight | About 54 g without a prescription (estimate) |
| Battery | About 8 hours of showing indoors, 5 at full brightness (estimate) |
| Radio | Bluetooth LE; a new caption line takes about 1 ms of air time |
| Camera | None |

In full sun the picture is washed out. Shade and overcast are fine.

## The wearer is in charge

These rules are in the firmware, so no phone app can get around them:

- A long press darkens the display and stops the microphone until the wearer taps.
- While the microphone is on, the lenses say MIC and an outward light is lit. It stops when the glasses come off.
- If the phone goes silent for 6 seconds, its picture is cleared. Old directions are worse than none.
- The display turns off at 41 °C on the skin side, or if the temperature sensor fails.

## Write an app

```python
from smartglasses import Glasses, Text

glasses = Glasses(send)                     # send(packet) hands bytes to the radio
glasses.show([Text(20, 380, 600, 40, "Bread is done")], wake_s=10)
```

`phone/smartglasses/apps.py` has four examples. `Glasses` handles reconnecting and lost packets, and sends only what changed.

## The frame

![The frame](docs/frame.png)

```bash
pip install cadquery
python3 hardware/frame/frame.py             # redraws everything after a change to glasses.json
```

It stops with an error if a part doesn't fit, two parts collide, or a temple hits the front while folding. Print two temples, two lids, the front and the face plate in PA12 nylon.

## Tests

```bash
python3 tests/test_glasses.py               # firmware and phone library together
tests/test_m33.sh                           # same picture on an emulated ARM Cortex-M33
python3 tools/budget.py                     # does the hardware add up?
```

## Not done yet

- **The radio.** The protocol is ready for Bluetooth LE, but neither side has a Bluetooth driver.
- **The board.** There is no circuit diagram, and no code for the real projector, sensors or charger.
- **Speech recognition.** Captions show whatever text they are given. Sound from the glasses reaches the phone; turning it into words is a job for the phone's AGI die.
- **Languages.** The font covers Western European languages only.

## License

GNU AGPL v3.0, see [LICENSE](LICENSE). The letters in `firmware/src/sg_font.c` are made from Inter, under the [SIL Open Font License](firmware/font/OFL.txt).
