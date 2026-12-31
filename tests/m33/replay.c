/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Plays one fixed scene and prints a checksum of the picture. tests/test_m33.sh runs it on
 * this computer and on an emulated Cortex-M33, the radio chip's processor, and compares. */
#include <stdio.h>
#include "smartglasses.h"

static sg_t g;
static uint8_t fb[SG_FB_BYTES], seq;

static uint32_t sum(uint32_t h, const uint8_t *p, uint32_t n) {
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}

static void say(uint8_t type, const uint8_t *body, uint32_t n) {
    uint8_t p[SG_PACKET_MAX] = { SG_PROTOCOL << 4 | 3, seq++, type };
    for (uint32_t i = 0; i < n; i++) p[3 + i] = body[i];
    sg_receive(&g, p, n + 3);
}

static void text(uint8_t slot, int y, uint8_t size, const char *s) {
    uint8_t b[14 + SG_TEXT_MAX] = { slot, SG_TEXT, size, 15, 20, 0, (uint8_t)y, (uint8_t)(y >> 8), 88, 2, 117, 0, 0, 0 };
    uint32_t n = 0;
    for (; s[n]; n++) b[14 + n] = (uint8_t)s[n];
    say(SG_PUT, b, 14 + n);
}

int main(void) {
    uint32_t h = 2166136261u, now = 1000;
    sg_init(&g, 5, now);
    sg_link(&g, 1);
    say(SG_HELLO, (const uint8_t[]){ SG_PROTOCOL, 0, 0x80, 0x36, 0x6B, 0x20, 0xFE, 0 }, 8);
    text(0, 340, 1, "They reopened the bridge, so we can go all the way to the cr\xC3\xAAte before lunch.");
    text(1, 60, 0, "Turn right on Lovejoy St");
    say(SG_MIC, (const uint8_t[]){ 1 }, 1);
    say(SG_COMMIT, (const uint8_t[]){ 1, 0, 0, 0, 255 }, 5);
    for (int i = 0; i < 100; i++, now += 40) {
        int16_t a[640];
        for (int k = 0; k < 640; k++) a[k] = (int16_t)((k * 397 + i * 31) % 9001 - 4500);
        sg_wear(&g, 1, 0);
        sg_light(&g, (uint32_t)i * 200);
        sg_power(&g, 3950, 0, 280, 320);
        sg_motion(&g, i * 6, 20, 950);
        if (i == 5) say(SG_MIC, (const uint8_t[]){ 1 }, 1);
        sg_audio(&g, a, 640);
        const sg_out_t *o = sg_tick(&g, now);
        if (o->redraw) { sg_draw(&g, fb); h = sum(h, fb, sizeof fb); o = sg_tick(&g, now); }
        h = (h ^ o->drive_ppm) * 16777619u;
        uint8_t p[SG_PACKET_MAX];
        for (uint32_t n; (n = sg_send(&g, p)) != 0;) h = sum(h, p, n);
    }
    printf("display %d checksum %08lx\n", g.out.display, (unsigned long)h);
    return 0;
}
