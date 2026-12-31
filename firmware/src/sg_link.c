/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Packets to and from the phone. Everything received is treated as hostile. */
#include "sg_internal.h"

enum { FIRST = 1, LAST = 2, HEARD_LIMIT_MS = 6000 };

int sg_queue(sg_t *g, uint8_t type, const uint8_t *body, uint32_t len, int keep_free) {
    const int slots = (int)(sizeof g->tx / sizeof g->tx[0]);
    if (!g->up || len > SG_PACKET_MAX - 3 || g->tx_count + keep_free >= slots) return 0;
    int at = (g->tx_head + g->tx_count++) % slots;
    uint8_t *p = g->tx[at].b;
    p[0] = SG_PROTOCOL << 4 | FIRST | LAST;
    p[1] = g->tx_seq++;
    p[2] = type;
    for (uint32_t i = 0; i < len; i++) p[3 + i] = body[i];
    g->tx[at].len = (uint8_t)(len + 3);
    return 1;
}

uint32_t sg_send(sg_t *g, uint8_t *out) {
    if (!g->tx_count) return 0;
    uint32_t n = g->tx[g->tx_head].len;
    for (uint32_t i = 0; i < n; i++) out[i] = g->tx[g->tx_head].b[i];
    g->tx_head = (uint8_t)((g->tx_head + 1) % (sizeof g->tx / sizeof g->tx[0]));
    g->tx_count--;
    return n;
}

void sg_event(sg_t *g, uint8_t what) { if (g->ready) sg_queue(g, SG_EVENT, &what, 1, 0); }

/* Once anything is lost the phone must start over with HELLO, so that a half-received
 * scene is never shown. */
static void refuse(sg_t *g, uint8_t why) {
    if (g->ready || why == SG_ERR_HELLO) sg_queue(g, SG_ERROR, &why, 1, 0);
    g->ready = g->assembling = 0;
}

static void lose_phone(sg_t *g) {
    int had = g->has_scene;
    g->ready = 0;
    sg_mic_set(g, 0);
    sg_scene_clear(g);
    if (had) { g->notice = 1; if (g->showing) sg_show(g, 4000); }
}

void sg_link(sg_t *g, int up) {
    if (g->up == !!up) return;
    g->up = !!up;
    g->tx_count = g->assembling = g->rx_seq_known = g->ready = 0;
    g->heard = g->now;
    if (!up) sg_mic_set(g, 0);
    g->dirty = 1;
}

/* Old directions are worse than none, so a silent phone counts as a lost one. */
void sg_link_tick(sg_t *g) {
    if ((g->ready || g->has_scene) && sg_past(g->now, g->heard + HEARD_LIMIT_MS)) lose_phone(g);
}

static uint32_t u32(const uint8_t *b) { return b[0] | b[1] << 8 | b[2] << 16 | (uint32_t)b[3] << 24; }

static void message(sg_t *g) {
    const uint8_t type = g->rx[0], *b = g->rx + 1;
    const uint32_t len = g->rx_len - 1u;
    int ok = 0;
    if (type == SG_HELLO) {
        if (len != 8 || b[0] != SG_PROTOCOL) { refuse(g, SG_ERR_BAD); return; }
        int32_t zone = (int16_t)(b[5] | b[6] << 8);
        if (zone < -14 * 60 || zone > 14 * 60) { refuse(g, SG_ERR_BAD); return; }
        g->clock_s = u32(b + 1) + (uint32_t)(zone * 60);
        g->clock_at = g->now;
        g->clock_24h = b[7] & 1;
        g->clock_set = 1;
        g->ready = 1;
        g->notice = 0;
        g->dirty = 1;
        for (int i = 0; i < SG_ELEMENTS; i++) g->pending[i].kind = 0;
        uint8_t w[10] = { SG_PROTOCOL, SG_WIDTH & 255, SG_WIDTH >> 8, SG_HEIGHT & 255, SG_HEIGHT >> 8,
                          (uint8_t)g->boot_id, (uint8_t)(g->boot_id >> 8), (uint8_t)(g->boot_id >> 16),
                          (uint8_t)(g->boot_id >> 24), g->worn };
        sg_queue(g, SG_WELCOME, w, sizeof w, 0);
        g->status_at = g->now;
        return;
    }
    if (!g->ready) return;          /* already told it to say HELLO */
    switch (type) {
    case SG_PING: ok = len == 0; break;
    case SG_MIC:
        ok = len == 1 && b[0] <= 1;
        if (ok) sg_mic_set(g, b[0]);
        break;
    case SG_SETTINGS:
        ok = len == 2 && (int8_t)b[0] >= -4 && (int8_t)b[0] <= 4 && b[1] >= 8 && b[1] <= 45;
        if (ok) { g->bias = (int8_t)b[0]; g->tilt_dd = (uint16_t)(b[1] * 10); }
        break;
    default: ok = sg_scene_message(g, type, b, len);
    }
    if (!ok) refuse(g, SG_ERR_BAD);
}

void sg_receive(sg_t *g, const uint8_t *p, uint32_t len) {
    if (!g->up) return;
    if (len < 3 || len > SG_PACKET_MAX || p[0] >> 4 != SG_PROTOCOL || (p[0] & 12)) { refuse(g, SG_ERR_BAD); return; }
    int hello = (p[0] & FIRST) && p[2] == SG_HELLO;
    if (g->rx_seq_known && p[1] != g->rx_seq && !hello) {
        g->rx_seq = (uint8_t)(p[1] + 1);
        refuse(g, SG_ERR_LOST);
        return;
    }
    g->rx_seq = (uint8_t)(p[1] + 1);
    g->rx_seq_known = 1;
    if (p[0] & FIRST) { g->rx_len = 0; g->assembling = 1; }
    if (!g->assembling) { if (g->ready) refuse(g, SG_ERR_LOST); return; }
    if (g->rx_len + (len - 2) > SG_MESSAGE_MAX) { refuse(g, SG_ERR_BAD); return; }
    for (uint32_t i = 2; i < len; i++) g->rx[g->rx_len++] = p[i];
    if (g->ready) g->heard = g->now;
    if (!(p[0] & LAST)) return;
    g->assembling = 0;
    if (!g->ready && !hello) { refuse(g, SG_ERR_HELLO); return; }
    message(g);
    if (g->ready) g->heard = g->now;
}
