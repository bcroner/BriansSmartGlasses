/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* What the phone wants shown. Changes collect in `pending` and appear together on COMMIT. */
#include "sg_internal.h"

static int16_t i16(const uint8_t *b) { return (int16_t)(b[0] | b[1] << 8); }
static uint16_t u16(const uint8_t *b) { return (uint16_t)(b[0] | b[1] << 8); }

void sg_scene_clear(sg_t *g) {
    for (int i = 0; i < SG_ELEMENTS; i++) g->pending[i].kind = g->shown[i].kind = 0;
    g->has_scene = g->scene_expires = 0;
    g->dirty = 1;
}

uint32_t sg_local_seconds(const sg_t *g) { return g->clock_s + (g->now - g->clock_at) / 1000u; }

static int put(sg_t *g, const uint8_t *b, uint32_t len) {
    if (len < 14 || len > 14 + SG_TEXT_MAX || b[0] >= SG_ELEMENTS) return 0;
    sg_element_t e;
    e.kind = b[1]; e.style = b[2]; e.level = b[3];
    e.x = i16(b + 4); e.y = i16(b + 6);
    e.w = u16(b + 8); e.h = u16(b + 10); e.value = u16(b + 12);
    e.len = (uint8_t)(len - 14);
    if (e.kind < SG_TEXT || e.kind > SG_CLOCK || e.level > 15) return 0;
    if (e.x < 0 || e.y < 0 || e.x + (int32_t)e.w > SG_WIDTH || e.y + (int32_t)e.h > SG_HEIGHT) return 0;
    if ((e.style & 3) > 2 || (e.style >> 2 & 3) > 2 || (e.style >> 4 & 3) > 2 || e.style >> 6) return 0;
    if (e.kind != SG_TEXT && e.len) return 0;
    if (e.kind == SG_BAR && e.value > 1000) return 0;
    if (e.kind == SG_PICTURE && e.value >= SG_IMAGES) return 0;
    for (uint32_t i = 0; i < e.len; i++) e.text[i] = (char)b[14 + i];
    for (uint32_t i = e.len; i < SG_TEXT_MAX; i++) e.text[i] = 0;
    g->pending[b[0]] = e;
    return 1;
}

static int image(sg_t *g, const uint8_t *b, uint32_t len) {
    if (len < 5 || b[0] >= SG_IMAGES) return 0;
    uint32_t w = b[1], h = b[2], row = b[3], stride = w / 2, n = len - 4;
    if (!w || w & 1 || w > SG_IMAGE_SIDE || !h || h > SG_IMAGE_SIDE) return 0;
    if (n % stride || row + n / stride > h) return 0;
    sg_image_t *im = &g->images[b[0]];
    if (row == 0) { im->w = (uint8_t)w; im->h = (uint8_t)h; im->rows = 0; }
    if (im->w != w || im->h != h || im->rows != row) return 0;
    for (uint32_t i = 0; i < n; i++) im->px[row * stride + i] = b[4 + i];
    im->rows = (uint8_t)(row + n / stride);
    if (im->rows == h) g->dirty = 1;
    return 1;
}

int sg_scene_message(sg_t *g, uint8_t type, const uint8_t *b, uint32_t len) {
    switch (type) {
    case SG_PUT: return put(g, b, len);
    case SG_IMAGE: return image(g, b, len);
    case SG_REMOVE:
        if (len != 1 || (b[0] >= SG_ELEMENTS && b[0] != 255)) return 0;
        for (int i = 0; i < SG_ELEMENTS; i++) if (b[0] == 255 || b[0] == i) g->pending[i].kind = 0;
        return 1;
    case SG_COMMIT: {           /* scene u16, seconds it stays valid u16, wake seconds u8 */
        if (len != 5) return 0;
        g->has_scene = 0;
        for (int i = 0; i < SG_ELEMENTS; i++) {
            g->shown[i] = g->pending[i];
            g->has_scene |= g->shown[i].kind != 0;
        }
        g->scene_no = u16(b);
        g->scene_expires = u16(b + 2) != 0;
        g->scene_until = g->now + u16(b + 2) * 1000u;
        g->dirty = 1;
        /* After the wearer dismisses the display, only the wearer brings it back. */
        if (b[4] && g->has_scene && !g->quiet) sg_show(g, b[4] == 255 ? 0 : b[4] * 1000u);
        return 1;
    }
    }
    return 0;
}

void sg_scene_tick(sg_t *g) {
    if (g->has_scene && g->scene_expires && sg_past(g->now, g->scene_until)) sg_scene_clear(g);
    if (g->clock_set && sg_local_seconds(g) / 60 % 1440 != g->minute_drawn) g->dirty = 1;
}
