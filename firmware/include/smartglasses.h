/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* BriansSmartGlasses firmware core.
 *
 * Plain C: no floating point, no memory allocation, no operating system and no I/O.
 * A board port feeds in what the sensors, touch pad and radio say, calls sg_tick(),
 * and carries out what sg_out_t asks for. The simulator is one such port.
 *
 * All calls must come from one thread. Times are milliseconds from any start and may
 * wrap around. */
#ifndef SMARTGLASSES_H
#define SMARTGLASSES_H

#include <stdint.h>
#include "sg_board.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ---- wire protocol, see docs/PROTOCOL.md ---- */
#define SG_PROTOCOL     1
#define SG_PACKET_MAX   244         /* one Bluetooth LE write with a 247-byte ATT MTU */
#define SG_MESSAGE_MAX  1024
#define SG_TEXT_MAX     200         /* bytes of UTF-8 in one element */
#define SG_ELEMENTS     16
#define SG_IMAGES       6
#define SG_IMAGE_SIDE   96

enum {                              /* phone to glasses */
    SG_HELLO = 0x01, SG_PING = 0x02,
    SG_PUT = 0x10, SG_REMOVE = 0x11, SG_COMMIT = 0x12, SG_IMAGE = 0x13,
    SG_MIC = 0x20, SG_SETTINGS = 0x21
};
enum {                              /* glasses to phone */
    SG_WELCOME = 0x81, SG_EVENT = 0x82, SG_STATUS = 0x83, SG_AUDIO = 0x84, SG_ERROR = 0x85
};
enum { SG_ERR_LOST = 1, SG_ERR_BAD = 2, SG_ERR_HELLO = 3 };
enum { SG_TEXT = 1, SG_BOX, SG_OUTLINE, SG_BAR, SG_PICTURE, SG_CLOCK };

enum {                              /* event codes; the first five come from the touch pad */
    SG_TAP = 1, SG_DOUBLE_TAP, SG_LONG_PRESS, SG_SWIPE_FORWARD, SG_SWIPE_BACK,
    SG_HEAD_UP, SG_HEAD_DOWN, SG_PUT_ON, SG_TAKEN_OFF, SG_DISMISSED, SG_RESUMED
};

/* Why the display is off, most serious first. SG_SHOWING means it is on. */
enum {
    SG_SHOWING, SG_OFF_EMPTY, SG_OFF_HOT, SG_OFF_SENSOR, SG_OFF_FOLDED, SG_OFF_NOT_WORN, SG_OFF_IDLE
};

typedef struct {
    uint8_t  display;               /* SG_SHOWING or the reason it is off */
    uint8_t  redraw;                /* framebuffer changed: send it to both projectors */
    uint8_t  mic_on;                /* power the microphones AND the outward light */
    uint8_t  charge_ok;             /* charging allowed; the charger enforces its own limits too */
    uint8_t  shut_down;             /* battery empty: save nothing, cut the power */
    uint32_t drive_ppm;             /* projector light, millionths of full output */
    uint32_t nits;                  /* what that should look like at the eye */
    uint32_t projector_mw;          /* estimated, each projector */
} sg_out_t;

/* ---- internal state; a port needs only its size ---- */
typedef struct {
    uint8_t  kind, style, level, len;
    int16_t  x, y;
    uint16_t w, h, value;
    char     text[SG_TEXT_MAX];
} sg_element_t;

typedef struct {
    uint8_t w, h, rows;
    uint8_t px[SG_IMAGE_SIDE * SG_IMAGE_SIDE / 2];
} sg_image_t;

typedef struct {
    uint32_t now, boot_id;
    /* link */
    uint8_t  up, ready, assembling, rx_seq, rx_seq_known, tx_seq, tx_head, tx_count;
    uint16_t rx_len;
    uint32_t heard;
    uint8_t  rx[SG_MESSAGE_MAX];
    struct { uint8_t len, b[SG_PACKET_MAX]; } tx[16];
    /* scene */
    sg_element_t pending[SG_ELEMENTS], shown[SG_ELEMENTS];
    sg_image_t   images[SG_IMAGES];
    uint8_t  has_scene, dirty, notice;
    uint16_t scene_no;
    uint32_t scene_until;
    uint8_t  scene_expires;
    /* time of day */
    uint8_t  clock_set, clock_24h;
    uint32_t clock_s, clock_at;
    uint16_t minute_drawn;
    /* wearer and power */
    uint8_t  worn, folded, quiet, showing, show_expires, head_up, head_armed, hot, power_known, mic;
    uint32_t show_until, head_since, head_shown, power_at, status_at;
    int32_t  skin_dc, cell_dc;      /* tenths of a degree C */
    uint8_t  percent, charging, percent_known, was_display;
    uint32_t lux, nits, apl_ppm;
    int8_t   bias;
    uint16_t tilt_dd;
    int32_t  ax, ay, az, pitch, neutral;
    uint8_t  motion_known;
    /* microphone */
    int32_t  dc, predictor;
    uint8_t  step, audio_seq;
    uint16_t audio_n;
    uint8_t  audio[SG_PACKET_MAX];
    sg_out_t out;
} sg_t;

/* boot_id: a random number for this start, so the phone notices a restart. */
void sg_init(sg_t *g, uint32_t boot_id, uint32_t now_ms);

/* Radio. A connection must be encrypted and authenticated before `up` is 1. */
void sg_link(sg_t *g, int up);
void sg_receive(sg_t *g, const uint8_t *packet, uint32_t len);
/* Next packet to send, or 0. `out` holds SG_PACKET_MAX bytes. */
uint32_t sg_send(sg_t *g, uint8_t *out);

/* Sensors. */
void sg_touch(sg_t *g, int what);                               /* SG_TAP .. SG_SWIPE_BACK */
void sg_motion(sg_t *g, int32_t x, int32_t y, int32_t z);       /* mg: forward, left, up; 25 Hz */
void sg_light(sg_t *g, uint32_t lux);
void sg_wear(sg_t *g, int worn, int folded);
/* Every second or so. After 10 s without one the display turns off. */
void sg_power(sg_t *g, uint32_t cell_mv, int charging, int32_t cell_dc, int32_t skin_dc);
void sg_audio(sg_t *g, const int16_t *samples, uint32_t n);     /* 16 kHz mono */

/* Call every 20 to 100 ms. */
const sg_out_t *sg_tick(sg_t *g, uint32_t now_ms);

/* Draw into SG_FB_BYTES: 4 bits a pixel, high nibble on the left. Call when out.redraw
 * is set, then tick again before showing it: that sets the light for the new picture. */
#define SG_FB_BYTES (SG_WIDTH * SG_HEIGHT / 2)
void sg_draw(sg_t *g, uint8_t *fb);

uint32_t sg_sizeof(void);
const sg_out_t *sg_output(const sg_t *g);

#ifdef __cplusplus
}
#endif
#endif
