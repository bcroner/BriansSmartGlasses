# Protocol, version 1

Between the phone and the glasses. `firmware/src/sg_link.c` and `phone/smartglasses/protocol.py` implement it. Numbers are little endian.

## Carrier

Any link that keeps packets in order. For Bluetooth LE:

- The glasses are the peripheral. One service, with one characteristic the phone writes without response and one that notifies.
- ATT MTU 247, 2M PHY, data length extension.
- **LE Secure Connections with numeric comparison**, the number shown in the lenses. The protocol has no encryption of its own, so the firmware must call `sg_link(g, 1)` only once the connection is encrypted and authenticated.

## Packets

Up to 244 bytes: `version << 4 | flags`, `sequence`, then data. Flag 1 marks the first packet of a message, 2 the last. The sequence number goes up by one per packet in each direction. A message is a type byte and a body, up to 1,024 bytes in all. The glasses always send one packet per message.

## Phone to glasses

| Type | Body |
|---|---|
| `01` HELLO | version u8, Unix time u32, time zone in minutes i16, 1 for a 24-hour clock u8 |
| `02` PING | Empty. Send one at least every 2 s when there is nothing else to say |
| `10` PUT | slot u8 (0–15), kind u8, style u8, level u8 (0–15), x i16, y i16, width u16, height u16, value u16, UTF-8 text up to 200 bytes |
| `11` REMOVE | slot u8, or 255 for all |
| `12` COMMIT | scene number u16, seconds it stays valid u16 (0: no limit), seconds to turn the display on u8 (0: don't, 255: while the scene lasts) |
| `13` IMAGE | image u8 (0–5), width u8 (even, up to 96), height u8, first row u8, rows at 4 bits a pixel. Send the rows in order |
| `20` MIC | 1 on, 0 off |
| `21` SETTINGS | brightness i8 (−4 to 4), degrees to look up u8 (8–45) |

Kinds: 1 text, 2 filled box, 3 outline, 4 bar (value 0–1000), 5 picture (value is the image), 6 clock. Style: bits 0–1 size, 2–3 left/center/right, 4–5 top/middle/bottom. Slots are drawn in order, so later ones cover earlier ones.

PUT and REMOVE change nothing visible until COMMIT, so a half-received scene is never shown. The top right corner, 96 × 34, belongs to the glasses while the microphone is on.

## Glasses to phone

| Type | Body |
|---|---|
| `81` WELCOME | version u8, width u16, height u16, start number u32, worn u8 |
| `82` EVENT | 1 tap, 2 double tap, 3 long press (reserved), 4 swipe forward, 5 swipe back, 6 head up, 7 head down, 8 put on, 9 taken off, 10 dismissed, 11 resumed |
| `83` STATUS | battery % u8, charging u8, skin side in tenths of a °C i16, display state u8, scene number u16, microphone u8. Every 10 s and when the display state changes |
| `84` AUDIO | predictor i16, step u8, number u8, 320 samples of 16 kHz IMA ADPCM, high nibble first. 20 ms |
| `85` ERROR | 1 packets were lost, 2 malformed message, 3 HELLO needed |

Display states: 0 showing, 1 battery empty, 2 too warm, 3 sensor fault, 4 folded, 5 not worn, 6 idle.

## Order of events

1. The phone sends HELLO and repeats it every second until WELCOME arrives.
2. It then sends everything: settings, images, `REMOVE 255`, its elements, COMMIT.
3. After any ERROR the glasses ignore everything until a new HELLO, and the phone starts again from 1. The old picture stays up meanwhile.
4. After 6 s without a packet the glasses clear the scene, stop the microphone and show "Lost the phone".
