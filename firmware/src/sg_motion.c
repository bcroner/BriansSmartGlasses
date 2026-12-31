/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Looking up shows the display. Only gravity is used, so this can't tell where the wearer
 * is facing, only how far the head is tipped back from its usual angle. */
#include "sg_internal.h"

enum { HOLD_MS = 240, HEAD_UP_MAX_MS = 8000 };

/* atan2 in tenths of a degree, y >= 0 or not, x > 0 */
static int32_t angle(int32_t y, int32_t x) {
    static const int32_t step[] = { 45000, 26565, 14036, 7125, 3576, 1790, 895, 448, 224, 112 };
    int32_t a = 0;
    x *= 256; y *= 256;
    for (int i = 0; i < 10; i++) {
        int32_t dx = x / (1 << i), dy = y / (1 << i);
        if (y > 0) { x += dy; y -= dx; a += step[i]; } else { x -= dy; y += dx; a -= step[i]; }
    }
    return (a + (a < 0 ? -50 : 50)) / 100;
}

static uint32_t root(uint32_t v) {
    uint32_t r = 0;
    for (uint32_t b = 1u << 30; b; b >>= 2) {
        if (v >= r + b) { v -= r + b; r = r / 2 + b; } else r /= 2;
    }
    return r;
}

void sg_motion(sg_t *g, int32_t x, int32_t y, int32_t z) {
    x = sg_clamp(x, -16000, 16000); y = sg_clamp(y, -16000, 16000); z = sg_clamp(z, -16000, 16000);
    if (!g->motion_known) { g->ax = x * 16; g->ay = y * 16; g->az = z * 16; g->motion_known = 1; }
    g->ax += (x * 16 - g->ax) / 4;
    g->ay += (y * 16 - g->ay) / 4;
    g->az += (z * 16 - g->az) / 4;
    int32_t fx = g->ax / 16, fy = g->ay / 16, fz = g->az / 16;
    uint32_t size = root((uint32_t)(fx * fx) + (uint32_t)(fy * fy) + (uint32_t)(fz * fz));
    if (size < 800 || size > 1200) { g->head_since = g->now; return; }      /* running, falling, bumped */
    int32_t side = (int32_t)root((uint32_t)(fy * fy) + (uint32_t)(fz * fz));
    /* Tipping back turns the forward axis towards the sky, so it reads positive. */
    g->pitch = angle(fx, side ? side : 1);
    int32_t up = g->pitch - g->neutral / 256;
    if (!g->head_up) {
        /* Learn the usual angle over about a minute of wear. */
        if (up < g->tilt_dd) g->neutral = sg_clamp(g->neutral + up * 256 / 1500, -250 * 256, 250 * 256);
        if (up < g->tilt_dd) { g->head_since = g->now; if (up < g->tilt_dd / 2) g->head_armed = 1; }
        else if (g->head_armed && g->worn && sg_past(g->now, g->head_since + HOLD_MS)) {
            g->head_up = 1;
            g->head_armed = 0;
            g->head_shown = g->now;
            if (!g->quiet) sg_show(g, HEAD_UP_MAX_MS);
            sg_event(g, SG_HEAD_UP);
        }
    } else if (up < g->tilt_dd / 2) {
        g->head_up = 0;
        g->head_since = g->now;
        sg_event(g, SG_HEAD_DOWN);
        if (g->showing && g->show_expires && g->show_until == g->head_shown + HEAD_UP_MAX_MS) sg_show(g, 700);
    }
}
